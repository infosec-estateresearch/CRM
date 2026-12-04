<?php

namespace Espo\Custom\Classes\EmailFiling;

use Espo\Core\Acl;
use Espo\Core\Exceptions\Forbidden;
use Espo\Custom\Classes\Audit\BusinessAuditor;
use Espo\Entities\User;
use Espo\ORM\Entity;
use Espo\ORM\EntityManager;
use Espo\ORM\Query\SelectBuilder;
use PDOException;
use Throwable;

/**
 * CRM-OUTLOOK-001: files one email, as the named signed-in person, against one enquiry, once.
 *
 * The service takes a MessageDocument (whatever carried it: a synthetic .eml today, an Outlook add-in later) and never
 * speaks to Microsoft, a mailbox, or any credential. Rules, each enforced here on the server:
 *
 * - the caller is a named person (not an API account, not a portal user) who may create emails and EDIT the enquiry. A
 *   missing enquiry and one the caller may not edit get the same refusal, so ids cannot be probed;
 * - one email per Message-ID, ever: the canonical id is hashed into Email.filedKey, a unique index, so two simultaneous
 *   or retried filings cannot both be stored (the loser is told "already filed"). Soft-deleted emails keep their key, and
 *   an earlier record that carries the same Message-ID (an import, or any other route) is reported the same way and is
 *   never re-linked or copied. Where it is filed is told only to a caller who may read that enquiry;
 * - the email is stored once, as archived history, with the enquiry as its parent: the enquiry, its firm and (by address)
 *   its contacts see it through their histories without a copy. No attachment, no HTML, no contact is ever created;
 * - the email and its audit record are stored in one transaction: if either fails, neither exists. The audit record
 *   holds identifiers and counts only, never the subject, addresses or text.
 *
 * Every field of the message is asserted by whoever sent the request; authenticity rests on the named filer.
 */
class EmailFilingService
{
    public const ENQUIRY = 'Opportunity';
    public const EMAIL = 'Email';
    public const WRITE_OPTION = 'emailFilingWrite';
    public const KIND_FILED = 'emailFiled';
    public const KIND_REFUSED = 'emailFilingRefused';
    public const SEARCH_LIMIT = 20;

    public function __construct(
        private EntityManager $entityManager,
        private Acl $acl,
    ) {}

    /**
     * @return array<string, mixed> result: filed | already_filed | refused, with only what the caller may know
     */
    public function file(User $user, string $enquiryId, MessageDocument $message): array
    {
        $refusal = $this->callerRefusal($user);

        if ($refusal !== null) {
            return $this->refused($user, $refusal, $enquiryId, $message);
        }

        $enquiry = $this->editableEnquiry($enquiryId);

        if ($enquiry === null) {
            return $this->refused($user, Refusal::ENQUIRY_UNAVAILABLE, $enquiryId, $message);
        }

        $existing = $this->existing($message);

        if ($existing !== null) {
            return $this->alreadyFiled($user, $existing, $enquiryId, $message);
        }

        try {
            $emailId = $this->entityManager->getTransactionManager()->run(function () use ($user, $enquiry, $message): string {
                $email = $this->entityManager->getNewEntity(self::EMAIL);
                $email->set($this->attributes($user, $enquiry, $message));
                $this->entityManager->saveEntity($email, [self::WRITE_OPTION => true]);

                $stored = $this->entityManager->getEntityById(self::EMAIL, $email->getId());

                if (!$stored || $stored->get('filedKey') !== $message->key() || $stored->get('parentId') !== $enquiry->getId()) {
                    throw new \RuntimeException('read-back differs');
                }

                (new BusinessAuditor($this->entityManager, $user))->record(
                    self::KIND_FILED,
                    self::EMAIL,
                    (string) $email->getId(),
                    '',
                    null,
                    $this->detail($enquiry, $message)
                );

                return (string) $email->getId();
            });
        } catch (Forbidden) {
            return $this->refused($user, Refusal::AUDIT_UNAVAILABLE, $enquiryId, $message, false);       // nothing was stored
        } catch (Throwable $error) {
            if ($this->isDuplicateKey($error)) {
                $winner = $this->existing($message);

                if ($winner !== null) {
                    return $this->alreadyFiled($user, $winner, $enquiryId, $message);
                }
            }

            return $this->refused($user, Refusal::STORE_FAILED, $enquiryId, $message, false);
        }

        return [
            'result' => 'filed',
            'emailId' => $emailId,
            'enquiry' => ['id' => (string) $enquiry->getId(), 'name' => (string) $enquiry->get('name')],
            'notes' => $this->notes($message),
        ];
    }

    /**
     * The enquiries the caller may file against: a name search, only ones the caller may edit, a short list.
     *
     * @return list<array{id: string, name: string, firm: string}>
     */
    public function enquiries(User $user, string $search): array
    {
        if ($this->callerRefusal($user) !== null) {
            return [];
        }

        $search = MessageDocument::line($search, 80);

        if (mb_strlen($search, 'UTF-8') < 2) {
            return [];
        }

        $query = SelectBuilder::create()->from(self::ENQUIRY)->select(['id', 'name', 'accountId', 'accountName'])
            ->where(['name*' => '%' . addcslashes($search, '%_\\') . '%'])->order('createdAt', 'DESC')->limit(0, 100)->build();
        $out = [];

        foreach ($this->entityManager->getRDBRepository(self::ENQUIRY)->clone($query)->find() as $enquiry) {
            if (!$this->acl->checkEntityEdit($enquiry)) {
                continue;
            }

            $out[] = ['id' => (string) $enquiry->getId(), 'name' => (string) $enquiry->get('name'), 'firm' => (string) ($enquiry->get('accountName') ?? '')];

            if (count($out) >= self::SEARCH_LIMIT) {
                break;
            }
        }

        return $out;
    }

    // ---------------------------------------------------------------- rules

    private function callerRefusal(User $user): ?string
    {
        if ($user->isApi() || $user->isPortal() || !$user->isActive() || !$this->acl->checkScope(self::EMAIL, 'create')) {
            return Refusal::CALLER_NOT_PERMITTED;
        }

        return null;
    }

    private function editableEnquiry(string $id): ?Entity
    {
        if (!preg_match('/^[A-Za-z0-9]{10,24}$/', $id)) {
            return null;
        }

        $enquiry = $this->entityManager->getEntityById(self::ENQUIRY, $id);

        return $enquiry && $this->acl->checkEntityEdit($enquiry) ? $enquiry : null;
    }

    /** The earlier email with this Message-ID, deleted or not: ['entity' => Entity, 'origin' => filed|earlier_record]. */
    private function existing(MessageDocument $message): ?array
    {
        $repository = $this->entityManager->getRDBRepository(self::EMAIL);
        $byKey = SelectBuilder::create()->from(self::EMAIL)->withDeleted()->where(['filedKey' => $message->key()])->build();
        $found = $repository->clone($byKey)->findOne();

        if ($found) {
            return ['entity' => $found, 'origin' => 'filed'];
        }

        $byId = SelectBuilder::create()->from(self::EMAIL)->withDeleted()
            ->where(['messageId' => [$message->messageId, '<' . $message->messageId . '>']])->build();
        $found = $repository->clone($byId)->findOne();

        return $found ? ['entity' => $found, 'origin' => 'earlier_record'] : null;
    }

    /** @param array{entity: Entity, origin: string} $existing */
    private function alreadyFiled(User $user, array $existing, string $enquiryId, MessageDocument $message): array
    {
        $entity = $existing['entity'];
        $location = null;

        if (!$entity->get('deleted') && $entity->get('parentType') === self::ENQUIRY && $entity->get('parentId')) {
            $where = $this->entityManager->getEntityById(self::ENQUIRY, (string) $entity->get('parentId'));

            if ($where && $this->acl->checkEntityRead($where)) {
                $location = ['id' => (string) $where->getId(), 'name' => (string) $where->get('name')];
            }
        }

        $this->recordRefusal($user, 'already_filed', $enquiryId, $message);

        return ['result' => 'already_filed', 'origin' => $existing['origin'], 'location' => $location];
    }

    /** @return array<string, mixed> */
    private function refused(User $user, string $reason, string $enquiryId, MessageDocument $message, bool $audit = true): array
    {
        if ($audit) {
            $this->recordRefusal($user, $reason, $enquiryId, $message);
        }

        return ['result' => 'refused', 'reason' => $reason];
    }

    /** A refusal is recorded when it can be; a refusal that cannot be recorded is still a refusal. */
    private function recordRefusal(User $user, string $reason, string $enquiryId, MessageDocument $message): void
    {
        try {
            (new BusinessAuditor($this->entityManager, $user))->record(
                self::KIND_REFUSED,
                self::EMAIL,
                '',
                '',
                null,
                json_encode(['reason' => $reason, 'enquiryId' => substr(preg_replace('/[^A-Za-z0-9]/', '', $enquiryId) ?? '', 0, 24), 'messageKey' => substr($message->key(), 0, 16)]) ?: ''
            );
        } catch (Throwable) {
        }
    }

    private function isDuplicateKey(Throwable $error): bool
    {
        for ($e = $error; $e !== null; $e = $e->getPrevious()) {
            if ($e instanceof PDOException && (($e->errorInfo[1] ?? 0) === 1062 || (string) $e->getCode() === '23000')) {
                return true;
            }
        }

        return false;
    }

    // ---------------------------------------------------------------- the record

    /** @return array<string, mixed> */
    private function attributes(User $user, Entity $enquiry, MessageDocument $message): array
    {
        $names = [$message->fromAddress => $message->fromName];

        foreach (array_merge($message->to, $message->cc) as $one) {
            $names[$one['address']] = $one['name'];
        }

        return [
            'name' => $message->subject,
            'status' => 'Archived',
            'isRead' => true,
            'isHtml' => false,
            'body' => $message->text,
            'bodyPlain' => $message->text,
            'from' => $message->fromAddress,
            'to' => implode(';', array_column($message->to, 'address')),
            'cc' => implode(';', array_column($message->cc, 'address')),
            'addressNameMap' => (object) array_filter($names, fn($name) => $name !== ''),
            'dateSent' => $message->sentAt,
            'messageId' => '<' . $message->messageId . '>',
            'filedKey' => $message->key(),
            'parentType' => self::ENQUIRY,
            'parentId' => $enquiry->getId(),
            'assignedUserId' => $user->getId(),
        ];
    }

    /** Identifiers and counts only: no subject, address, name or text. */
    private function detail(Entity $enquiry, MessageDocument $message): string
    {
        return json_encode([
            'enquiryId' => (string) $enquiry->getId(),
            'messageKey' => substr($message->key(), 0, 16),
            'to' => count($message->to),
            'cc' => count($message->cc),
            'bytes' => strlen($message->text),
            'truncated' => $message->truncated,
            'attachmentsIgnored' => $message->attachmentsIgnored,
            'htmlReduced' => $message->htmlReduced,
        ]) ?: '';
    }

    /** @return array<string, mixed> what was left out, told to the person who filed it */
    private function notes(MessageDocument $message): array
    {
        return ['truncated' => $message->truncated, 'attachmentsIgnored' => $message->attachmentsIgnored,
            'htmlReduced' => $message->htmlReduced, 'addressesDropped' => $message->addressesDropped];
    }
}
