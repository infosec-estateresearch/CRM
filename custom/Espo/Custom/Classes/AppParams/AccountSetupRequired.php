<?php

namespace Espo\Custom\Classes\AppParams;

use Espo\Custom\Classes\Security\AccountState;
use Espo\Entities\User;
use Espo\Tools\App\AppParam;

/**
 * CRM-ACC-001C: replaces the platform's own auth2FARequired parameter, which covers regular users only and says
 * nothing about a temporary password. The client's own dialog opens when this is true and leads to the user's
 * Security screen, where the authenticator is enrolled. That dialog cannot be dismissed and does not offer the
 * password change, so while the second factor is deferred (development only, see AccountState) it is not shown: the
 * account is still restricted by the server until its password is changed, and every refusal says how to change it
 * (your name, top right, then Change Password).
 */
class AccountSetupRequired implements AppParam
{
    public function __construct(
        private User $user,
        private AccountState $state,
    ) {}

    public function get(): bool
    {
        return $this->state->isHuman($this->user) &&
            !$this->state->deferred() &&
            !$this->state->isClear($this->user);
    }
}
