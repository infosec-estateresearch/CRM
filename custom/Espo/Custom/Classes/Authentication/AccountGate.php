<?php

namespace Espo\Custom\Classes\Authentication;

use Espo\Core\Api\Request;
use Espo\Core\Authentication\AuthenticationData;
use Espo\Core\Authentication\Hook\OnLogin;
use Espo\Core\Authentication\Result;
use Espo\Core\Exceptions\Forbidden;
use Espo\Core\Exceptions\ServiceUnavailable;
use Espo\Custom\Classes\Security\AccountState;
use Espo\Custom\Classes\Security\RestrictedSessionRoutes;
use Throwable;

/**
 * CRM-ACC-001C (items 5 and 8): the server-side gate for human accounts. It runs on the platform's own login hook,
 * which runs on every request that carries credentials or a session token (web, API with password, API with token,
 * entry points), so there is no route around it. An account that still has a temporary password, or has no
 * authenticator enrolled, or is signing in while the second-factor settings do not hold, may only make the
 * requests of RestrictedSessionRoutes; every other request is refused with 403 before any business route runs.
 * Only the account's own successful password change clears the temporary-password flag, and only a verified
 * authenticator enrolment clears the enrolment condition (see Hooks/User/PasswordEvents.php).
 *
 * The platform itself asks for the code at password sign-in once an authenticator is enrolled and the settings
 * hold. A result that still waits for the code is passed through: it is refused by the platform.
 */
class AccountGate implements OnLogin
{
    public function __construct(private AccountState $state)
    {
    }

    public function process(Result $result, AuthenticationData $data, Request $request): void
    {
        if (!$result->isSuccess()) {
            return;
        }

        $user = $result->getUser();

        if ($user === null || !$this->state->isHuman($user)) {
            return;
        }

        if ($user->isPortal()) {
            throw new Forbidden('Portal accounts do not sign in to this application.');
        }

        if ($this->state->isClear($user)) {
            return;
        }

        $permitted = RestrictedSessionRoutes::permits(
            $request->getMethod(),
            $request->getResourcePath(),
            (string) $user->getId(),
            $this->bodyUserId($request),
            $this->state->securityRoutesOpen(),
            $request->hasQueryParam('entryPoint')
        );

        if (!$permitted) {
            // Answered 403 as the platform's own refusals are. It is deliberately not a Forbidden: the platform
            // counts every Forbidden raised by a login hook as a failed sign-in of the caller's address, and a
            // restricted account's screen makes several refused requests at once, which would lock the address
            // (every account behind it) out for a minute. This request was signed in correctly; it is only refused.
            throw new ServiceUnavailable(
                $this->state->deferred()
                    ? 'This account must change its temporary password first: open your profile (your name, top right) ' .
                        'and choose Change Password.'
                    : 'This account must change its temporary password and set up its second factor first.',
                403
            );
        }
    }

    private function bodyUserId(Request $request): ?string
    {
        try {
            $id = $request->getParsedBody()->id ?? null;
        } catch (Throwable) {
            return null;
        }

        return is_string($id) ? $id : null;
    }
}
