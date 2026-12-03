<?php

namespace Espo\Custom\Classes\Security;

use Espo\Core\Exceptions\Forbidden;
use Espo\Entities\User;
use Espo\ORM\EntityManager;
use Throwable;

/**
 * CRM-ACC-001C (item 6, A17): writes one SecurityEvent record for a password or second-factor event: actor, target,
 * UTC time and kind. Nothing secret is ever passed in or stored: no password, no hash, no code, no authenticator
 * secret. The record is read back; if it cannot be stored the caller is refused.
 */
class SecurityAuditor
{
    public const ENTITY = 'SecurityEvent';
    public const WRITE_OPTION = 'securityEventWrite';

    public const KIND_CREATED = 'passwordCreated';
    public const KIND_RESET = 'passwordReset';
    public const KIND_OWN_CHANGE = 'passwordOwnChange';
    public const KIND_CONSOLE = 'passwordConsole';
    public const KIND_2FA_ENROLLED = 'secondFactorEnrolled';
    public const KIND_2FA_REMOVED = 'secondFactorRemoved';

    public function __construct(
        private EntityManager $entityManager,
        private User $actor,
    ) {}

    public function record(string $kind, string $targetId, string $targetName): void
    {
        try {
            $event = $this->entityManager->getNewEntity(self::ENTITY);

            $event->set([
                'name' => $kind . ' ' . $targetName,
                'occurredAt' => gmdate('Y-m-d H:i:s'),
                'kind' => $kind,
                'actorId' => (string) $this->actor->getId(),
                'actorName' => (string) $this->actor->getUserName(),
                'targetId' => $targetId,
                'targetName' => $targetName,
            ]);

            $this->entityManager->saveEntity($event, [self::WRITE_OPTION => true]);

            $stored = $this->entityManager->getEntityById(self::ENTITY, $event->getId());

            if (!$stored || $stored->get('kind') !== $kind || $stored->get('targetId') !== $targetId) {
                throw new \RuntimeException('read-back differs');
            }
        } catch (Throwable) {
            throw new Forbidden('The security audit record could not be stored.');
        }
    }
}
