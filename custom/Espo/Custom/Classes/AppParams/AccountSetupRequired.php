<?php

namespace Espo\Custom\Classes\AppParams;

use Espo\Custom\Classes\Security\AccountState;
use Espo\Entities\User;
use Espo\Tools\App\AppParam;

/**
 * CRM-ACC-001C: replaces the platform's own auth2FARequired parameter, which covers regular users only and says
 * nothing about a temporary password. The client's own dialog opens when this is true and leads to the user's
 * Security screen, where the password is changed and the authenticator is enrolled.
 */
class AccountSetupRequired implements AppParam
{
    public function __construct(
        private User $user,
        private AccountState $state,
    ) {}

    public function get(): bool
    {
        return $this->state->isHuman($this->user) && !$this->state->isClear($this->user);
    }
}
