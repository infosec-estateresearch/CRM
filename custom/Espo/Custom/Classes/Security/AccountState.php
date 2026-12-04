<?php

namespace Espo\Custom\Classes\Security;

use Espo\Core\Utils\Config;
use Espo\Entities\User;
use Espo\Entities\UserData;
use Espo\ORM\EntityManager;

/**
 * CRM-ACC-001C (items 5 and 8): what a human account must still do before it may use the application.
 *
 * A human account (administrator or regular user) has a clear state only when its password is not a temporary one
 * (the flag passwordChangeRequired is off) and an authenticator application is enrolled as its second factor, and
 * the two settings that make the platform ask for the second factor at sign-in hold. Everything else is restricted.
 * API-key accounts and the system account are not human accounts.
 *
 * Development only, and only on the Product Owner's explicit instruction: the configuration key
 * crmSecondFactorDeferred (the boolean true, set by scripts/second_factor_deferral.sh and never by the settings
 * screen) leaves the authenticator for later. While it is true an account is clear as soon as its password is not a
 * temporary one. The release script for beta sets it to false and reads it back.
 */
class AccountState
{
    public const METHOD = 'Totp';
    public const DEFERRED_KEY = 'crmSecondFactorDeferred';

    public function __construct(
        private EntityManager $entityManager,
        private Config $config,
    ) {}

    public function isHuman(User $user): bool
    {
        return $user->isAdmin() || $user->isRegular() || $user->isPortal();
    }

    /**
     * The settings that make the platform's own sign-in step ask for the code. An administrator can switch them off
     * in the settings screen; while they are off no human account is clear.
     */
    public function settingsHold(): bool
    {
        $methods = $this->config->get('auth2FAMethodList');

        return $this->config->get('auth2FA') === true &&
            is_array($methods) &&
            in_array(self::METHOD, $methods, true);
    }

    /** Strictly the boolean true: a string, a number or a list leaves the second factor required. */
    public function deferred(): bool
    {
        return $this->config->get(self::DEFERRED_KEY) === true;
    }

    /** Whether the own-password and own-security routes are open to a restricted session. */
    public function securityRoutesOpen(): bool
    {
        return $this->settingsHold() || $this->deferred();
    }

    public function isEnrolled(User $user): bool
    {
        $data = $this->entityManager
            ->getRDBRepository(UserData::ENTITY_TYPE)
            ->where(['userId' => $user->getId()])
            ->findOne();

        return $data !== null &&
            $data->get('auth2FA') === true &&
            $data->get('auth2FAMethod') === self::METHOD &&
            (string) $data->get('auth2FATotpSecret') !== '';
    }

    public function mustChangePassword(User $user): bool
    {
        // Read again from the database: the flag must not depend on which attributes the sign-in loaded.
        $stored = $this->entityManager->getEntityById(User::ENTITY_TYPE, $user->getId());

        return $stored === null || $stored->get('passwordChangeRequired') !== false;
    }

    /** True when the account has nothing left to do. */
    public function isClear(User $user): bool
    {
        if ($this->deferred()) {
            return !$this->mustChangePassword($user);
        }

        return $this->settingsHold() && !$this->mustChangePassword($user) && $this->isEnrolled($user);
    }
}
