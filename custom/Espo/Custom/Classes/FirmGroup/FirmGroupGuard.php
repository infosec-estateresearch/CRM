<?php

namespace Espo\Custom\Classes\FirmGroup;

use Espo\Core\Acl;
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

    public function __construct(private EntityManager $entityManager, private Acl $acl)
    {}

    /**
     * Choosing a group is group management: it needs edit access to groups, which ER User has and ER Import (the
     * legacy loader) and ER Reader do not, so nothing is grouped automatically from legacy data.
     */
    public function requireGroupManager(): void
    {
        if (!$this->acl->checkScope(self::ENTITY, 'edit')) {
            throw new Forbidden('Choosing a firm\'s group needs permission to manage groups.');
        }
    }

    public function checkFirmSave(Entity $firm, SaveOptions $options): void
    {
        if ($firm->isNew()) {
            $target = $firm->get('firmGroupId');

            if (!IdentityPolicy::isEmpty($target)) {
                $this->requireGroupManager();
                // Locked until the firm is saved, so the group cannot be retired in between.
                $this->activeGroup((string) $target, true);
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

        $this->requireGroupManager();
        $target = $firm->get('firmGroupId');

        if (!IdentityPolicy::isEmpty($target)) {
            $this->activeGroup((string) $target, true);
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

    /**
     * Whether the group has a member, read with a lock so it sees every move already committed and holds off any
     * move still to come (a move locks the same group row first, so the two are taken one after the other).
     */
    public function hasMembers(string $groupId): bool
    {
        return $this->entityManager->getRDBRepository('Account')->forUpdate()
            ->select(['id'])->where(['firmGroupId' => $groupId])->limit(0, 1)->findOne() !== null;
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

        if ($problem === null && $status !== IdentityPolicy::STATUS_ACTIVE) {
            // Take the group's row lock before counting, as a move does before it adds a member.
            $this->activeGroupRow((string) $group->getId());

            if ($this->hasMembers((string) $group->getId())) {
                $problem = 'A group with member firms cannot be retired or superseded. Move its firms out first.';
            }
        }

        if ($problem !== null) {
            throw new BadRequest($problem);
        }
    }

    /** Locks the group's row (whatever its status): serialises retirement against moves into the group. */
    private function activeGroupRow(string $id): void
    {
        $this->entityManager->getRDBRepository(self::ENTITY)->forUpdate()->where(['id' => $id])->findOne();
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
