<?php

namespace Espo\Custom\Classes\FirmGroup;

use Espo\Core\Exceptions\BadRequest;
use Espo\Core\Exceptions\Forbidden;
use Espo\Custom\Classes\Identity\IdentityPolicy;
use Espo\ORM\Entity;
use Espo\ORM\EntityManager;
use Espo\ORM\Repository\Option\SaveOptions;

/**
 * CRM-FG-001: what may change a firm's group and a group itself.
 *
 * A firm belongs to at most one group (Account.firmGroupId). That value is written by exactly two things: the creation
 * of the firm (a group may be chosen then) and MembershipMover, which alone sets the save option MOVE_OPTION. Every
 * other route (record edit, mass update, link or unlink from the group's side, scripts, import, merge) is refused, so
 * no change can reach the firm without the move's checks and the identity audit record the identity guard writes (and
 * refuses the change without). A group is never deleted or merged; it is retired or superseded, and only while it has
 * no members.
 */
class FirmGroupGuard
{
    /** A save option only server code sets: MembershipMover. */
    public const MOVE_OPTION = 'firmGroupMove';

    public const ENTITY = 'FirmGroup';

    public function __construct(private EntityManager $entityManager)
    {}

    public function checkFirmSave(Entity $firm, SaveOptions $options): void
    {
        if ($firm->isNew()) {
            $target = $firm->get('firmGroupId');

            if (!IdentityPolicy::isEmpty($target)) {
                $this->activeGroup((string) $target);
            }

            return;
        }

        if (!$firm->isAttributeChanged('firmGroupId')) {
            return;
        }

        if ($options->get(self::MOVE_OPTION) !== true) {
            throw new Forbidden(
                'A firm\'s group is changed only by moving the firm (it states the group it leaves). ' .
                'It cannot be changed by editing the firm.'
            );
        }

        $target = $firm->get('firmGroupId');

        if (!IdentityPolicy::isEmpty($target)) {
            $this->activeGroup((string) $target);
        }
    }

    /** The group, which must exist and be active: a retired or superseded group takes no new members. */
    public function activeGroup(string $id, bool $lock = false): Entity
    {
        $builder = $this->entityManager->getRDBRepository(self::ENTITY);

        if ($lock) {
            $builder = $builder->forUpdate();
        }

        $group = $builder->where(['id' => $id])->findOne();

        if (!$group) {
            throw new BadRequest('That group does not exist.');
        }

        if ((string) $group->get('identityStatus') !== IdentityPolicy::STATUS_ACTIVE &&
            !IdentityPolicy::isEmpty($group->get('identityStatus'))) {
            throw new BadRequest('That group is retired or superseded and takes no new members.');
        }

        return $group;
    }

    public function memberCount(string $groupId): int
    {
        return $this->entityManager->getRDBRepository('Account')->where(['firmGroupId' => $groupId])->count();
    }

    public function checkGroupSave(Entity $group): void
    {
        $isNew = $group->isNew();

        foreach (['membersIds', 'membersColumns', 'predecessorsIds'] as $attribute) {
            $carried = $isNew ?
                $group->has($attribute) && !in_array($group->get($attribute), [null, '', []], true) :
                $group->isAttributeChanged($attribute);

            if ($carried) {
                throw $this->relationRefusal();
            }
        }

        $status = IdentityPolicy::isEmpty($group->get('identityStatus')) ?
            IdentityPolicy::STATUS_ACTIVE : (string) $group->get('identityStatus');
        $successorId = $group->get('successorId');

        if ($isNew) {
            if ($status !== IdentityPolicy::STATUS_ACTIVE || !IdentityPolicy::isEmpty($successorId)) {
                throw new BadRequest('A new group is active and has no successor.');
            }

            return;
        }

        if (!$group->isAttributeChanged('identityStatus') && !$group->isAttributeChanged('successorId')) {
            return;
        }

        $successor = IdentityPolicy::isEmpty($successorId) ?
            null : $this->entityManager->getEntityById(self::ENTITY, (string) $successorId);

        $problem = IdentityPolicy::statusProblem($status, $successorId, $successor !== null);

        if ($problem === null && !IdentityPolicy::isEmpty($successorId)) {
            $selfId = (string) $group->getId();

            if ($selfId === (string) $successorId) {
                $problem = 'A group cannot be its own successor.';
            } elseif (IdentityPolicy::successorLoop($selfId, (string) $successorId, function (string $id) {
                $next = $this->entityManager->getEntityById(self::ENTITY, $id);

                return $next ? $next->get('successorId') : null;
            })) {
                $problem = 'That successor would make a cycle.';
            } elseif ($successor && (string) $successor->get('identityStatus') === IdentityPolicy::STATUS_RETIRED) {
                $problem = 'The successor must not be a retired group.';
            }
        }

        if ($problem === null && $status !== IdentityPolicy::STATUS_ACTIVE &&
            $this->memberCount((string) $group->getId()) > 0) {
            $problem = 'A group with member firms cannot be retired or superseded. Move its firms out first.';
        }

        if ($problem !== null) {
            throw new BadRequest($problem);
        }
    }

    public function relationRefusal(): Forbidden
    {
        return new Forbidden(
            'Group membership is changed only by moving a firm: it cannot be linked, unlinked or edited from the group.'
        );
    }

    public function removalRefusal(): Forbidden
    {
        return new Forbidden('Groups are never deleted or merged. Retire a group, or supersede it with a successor.');
    }
}
