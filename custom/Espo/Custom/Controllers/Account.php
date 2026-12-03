<?php

namespace Espo\Custom\Controllers;

use Espo\Core\Api\Request;
use Espo\Core\Exceptions\BadRequest;
use Espo\Custom\Classes\FirmGroup\MembershipMover;
use Espo\Modules\Crm\Controllers\Account as PlatformAccount;

class Account extends PlatformAccount
{
    /**
     * POST /Account/action/moveToGroup {id, expectedGroupId, groupId}: the one way to change an existing firm's group.
     * expectedGroupId must be sent (null: the firm is expected to have no group); groupId null leaves the group.
     */
    public function postActionMoveToGroup(Request $request): bool
    {
        $body = $request->getParsedBody();
        $id = $body->id ?? null;

        if (!is_string($id) || $id === '' || !property_exists($body, 'expectedGroupId') || !property_exists($body, 'groupId')) {
            throw new BadRequest('id, expectedGroupId and groupId are needed (null for no group).');
        }

        foreach (['expectedGroupId', 'groupId'] as $key) {
            if ($body->$key !== null && !is_string($body->$key)) {
                throw new BadRequest("{$key} must be a group id or null.");
            }
        }

        return $this->injectableFactory->create(MembershipMover::class)->move($id, $body->expectedGroupId, $body->groupId);
    }
}
