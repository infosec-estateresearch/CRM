<?php
/**
 * Second-factor deferral harness (development only): runs the real AccountState decision and the real
 * AccountSetupRequired parameter with the platform's real Config and User classes (from the pinned reference).
 * The two database lookups are stand-ins whose answers each case sets; the configuration is read for real.
 * Prints one line per combination: <name>=<value>.
 *
 * Usage: php account_state_harness.php <reference dir> <path to custom/Espo/Custom>
 */

namespace {
    use Espo\Core\Utils\Config;
    use Espo\Custom\Classes\AppParams\AccountSetupRequired;
    use Espo\Custom\Classes\AppParams\PasswordChangeRequired;
    use Espo\Custom\Classes\Security\AccountState;
    use Espo\Entities\User;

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

    $configClass = new class extends Config {
        /** @var array<string, mixed> */
        public array $values = [];

        public function __construct()
        {
        }

        public function get(string $name, $default = null)
        {
            return $this->values[$name] ?? $default;
        }
    };

    $userClass = new class extends User {
        public function __construct()
        {
        }

        public function isAdmin(): bool
        {
            return false;
        }

        public function isRegular(): bool
        {
            return true;
        }

        public function isPortal(): bool
        {
            return false;
        }

        public function getId(): string
        {
            return 'u1';
        }
    };

    $stateClass = new class extends AccountState {
        public bool $enrolled = false;
        public bool $mustChange = true;

        public function __construct()
        {
        }

        public function isEnrolled(User $user): bool
        {
            return $this->enrolled;
        }

        public function mustChangePassword(User $user): bool
        {
            return $this->mustChange;
        }
    };

    $configProperty = new ReflectionProperty('Espo\\Custom\\Classes\\Security\\AccountState', 'config');
    $userReflection = new ReflectionClass($userClass);
    $stateReflection = new ReflectionClass($stateClass);
    $configReflection = new ReflectionClass($configClass);

    $out = [];

    foreach ([false, true] as $deferred) {
        foreach ([false, true] as $hold) {
            foreach ([false, true] as $enrolled) {
                foreach ([false, true] as $mustChange) {
                    $config = $configReflection->newInstanceWithoutConstructor();
                    $config->values = [
                        'auth2FA' => $hold,
                        'auth2FAMethodList' => ['Totp'],
                    ];

                    if ($deferred) {
                        $config->values['crmSecondFactorDeferred'] = true;
                    }

                    $state = $stateReflection->newInstanceWithoutConstructor();
                    $configProperty->setValue($state, $config);
                    $state->enrolled = $enrolled;
                    $state->mustChange = $mustChange;
                    $user = $userReflection->newInstanceWithoutConstructor();

                    $name = 'd' . (int) $deferred . 'h' . (int) $hold . 'e' . (int) $enrolled . 'm' . (int) $mustChange;
                    $out['clear.' . $name] = (int) $state->isClear($user);
                    $out['param.' . $name] = (int) (new AccountSetupRequired($user, $state))->get();
                    $out['routes.' . $name] = (int) $state->securityRoutesOpen();
                    $out['pwparam.' . $name] = (int) (new PasswordChangeRequired($user, $state))->get();
                }
            }
        }
    }

    // Anything but the boolean true leaves the deferral off: a string, a number, a list.
    foreach (['true' => 'true', 'one' => 1, 'yes' => 'yes', 'list' => [true]] as $label => $value) {
        $config = $configReflection->newInstanceWithoutConstructor();
        $config->values = ['auth2FA' => true, 'auth2FAMethodList' => ['Totp'], 'crmSecondFactorDeferred' => $value];
        $state = $stateReflection->newInstanceWithoutConstructor();
        $configProperty->setValue($state, $config);
        $state->enrolled = false;
        $state->mustChange = false;
        $out['strict.' . $label] = (int) $state->isClear($userReflection->newInstanceWithoutConstructor());
    }

    foreach ($out as $name => $value) {
        echo $name . '=' . $value . "\n";
    }
}
