<?php

namespace Espo\Custom\Classes\Identity;

use Espo\Core\Exceptions\BadRequest;
use Espo\Core\Exceptions\Conflict;
use Espo\Core\Exceptions\Forbidden;
use Espo\Core\Utils\Metadata;
use Espo\ORM\Entity;
use Espo\ORM\EntityManager;
use Espo\ORM\Query\Select;
use Espo\ORM\Repository\Option\SaveOptions;
use Throwable;

/**
 * CRM-IDINT-001R: the server side of identity integrity. Every identity relationship
 * change on Account, Contact and Opportunity passes through here, from the thin hooks
 * under Hooks/<Entity>/ and the record hooks under Classes/Identity/RecordHooks/ (see
 * the route matrix in docs/IDENTITY-INTEGRITY.md). There is no bypass for
 * administrators or service accounts: the hooks run for every caller.
 *
 * Only extension points the platform really calls are used:
 * - BeforeSave and BeforeRemove (before hooks), AfterSave, AfterRelate, AfterUnrelate and
 *   AfterMassRelate (the platform has no before-relation hook for custom code);
 * - the record link, unlink, delete, create and update hooks (recordDefs);
 * - recordDefs switches (actions.merge.disabled, massActions.delete.disabled,
 *   relationships.<link>.massLink).
 *
 * CRM-IDINT-001R2: every save, relate, unrelate and mass relate of these entities runs in
 * one database transaction (entityDefs transactionalSave and IdentityRepository /
 * IdentityRelation). The hooks audit and refuse; a refusal or a failed audit rolls the
 * whole change back, so there is no compensating write and no refusal depends on a later
 * write. The only in-request memory (the link ledger) is forgotten when a transaction
 * fails (resetRequestState), so a change after a rolled-back one is judged afresh.
 */
class IdentityGuard
{
    /**
     * The last link change audited for each link in this request ("linked" or "unlinked").
     * The platform may report the same change twice (when a contact's primary firm is
     * cleared it unrelates a firm the link-multiple save has just unrelated); a second
     * identical change cannot be a change, so it is not audited again.
     *
     * @var array<string, string>
     */
    private static array $linkState = [];

    /**
     * CRM-IDINT-002: the contact and firm pairs this request has looked at before the platform links them: "new"
     * (a firm that must be active when the link is made) or "existing" (a link that was already there, so history).
     *
     * @var array<string, string>
     */
    private static array $vetted = [];

    /**
     * Forgets the per-request link ledger (a new request, or a test, starts clean). Called by
     * the repository and the relation object when their transaction fails: the audit
     * records the ledger stands for were rolled back with it.
     */
    public static function resetRequestState(): void
    {
        self::$linkState = [];
        self::$vetted = [];
    }

    /**
     * CRM-IDINT-002: a deadlock or lock timeout between two changes to the same firms is a refusal the person can
     * retry (409), not a server error. The transaction has already been rolled back. Anything else is returned as it is.
     */
    public static function refusalFor(Throwable $e): Throwable
    {
        $code = $e instanceof \PDOException ? (int) ($e->errorInfo[1] ?? 0) : 0;

        // When the database ends a deadlock victim's transaction itself, the platform's rollback then fails with
        // "There is no active transaction", which replaces the original error: the change was rolled back all the same.
        if (
            in_array($code, [1213, 1205], true) ||
            ($e instanceof \PDOException && (stripos($e->getMessage(), 'deadlock') !== false ||
                stripos($e->getMessage(), 'lock wait timeout') !== false ||
                stripos($e->getMessage(), 'no active transaction') !== false))
        ) {
            return new Conflict(
                'Another change to the same firms was in progress, so this change was not made. Try again.'
            );
        }

        return $e;
    }

    public function __construct(
        private EntityManager $entityManager,
        private IdentityAuditor $auditor,
        private Metadata $metadata
    ) {}

    // ---- save -----------------------------------------------------------------

    public function beforeSave(Entity $entity, SaveOptions $options): void
    {
        $type = $entity->getEntityType();

        if (!isset(IdentityPolicy::FOREIGN_KEYS[$type])) {
            return;
        }

        // The platform has already assigned the identifier of a new record when this hook
        // runs, and its API discards a client-supplied one; import is the route that could
        // carry identifiers in, so it is refused here (3.7).
        if ($options->get('import')) {
            throw new Forbidden('Import is not available for firms, contacts and enquiries.');
        }

        $isNew = $entity->isNew();

        $this->refuseLinkListChangeInSave($entity, $isNew);

        $this->checkLengths($entity, $type, $isNew);

        if (in_array($type, IdentityPolicy::STATUS_ENTITIES, true)) {
            $this->checkStatus($entity, $type, $isNew);
        }

        if ($type === 'Contact') {
            $this->checkPrimaryStaysLinked($entity);
            $this->checkNewFirmLinks($entity, $isNew);
        }

        if ($type === 'Account' && !$isNew && $entity->isAttributeChanged('parentId')) {
            $parentId = $entity->get('parentId');

            if (!IdentityPolicy::isEmpty($parentId)) {
                $this->assertNoParentCycle((string) $entity->getId(), (string) $parentId);
            }
        }

        if ($isNew) {
            return;
        }

        foreach ($this->changes($entity, $type) as [$relationship, $previous, $new]) {
            $this->auditor->record($relationship, $type, (string) $entity->getId(), $previous, $new);
        }
    }

    public function afterSave(Entity $entity): void
    {
        $type = $entity->getEntityType();

        if (!isset(IdentityPolicy::FOREIGN_KEYS[$type]) || !$entity->isNew()) {
            return;
        }

        foreach (IdentityPolicy::FOREIGN_KEYS[$type] as $attribute => $relationship) {
            $value = $entity->get($attribute);

            if (!IdentityPolicy::isEmpty($value)) {
                $this->auditor->record($relationship, $type, (string) $entity->getId(), '', (string) $value);
            }
        }
    }

    /** @return list<array{string, string, string}> relationship, previous, new */
    private function changes(Entity $entity, string $type): array
    {
        $out = [];

        foreach (IdentityPolicy::FOREIGN_KEYS[$type] as $attribute => $relationship) {
            if (!$entity->isAttributeChanged($attribute)) {
                continue;
            }

            $previous = (string) $entity->getFetched($attribute);
            $new = (string) $entity->get($attribute);

            if ($previous !== $new) {
                $out[] = [$relationship, $previous, $new];
            }
        }

        if (
            in_array($type, IdentityPolicy::STATUS_ENTITIES, true) &&
            $entity->isAttributeChanged('identityStatus')
        ) {
            $previous = $this->statusWord($entity->getFetched('identityStatus'));
            $new = $this->statusWord($entity->get('identityStatus'));

            if ($previous !== $new) {
                $out[] = [IdentityPolicy::REL_STATUS, $previous, $new];
            }
        }

        return $out;
    }

    /**
     * 3.8: input longer than a stored text field allows is a validation error, never a
     * database error. The limit is the field's maxLength (or len) in the metadata.
     */
    private function checkLengths(Entity $entity, string $type, bool $isNew): void
    {
        $fields = $this->metadata->get(['entityDefs', $type, 'fields']);

        foreach (is_array($fields) ? $fields : [] as $name => $definition) {
            if (!is_array($definition) || ($definition['type'] ?? null) !== 'varchar') {
                continue;
            }

            $limit = $definition['maxLength'] ?? ($definition['len'] ?? null);

            if (!is_int($limit) || $limit <= 0 || !$entity->has($name)) {
                continue;
            }

            if (!$isNew && !$entity->isAttributeChanged($name)) {
                continue;
            }

            $value = $entity->get($name);

            if (is_string($value) && mb_strlen($value) > $limit) {
                throw new BadRequest("The value of {$name} is longer than the {$limit} characters allowed.");
            }
        }
    }

    private function statusWord(mixed $value): string
    {
        return IdentityPolicy::isEmpty($value) ? IdentityPolicy::STATUS_ACTIVE : (string) $value;
    }

    private function checkStatus(Entity $entity, string $type, bool $isNew): void
    {
        $status = $this->statusWord($entity->get('identityStatus'));
        $successorId = $entity->get('successorId');

        if ($isNew) {
            if ($status !== IdentityPolicy::STATUS_ACTIVE || !IdentityPolicy::isEmpty($successorId)) {
                throw new BadRequest('A new record is active and has no successor.');
            }

            return;
        }

        if (!$entity->isAttributeChanged('identityStatus') && !$entity->isAttributeChanged('successorId')) {
            return;
        }

        $successor = IdentityPolicy::isEmpty($successorId) ?
            null : $this->entityManager->getEntityById($type, (string) $successorId);

        $problem = IdentityPolicy::statusProblem($status, $successorId, $successor !== null);

        if ($problem === null && !IdentityPolicy::isEmpty($successorId)) {
            $selfId = (string) $entity->getId();

            if ($selfId === (string) $successorId) {
                $problem = 'A record cannot be its own successor.';
            } elseif (IdentityPolicy::successorLoop($selfId, (string) $successorId, function (string $id) use ($type) {
                $next = $this->entityManager->getEntityById($type, $id);

                return $next ? $next->get('successorId') : null;
            })) {
                $problem = 'That successor would make a cycle.';
            }
        }

        if ($problem !== null) {
            throw new BadRequest($problem);
        }
    }

    private function checkPrimaryStaysLinked(Entity $entity): void
    {
        // Checked when the link list is part of this save (a new contact's links
        // are otherwise written after the save and checked on unrelate).
        $listInSave = $entity->isNew() ? $entity->has('accountsIds') : $entity->isAttributeChanged('accountsIds');

        if (!$listInSave) {
            return;
        }

        $linked = array_map('strval', (array) $entity->get('accountsIds'));

        if (IdentityPolicy::primaryFirmBroken($entity->get('accountId'), $linked)) {
            throw new BadRequest(
                'The primary firm must be one of the linked firms. ' .
                'Set another linked firm as primary, or clear the primary firm, in the same change.'
            );
        }
    }

    // ---- CRM-IDINT-002: no new link to a retired or superseded firm; no head-office loop -------

    /**
     * A contact save that adds a firm link, or changes the primary firm, to a firm that is retired or superseded is
     * refused. Links the contact already has are history and stay, whatever the firm's status now; nothing is
     * substituted for a refused firm.
     */
    private function checkNewFirmLinks(Entity $contact, bool $isNew): void
    {
        $contactId = (string) $contact->getId();
        $existing = $isNew ? [] : $this->currentFirmLinks($contactId);
        $oldPrimary = $isNew ? '' : (string) $contact->getFetched('accountId');

        foreach ($existing as $firmId) {
            self::$vetted[$contactId . '|' . $firmId] = 'existing';
        }

        $added = [];
        $primary = $contact->get('accountId');

        if (!IdentityPolicy::isEmpty($primary) && ($isNew || (string) $primary !== $oldPrimary)) {
            $added[] = (string) $primary;
        }

        if ($contact->has('accountsIds') && ($isNew || $contact->isAttributeChanged('accountsIds'))) {
            $added = array_merge($added, IdentityPolicy::addedIds($existing, array_map('strval', (array) $contact->get('accountsIds'))));
        }

        if ($oldPrimary !== '' && !in_array($oldPrimary, $added, true)) {
            self::$vetted[$contactId . '|' . $oldPrimary] = 'existing';
        }

        foreach (array_values(array_unique($added)) as $firmId) {
            $this->requireActiveFirm($firmId);
            // A primary firm moved onto a firm the contact already has is still a new primary: it was checked above.
            self::$vetted[$contactId . '|' . $firmId] = 'new';
        }
    }

    /** The firm must exist and be active; it is read with a lock, so a retirement in step with this change waits. */
    private function requireActiveFirm(string $firmId): void
    {
        $firm = $this->lockFirm($firmId);

        if ($firm !== null && IdentityPolicy::isInactiveStatus($firm->get('identityStatus'))) {
            throw new BadRequest(
                'That firm is retired or superseded and takes no new contacts. ' .
                'Link the contact to the firm that replaces it; nothing is substituted automatically.'
            );
        }
    }

    private function lockFirm(string $firmId): ?Entity
    {
        return $this->entityManager->getRDBRepository('Account')->forUpdate()->where(['id' => $firmId])->findOne();
    }

    /** @return list<string> the firm identifiers the contact is linked to now (read from the junction). */
    private function currentFirmLinks(string $contactId): array
    {
        $out = [];

        foreach ($this->entityManager->getRDBRepository(IdentityPolicy::JUNCTION)
            ->where(['contactId' => $contactId, 'deleted' => false])->find() as $row) {
            $out[] = (string) $row->get('accountId');
        }

        return $out;
    }

    /** Whether the contact already has this firm: as a firm link, or as its primary firm. */
    private function contactHasFirm(string $relationship, string $contactId, string $firmId): bool
    {
        if ($relationship === IdentityPolicy::REL_CONTACT_FIRM_LINK) {
            return in_array($firmId, $this->currentFirmLinks($contactId), true);
        }

        $contact = $this->entityManager->getEntityById('Contact', $contactId);

        return $contact !== null && (string) $contact->get('accountId') === $firmId;
    }

    /**
     * A firm cannot be its own head office, directly or through its branches. The firm's own row is locked first and
     * the chain above the new head office is read with locking reads, so two changes made at once that would
     * together make a loop are taken one after the other (or one of them is stopped by a deadlock, which is
     * reported as a retryable conflict): the second sees the first. Runs inside the change's own transaction.
     */
    private function assertNoParentCycle(string $selfId, string $parentId): void
    {
        if ($selfId === $parentId) {
            throw new BadRequest('A firm cannot be its own head office.');
        }

        $this->lockFirm($selfId);

        $loop = IdentityPolicy::parentLoop($selfId, $parentId, function (string $id): ?string {
            $firm = $this->lockFirm($id);

            return $firm ? $firm->get('parentId') : null;
        });

        if ($loop) {
            throw new BadRequest(
                'That head office would make a loop: a firm cannot be its own head office, directly or ' .
                'through its own branches.'
            );
        }
    }

    // ---- record input (create and update hooks) -------------------------------

    /**
     * S4: the link lists that only the link routes may change are refused inside a record
     * save too, so a script cannot change them on the record it runs against (the record
     * save is the only route that persists such a list; the record hooks below refuse the
     * same input earlier on the API routes).
     */
    private function refuseLinkListChangeInSave(Entity $entity, bool $isNew): void
    {
        foreach (IdentityPolicy::REFUSED_INPUT_ATTRIBUTES[$entity->getEntityType()] ?? [] as $attribute) {
            $carried = $isNew ?
                $entity->has($attribute) && !in_array($entity->get($attribute), [null, '', []], true) :
                $entity->isAttributeChanged($attribute);

            if ($carried) {
                throw $this->linkListInputRefusal();
            }
        }
    }

    private function linkListInputRefusal(): Forbidden
    {
        return new Forbidden(
            'Branches and predecessors are changed through the link routes, and a successor by ' .
            'retiring or superseding the record. They cannot be set in a record save.'
        );
    }

    /** A record create or update that carries a link list the link routes own is refused. */
    public function refuseLinkListInput(Entity $entity): void
    {
        foreach (IdentityPolicy::REFUSED_INPUT_ATTRIBUTES[$entity->getEntityType()] ?? [] as $attribute) {
            if ($entity->has($attribute)) {
                throw $this->linkListInputRefusal();
            }
        }
    }

    // ---- links: before the change (record link and unlink hooks) --------------

    /**
     * Refusals that need no audit and no change: a successor is never set by linking, and
     * the primary firm's link is never removed on its own. Called by the record link and
     * unlink hooks, which the platform runs before it relates or unrelates.
     */
    public function refuseLinkChange(Entity $entity, string $link, Entity $foreign, bool $relate): void
    {
        $type = $entity->getEntityType();

        if (isset(IdentityPolicy::EDIT_ONLY_LINKS[$type][$link])) {
            throw new Forbidden('Retire or supersede a record by editing it, not by linking.');
        }

        if ($relate && isset(IdentityPolicy::LINKS[$type][$link])) {
            [$relationship, $changedSide, $firmSide] = IdentityPolicy::LINKS[$type][$link];
            $changed = $changedSide === 'self' ? $entity : $foreign;
            $firm = $firmSide === 'self' ? $entity : $foreign;

            if (in_array($relationship, IdentityPolicy::CONTACT_FIRM_RELATIONSHIPS, true)) {
                $contactId = (string) $changed->getId();
                $firmId = (string) $firm->getId();

                if ($this->contactHasFirm($relationship, $contactId, $firmId)) {
                    self::$vetted[$contactId . '|' . $firmId] = 'existing';
                } else {
                    $this->requireActiveFirm($firmId);
                    self::$vetted[$contactId . '|' . $firmId] = 'new';
                }
            } elseif ($relationship === IdentityPolicy::REL_PARENT_FIRM && (string) $changed->getId() === (string) $firm->getId()) {
                throw new BadRequest('A firm cannot be its own head office.');
            }
        }

        if ($relate || !isset(IdentityPolicy::LINKS[$type][$link])) {
            return;
        }

        [$relationship, $changedSide, $firmSide] = IdentityPolicy::LINKS[$type][$link];

        if ($relationship !== IdentityPolicy::REL_CONTACT_FIRM_LINK) {
            return;
        }

        $changed = $changedSide === 'self' ? $entity : $foreign;
        $firm = $firmSide === 'self' ? $entity : $foreign;

        if (IdentityPolicy::unlinkRemovesPrimary($changed->get('accountId'), (string) $firm->getId())) {
            throw $this->primaryUnlinkRefusal();
        }
    }

    private function primaryUnlinkRefusal(): Forbidden
    {
        return new Forbidden(
            'This firm is the contact\'s primary firm. Set another linked firm as primary, ' .
            'or clear the primary firm, before removing the link.'
        );
    }

    // ---- links: after the change (hooks the platform calls on every relate) ----

    public function afterRelate(Entity $entity, string $link, Entity $foreign): void
    {
        $this->linkChanged($entity, $link, $foreign, true);
    }

    public function afterUnrelate(Entity $entity, string $link, Entity $foreign): void
    {
        $this->linkChanged($entity, $link, $foreign, false);
    }

    private function linkChanged(Entity $entity, string $link, Entity $foreign, bool $relate): void
    {
        $type = $entity->getEntityType();

        $editOnly = IdentityPolicy::EDIT_ONLY_LINKS[$type][$link] ?? null;
        $definition = IdentityPolicy::LINKS[$type][$link] ?? null;

        if ($editOnly !== null) {
            throw new Forbidden('Retire or supersede a record by editing it, not by linking.');
        }

        if ($definition === null) {
            return;
        }

        [$relationship, $changedSide, $firmSide, $kind, $attribute] = $definition;

        $changed = $changedSide === 'self' ? $entity : $foreign;
        $firmId = (string) ($firmSide === 'self' ? $entity : $foreign)->getId();
        $changedType = $changed->getEntityType();
        $changedId = (string) $changed->getId();

        if ($kind === IdentityPolicy::KIND_MANY_MANY) {
            $previous = $relate ? '' : $firmId;
            $new = $relate ? $firmId : '';
        } elseif ($relate) {
            $previous = $this->previousKey($changed, $kind, (string) $attribute);
            $new = $kind === IdentityPolicy::KIND_HAS_MANY ? $firmId : (string) $foreign->getId();
        } else {
            $previous = $kind === IdentityPolicy::KIND_HAS_MANY ? $firmId : (string) $foreign->getId();
            $new = '';
        }

        if ($previous === $new) {
            return;
        }

        if ($relate) {
            // Inside the change's transaction, so a refusal leaves nothing linked.
            if (in_array($relationship, IdentityPolicy::CONTACT_FIRM_RELATIONSHIPS, true)) {
                if ((self::$vetted[$changedId . '|' . $firmId] ?? null) !== 'existing') {
                    $this->requireActiveFirm($firmId);
                }
            } elseif ($relationship === IdentityPolicy::REL_PARENT_FIRM) {
                $this->assertNoParentCycle($changedId, $firmId);
            }
        }

        // Backstop for a contact's primary firm: its link is never removed on its own.
        if (
            !$relate &&
            $relationship === IdentityPolicy::REL_CONTACT_FIRM_LINK &&
            IdentityPolicy::unlinkRemovesPrimary($changed->get('accountId'), $firmId)
        ) {
            throw $this->primaryUnlinkRefusal();
        }

        $ledgerKey = implode('|', [$changedType, $changedId, $relationship, $firmId]);
        $state = $relate ? 'linked' : 'unlinked';

        if ((self::$linkState[$ledgerKey] ?? null) === $state) {
            return;
        }

        $this->auditor->record($relationship, $changedType, $changedId, $previous, $new);

        self::$linkState[$ledgerKey] = $state;
    }

    /**
     * The identifier a foreign key held before a relate, as far as the record in hand
     * knows it. For a link whose key is on the foreign record (hasMany) it is the value
     * that record was loaded with; a record the platform only identified (relate by
     * identifier) has none loaded, so the key is taken to have been empty. For a link
     * whose key is on the record itself (belongsTo) the platform's mapper has already
     * overwritten the value in hand, so the previous key is not known and is taken to
     * have been empty (the platform's own use of such a relate is only to set a primary
     * firm where there was none).
     */
    private function previousKey(Entity $changed, string $kind, string $attribute): string
    {
        if ($kind !== IdentityPolicy::KIND_HAS_MANY || $attribute === '' || !$changed->has($attribute)) {
            return '';
        }

        return (string) $changed->get($attribute);
    }

    public function afterMassRelate(Entity $entity, string $link, Select $query): void
    {
        $type = $entity->getEntityType();

        if (!in_array($link, IdentityPolicy::BULK_REFUSED_LINKS[$type] ?? [], true)) {
            return;
        }

        // The relation object runs this in a transaction, so the refusal leaves nothing linked.
        throw new Forbidden('Bulk linking is not available for identity relationships. Link records one at a time.');
    }

    // ---- remove ---------------------------------------------------------------

    public function beforeRemove(Entity $entity): void
    {
        throw $this->removalRefusal();
    }

    public function removalRefusal(): Forbidden
    {
        return new Forbidden(
            'Identity records (firms, contacts and their audit history) are never deleted. Retire a firm or contact, or supersede it with a successor.'
        );
    }
}
