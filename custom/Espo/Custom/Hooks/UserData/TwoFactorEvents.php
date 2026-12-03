<?php

namespace Espo\Custom\Hooks\UserData;

use Espo\Core\Hook\Hook\AfterSave;
use Espo\Custom\Classes\Security\SecurityAuditor;
use Espo\Entities\AuthToken;
use Espo\Entities\User;
use Espo\ORM\Entity;
use Espo\ORM\EntityManager;
use Espo\ORM\Repository\Option\SaveOptions;

/**
 * CRM-ACC-001C (item 8): a second factor enrolled or removed is audited like a password event (actor, target, time,
 * kind; never a code or a secret). Removing the factor also ends the account's earlier sessions.
 */
class TwoFactorEvents implements AfterSave
{
    public function __construct(
        private SecurityAuditor $auditor,
        private EntityManager $entityManager,
    ) {}

    public function afterSave(Entity $entity, SaveOptions $options): void
    {
        if (!$entity->isAttributeChanged('auth2FA')) {
            return;
        }

        $userId = (string) $entity->get('userId');
        $user = $this->entityManager->getEntityById(User::ENTITY_TYPE, $userId);

        if (!$user instanceof User || $user->isApi() || $user->isSystem()) {
            return;
        }

        $enrolled = $entity->get('auth2FA') === true;

        if ($entity->isNew() && !$enrolled) {
            return;
        }

        if (!$enrolled) {
            $tokens = $this->entityManager
                ->getRDBRepository(AuthToken::ENTITY_TYPE)
                ->where(['userId' => $userId, 'isActive' => true])
                ->find();

            foreach ($tokens as $token) {
                $token->set('isActive', false);

                $this->entityManager->saveEntity($token);
            }
        }

        $this->auditor->record(
            $enrolled ? SecurityAuditor::KIND_2FA_ENROLLED : SecurityAuditor::KIND_2FA_REMOVED,
            $userId,
            (string) $user->getUserName()
        );
    }
}
