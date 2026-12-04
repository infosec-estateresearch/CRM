<?php

namespace Espo\Custom\Classes\AppParams;

use Espo\Custom\Classes\Security\AccountState;
use Espo\Entities\User;
use Espo\Tools\App\AppParam;

/**
 * True while a human account still has a temporary password. The client's Home page uses it to show the platform's own
 * Change Password dialog instead of a page whose requests the server refuses (see AccountGate). It says nothing about the
 * second factor, which has its own parameter (AccountSetupRequired).
 */
class PasswordChangeRequired implements AppParam
{
    public function __construct(
        private User $user,
        private AccountState $state,
    ) {}

    public function get(): bool
    {
        return $this->state->isHuman($this->user) && $this->state->mustChangePassword($this->user);
    }
}
