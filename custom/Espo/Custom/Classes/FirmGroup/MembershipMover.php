<?php

namespace Espo\Custom\Classes\FirmGroup;

use Espo\Core\Acl;
use Espo\Core\Exceptions\BadRequest;
use Espo\Core\Exceptions\Conflict;
use Espo\Core\Exceptions\Forbidden;
use Espo\Core\Exceptions\NotFound;
use Espo\Custom\Classes\Identity\IdentityPolicy;
use Espo\ORM\EntityManager;

/**
 * CRM-FG-001: the one operation that changes the group of an existing firm.
 *
 * A move states the group the firm is expected to be in now (null for none) and the group it is to be in (null for
 * none). Inside one transaction the firm row is locked, so two simultaneous moves of the same firm are taken one
 * after the other; the second one then finds the firm is no longer where it expected and changes nothing (409). The
 * target group row is locked too, so retiring it cannot race an addition. The save runs the identity guard, which
 * writes the identity audit record and refuses the change when it cannot (nothing is then changed: one transaction).
 */
class MembershipMover
{
    public function __construct(
        private EntityManager $entityManager,
        private Acl $acl,
        private FirmGroupGuard $guard
    ) {}

    public function move(string $firmId, ?string $expectedGroupId, ?string $targetGroupId): bool
    {
        $expected = IdentityPolicy::isEmpty($expectedGroupId) ? null : $expectedGroupId;
        $target = IdentityPolicy::isEmpty($targetGroupId) ? null : $targetGroupId;

        return $this->entityManager->getTransactionManager()->run(
            function () use ($firmId, $expected, $target): bool {
                $firm = $this->entityManager->getRDBRepository('Account')->forUpdate()
                    ->where(['id' => $firmId])->findOne();

                if (!$firm) {
                    throw new NotFound();
                }

                if (!$this->acl->checkEntityEdit($firm)) {
                    throw new Forbidden();
                }

                $current = IdentityPolicy::isEmpty($firm->get('firmGroupId')) ? null : (string) $firm->get('firmGroupId');

                if ($current !== $expected) {
                    throw new Conflict('The firm is no longer in the group it was expected to be in. Nothing was changed.');
                }

                if ($target === $current) {
                    return false;
                }

                $this->guard->requireGroupManager();

                if ($target !== null) {
                    $this->guard->activeGroup($target, true);
                }

                $firm->set('firmGroupId', $target);
                $this->entityManager->saveEntity($firm, [FirmGroupGuard::MOVE_OPTION => true]);

                return true;
            }
        );
    }
}
