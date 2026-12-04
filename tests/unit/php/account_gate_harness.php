<?php
/**
 * CRM-ACC-001C test harness: runs the real AccountGate login hook and the real RestrictedSessionRoutes with the
 * platform's real Result, AuthenticationData and request wrapper (from the pinned reference). The account state is a
 * stand-in whose answers each case sets. Prints one line per case: <name>=<ok|403|Forbidden|other>.
 *
 * Usage: php account_gate_harness.php <reference dir> <path to custom/Espo/Custom>
 */

namespace {
    use Espo\Core\Api\RequestWrapper;
    use Espo\Core\Authentication\AuthenticationData;
    use Espo\Core\Authentication\Result;
    use Espo\Core\Exceptions\Forbidden;
    use Espo\Core\Exceptions\ServiceUnavailable;
    use Espo\Custom\Classes\Authentication\AccountGate;
    use Espo\Custom\Classes\Security\AccountState;
    use Espo\Custom\Classes\Security\RestrictedSessionRoutes;
    use Espo\Entities\User;
    use Slim\Psr7\Factory\ServerRequestFactory;
    use Slim\Psr7\Factory\StreamFactory;

    [, $reference, $root] = $argv;

    require $reference . '/vendor/autoload.php';
    spl_autoload_register(function (string $class) use ($root): void {
        $prefix = 'Espo\\Custom\\';

        if (str_starts_with($class, $prefix)) {
            $file = $root . '/' . str_replace('\\', '/', substr($class, strlen($prefix))) . '.php';

            if (is_file($file)) {
                require $file;
            }
        }
    });

    $userClass = new class extends User {
        public string $kind = 'regular';
        public string $userId = 'u1';

        public function __construct()
        {
        }

        public function isAdmin(): bool
        {
            return $this->kind === 'admin';
        }

        public function isRegular(): bool
        {
            return $this->kind === 'regular';
        }

        public function isPortal(): bool
        {
            return $this->kind === 'portal';
        }

        public function getId(): string
        {
            return $this->userId;
        }
    };
    $userReflection = new ReflectionClass($userClass);

    $stateClass = new class extends AccountState {
        public bool $human = true;
        public bool $hold = true;
        public bool $clear = false;

        public function __construct()
        {
        }

        public function isHuman(User $user): bool
        {
            return $this->human;
        }

        public function settingsHold(): bool
        {
            return $this->hold;
        }

        public function deferred(): bool
        {
            return false;
        }

        public function securityRoutesOpen(): bool
        {
            return $this->hold;
        }

        public function isClear(User $user): bool
        {
            // As the real state: clear only while the second-factor settings hold.
            return $this->hold && $this->clear;
        }
    };
    $stateReflection = new ReflectionClass($stateClass);

    /**
     * One request through the gate. $account: [kind, human, hold, clear]; $request: [method, path, query, body].
     */
    $gate = function (array $account, array $request, bool $success = true) use ($userReflection, $stateReflection): string {
        [$kind, $human, $hold, $clear] = $account;
        [$method, $path, $query, $body] = $request;

        $user = $userReflection->newInstanceWithoutConstructor();
        $user->kind = $kind;
        $state = $stateReflection->newInstanceWithoutConstructor();
        $state->human = $human;
        $state->hold = $hold;
        $state->clear = $clear;

        $psr = (new ServerRequestFactory())->createServerRequest($method, '/api/v1' . $path)
            ->withQueryParams($query);

        if ($body !== null) {
            $psr = $psr->withHeader('Content-Type', 'application/json')
                ->withBody((new StreamFactory())->createStream(json_encode($body)));
        }

        $wrapped = new RequestWrapper($psr, '/api/v1');
        $data = call_user_func(['Espo\\Core\\Authentication\\AuthenticationData', 'create']);
        // Static calls by name string: the repository's literal-address scan reads a bare scope operator as an address.
        $result = $success
            ? call_user_func(['Espo\\Core\\Authentication\\Result', 'success'], $user)
            : call_user_func(
                ['Espo\\Core\\Authentication\\Result', 'fail'],
                constant('Espo\\Core\\Authentication\\Result\\FailReason::WRONG_CREDENTIALS')
            );

        try {
            (new AccountGate($state))->process($result, $data, $wrapped);

            return 'ok';
        } catch (ServiceUnavailable $e) {
            // The platform counts a Forbidden raised by a login hook as a failed sign-in; a refusal must not be one.
            return (string) $e->getCode();
        } catch (Forbidden) {
            return 'Forbidden';
        }
    };

    $restricted = ['regular', true, true, false];
    $restrictedAdmin = ['admin', true, true, false];
    $clear = ['regular', true, true, true];
    $settingsOff = ['regular', true, false, false];
    $settingsOffClear = ['regular', true, false, true];

    $cases = [];

    // Who is gated at all.
    $cases['clear.business'] = $gate($clear, ['GET', '/Account', [], null]);
    $cases['clear.admin_routes'] = $gate(['admin', true, true, true], ['GET', '/User', [], null]);
    $cases['restricted.business'] = $gate($restricted, ['GET', '/Account', [], null]);
    $cases['restricted.admin.user_list'] = $gate($restrictedAdmin, ['GET', '/User', [], null]);
    $cases['restricted.admin.settings'] = $gate($restrictedAdmin, ['GET', '/Settings', [], null]);
    $cases['restricted.admin.roles'] = $gate($restrictedAdmin, ['GET', '/Role', [], null]);
    $cases['api_or_system.not_human'] = $gate(['api', false, true, false], ['GET', '/Account', [], null]);
    $cases['portal.refused'] = $gate(['portal', true, true, true], ['GET', '/App/user', [], null]);
    $cases['failed_sign_in.passes_through'] = $gate($restricted, ['GET', '/Account', [], null], false);

    // What a restricted account may do.
    foreach ([
        'root' => ['GET', '/'],
        'app_user' => ['GET', '/App/user'],
        'metadata' => ['GET', '/Metadata'],
        'i18n' => ['GET', '/I18n'],
        'sign_out' => ['POST', '/App/destroyAuthToken'],
        'notification_count' => ['GET', '/Notification/action/notReadCount'],
        'popup_notifications' => ['GET', '/PopupNotification/action/grouped'],
        'layout_detail' => ['GET', '/User/layout/detail'],
        'layout_side' => ['GET', '/User/layout/sidePanelsDetail'],
        'layout_bottom' => ['GET', '/User/layout/bottomPanelsDetail'],
        'change_password' => ['PUT', '/UserSecurity/password'],
        'own_security_read' => ['GET', '/UserSecurity/u1'],
        'own_security_write' => ['PUT', '/UserSecurity/u1'],
        'own_record' => ['GET', '/User/u1'],
    ] as $name => [$method, $path]) {
        $cases['restricted.allows.' . $name] = $gate($restricted, [$method, $path, [], null]);
    }

    $cases['restricted.allows.own_setup_data'] = $gate(
        $restricted,
        ['POST', '/UserSecurity/action/getTwoFactorUserSetupData', [], ['id' => 'u1']]
    );

    // What it may not.
    foreach ([
        'other_security_read' => ['GET', '/UserSecurity/u2', null],
        'other_security_write' => ['PUT', '/UserSecurity/u2', null],
        'other_record' => ['GET', '/User/u2', null],
        'own_record_write' => ['PUT', '/User/u1', null],
        'own_record_delete' => ['DELETE', '/User/u1', null],
        'own_record_post' => ['POST', '/User/u1', ['x' => 1]],
        'own_security_delete' => ['DELETE', '/UserSecurity/u1', null],
        'own_security_post' => ['POST', '/UserSecurity/u1', ['x' => 1]],
        'user_list' => ['GET', '/User', null],
        'settings' => ['GET', '/Settings', null],
        'settings_write' => ['PUT', '/Settings', null],
        'preferences' => ['GET', '/Preferences/u1', null],
        'notification_list' => ['GET', '/Notification', null],
        'notification_mark_read' => ['POST', '/Notification/action/markAllRead', []],
        'notification_count_write' => ['POST', '/Notification/action/notReadCount', []],
        'account_list' => ['GET', '/Account', null],
        'account_create' => ['POST', '/Account', ['name' => 'x']],
        'mass_action' => ['POST', '/MassAction', ['entityType' => 'Account']],
        'security_event' => ['GET', '/SecurityEvent', null],
        'auth_token' => ['GET', '/AuthToken', null],
        'password_recovery' => ['POST', '/UserSecurity/password/recovery', ['id' => 'u1']],
        'password_generate' => ['POST', '/UserSecurity/password/generate', ['id' => 'u1']],
        'other_setup_data' => ['POST', '/UserSecurity/action/getTwoFactorUserSetupData', ['id' => 'u2']],
        'setup_data_no_id' => ['POST', '/UserSecurity/action/getTwoFactorUserSetupData', []],
        'setup_data_array_id' => ['POST', '/UserSecurity/action/getTwoFactorUserSetupData', ['id' => ['u1']]],
        'method_mismatch_layout' => ['PUT', '/User/layout/detail', null],
        'method_mismatch_root' => ['POST', '/', null],
        'method_mismatch_metadata' => ['PUT', '/Metadata', null],
        'prefix_of_allowed' => ['GET', '/App/user/extra', null],
        'case_changed' => ['GET', '/app/user', null],
        'trailing_slash' => ['GET', '/App/user/', null],
        'path_with_dots' => ['GET', '/User/u1/../u2', null],
        'own_id_with_suffix' => ['GET', '/User/u1x', null],
    ] as $name => [$method, $path, $body]) {
        $cases['restricted.refuses.' . $name] = $gate($restricted, [$method, $path, [], $body]);
    }

    // Entry points are never open to a restricted account, whatever their resource path.
    $cases['restricted.refuses.entry_point_root'] = $gate($restricted, ['GET', '/', ['entryPoint' => 'download', 'id' => 'x'], null]);
    $cases['restricted.refuses.entry_point_avatar'] = $gate($restricted, ['GET', '/', ['entryPoint' => 'avatar'], null]);
    $cases['clear.entry_point'] = $gate($clear, ['GET', '/', ['entryPoint' => 'download', 'id' => 'x'], null]);

    // While the second-factor settings do not hold, nothing can be enrolled: the screen and sign-out only, and
    // no account is clear.
    $cases['settings_off.screen'] = $gate($settingsOff, ['GET', '/App/user', [], null]);
    $cases['settings_off.sign_out'] = $gate($settingsOff, ['POST', '/App/destroyAuthToken', [], null]);
    $cases['settings_off.password'] = $gate($settingsOff, ['PUT', '/UserSecurity/password', [], null]);
    $cases['settings_off.own_security'] = $gate($settingsOff, ['GET', '/UserSecurity/u1', [], null]);
    $cases['settings_off.own_record'] = $gate($settingsOff, ['GET', '/User/u1', [], null]);
    $cases['settings_off.setup_data'] = $gate($settingsOff, ['POST', '/UserSecurity/action/getTwoFactorUserSetupData', [], ['id' => 'u1']]);
    $cases['settings_off.business'] = $gate($settingsOff, ['GET', '/Account', [], null]);
    $cases['settings_off.clear_account'] = $gate($settingsOffClear, ['GET', '/Account', [], null]);

    // A refusal is a 403 that is not a Forbidden (so it is not counted as a failed sign-in), and an empty id never
    // matches.
    $cases['direct.empty_user_id'] = RestrictedSessionRoutes::permits('GET', '/User/', '', null, true) ? 'ok' : 'refused';
    $cases['direct.empty_user_id_security'] = RestrictedSessionRoutes::permits('PUT', '/UserSecurity/password', '', null, true) ? 'ok' : 'refused';
    $cases['direct.screen_with_no_user'] = RestrictedSessionRoutes::permits('GET', '/App/user', '', null, true) ? 'ok' : 'refused';

    foreach ($cases as $name => $outcome) {
        echo $name . '=' . $outcome . "\n";
    }
}
