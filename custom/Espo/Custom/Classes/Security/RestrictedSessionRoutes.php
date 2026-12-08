<?php

namespace Espo\Custom\Classes\Security;

/**
 * CRM-ACC-001C (items 5 and 8): the only requests a restricted human account may make. Everything else is refused,
 * by default. Method and path are compared exactly (the path is the resource path of the request, without the query).
 *
 *  - read the sign-in data, the interface definitions and the labels the screen needs to draw itself, and the
 *    root request with which the screen finishes signing in (it only sets the sign-in cookie);
 *  - sign out;
 *  - change the own password, read the own record (the profile screen holds the Change Password action), and read
 *    and set the own second factor (the own account only).
 *
 * While the second-factor settings do not hold, the three security routes are not allowed either: nothing can be
 * enrolled then, and the account can only look at the screen and sign out.
 */
class RestrictedSessionRoutes
{
    private const SCREEN = [
        'GET /',
        'GET /App/user',
        'GET /Metadata',
        'GET /I18n',
        'POST /App/destroyAuthToken',
        // The two reads the navigation bar repeats every few seconds, about the signed-in person's own notifications only;
        // refused, they would raise an access-denied message again and again.
        'GET /Notification/action/notReadCount',
        'GET /PopupNotification/action/grouped',
        // The definitions the own profile screen draws itself with (no data).
        'GET /User/layout/detail',
        'GET /User/layout/sidePanelsDetail',
        'GET /User/layout/bottomPanelsDetail',
    ];

    private const SECURITY = [
        'PUT /UserSecurity/password',
        'POST /UserSecurity/action/getTwoFactorUserSetupData',
    ];

    public static function permits(
        string $method,
        string $path,
        string $userId,
        ?string $bodyUserId,
        bool $securityRoutes,
        bool $entryPoint = false
    ): bool {
        // Entry points (downloads, images, avatars and the like) are served from the site root with the same
        // resource path as the interface's root request; none of them is open to a restricted account.
        if ($entryPoint) {
            return false;
        }

        $key = strtoupper($method) . ' ' . $path;

        if (in_array($key, self::SCREEN, true)) {
            return true;
        }

        if (!$securityRoutes || $userId === '') {
            return false;
        }

        if ($key === 'POST /UserSecurity/action/getTwoFactorUserSetupData') {
            // An administrator may set up the second factor of another account through this route; a restricted
            // session may only do it for its own account.
            return $bodyUserId !== null && hash_equals($userId, $bodyUserId);
        }

        if (in_array($key, self::SECURITY, true)) {
            return true;
        }

        $matches = [];

        if (
            in_array(strtoupper($method), ['GET', 'PUT'], true) &&
            preg_match('#^/UserSecurity/([A-Za-z0-9]{1,64})$#', $path, $matches) === 1
        ) {
            return hash_equals($userId, $matches[1]);
        }

        // The own profile screen, where the password is changed: read the own record, nothing else.
        if (
            strtoupper($method) === 'GET' &&
            preg_match('#^/User/([A-Za-z0-9]{1,64})$#', $path, $matches) === 1
        ) {
            return hash_equals($userId, $matches[1]);
        }

        return false;
    }
}
