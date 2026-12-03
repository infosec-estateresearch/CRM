<?php

namespace Espo\Custom\Hooks\User;

use Espo\Core\Hook\Hook\AfterSave;
use Espo\Core\Hook\Hook\BeforeSave;
use Espo\Core\Utils\Metadata;
use Espo\Custom\Classes\Security\SecurityAuditor;
use Espo\Entities\AuthToken;
use Espo\Entities\User;
use Espo\ORM\Entity;
use Espo\ORM\EntityManager;
use Espo\ORM\Repository\Option\SaveOptions;

/**
 * CRM-ACC-001C (items 4 to 6): every write of a human account's password passes here, whichever route wrote it
 * (the user screens, the API, the console). Nothing else sets or clears the flag, which no request can carry.
 *
 *  - The account's own change (the signed-in person is the account) clears passwordChangeRequired.
 *  - Any other write sets it: a creation, an administrator's reset, a console reset. The account must then choose a
 *    password of its own before it can do anything else (Classes/Authentication/AccountGate.php). The console
 *    command that sets the password of a named tooling account is the one exception (no person ever reads that
 *    secret): the flag is left off for it.
 *  - Every earlier session of the account ends: its tokens are made inactive, on top of the platform's own
 *    password version.
 *  - One SecurityEvent is recorded: actor, target, time, kind. Never the password.
 */
class PasswordEvents implements BeforeSave, AfterSave
{
    public function __construct(
        private User $actor,
        private SecurityAuditor $auditor,
        private EntityManager $entityManager,
        private Metadata $metadata,
    ) {}

    public function beforeSave(Entity $entity, SaveOptions $options): void
    {
        if (!$this->applies($entity)) {
            return;
        }

        $entity->set('passwordChangeRequired', $this->kind($entity) !== SecurityAuditor::KIND_OWN_CHANGE &&
            !$this->isToolingConsoleChange($entity));
    }

    public function afterSave(Entity $entity, SaveOptions $options): void
    {
        if (!$this->applies($entity)) {
            return;
        }

        $tokens = $this->entityManager
            ->getRDBRepository(AuthToken::ENTITY_TYPE)
            ->where(['userId' => $entity->getId(), 'isActive' => true])
            ->find();

        foreach ($tokens as $token) {
            $token->set('isActive', false);

            $this->entityManager->saveEntity($token);
        }

        $this->auditor->record($this->kind($entity), (string) $entity->getId(), (string) $entity->get('userName'));
    }

    private function applies(Entity $entity): bool
    {
        return $entity instanceof User &&
            !$entity->isApi() &&
            !$entity->isSystem() &&
            $entity->isAttributeChanged('password');
    }

    private function kind(Entity $entity): string
    {
        if ($entity->isNew()) {
            return SecurityAuditor::KIND_CREATED;
        }

        if ($this->actor->isSystem()) {
            return SecurityAuditor::KIND_CONSOLE;
        }

        return $this->actor->getId() === $entity->getId() ?
            SecurityAuditor::KIND_OWN_CHANGE :
            SecurityAuditor::KIND_RESET;
    }

    private function isToolingConsoleChange(Entity $entity): bool
    {
        if ($this->kind($entity) !== SecurityAuditor::KIND_CONSOLE) {
            return false;
        }

        $accounts = $this->metadata->get(['app', 'toolingAccounts']);

        return is_array($accounts) &&
            in_array(strtolower((string) $entity->get('userName')), array_map('strtolower', array_keys($accounts)), true);
    }
}
