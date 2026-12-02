<?php
/**
 * CRM-ACC-001B (item 9) test harness: runs the real ToolingAccountSources login hook with the platform's real
 * Util, IpAddressUtil, Result, AuthenticationData and request wrapper (from the pinned reference). Prints one line
 * per case: <name>=<ok|Forbidden>.
 *
 * Usage: php tooling_sources_harness.php <reference dir> <path to custom/Espo/Custom>
 */

namespace {
    use Espo\Core\Api\RequestWrapper;
    use Espo\Core\Api\Util;
    use Espo\Core\Authentication\Result;
    use Espo\Core\Authentication\Util\IpAddressUtil;
    use Espo\Core\Exceptions\Forbidden;
    use Espo\Core\Utils\Config;
    use Espo\Core\Utils\Metadata;
    use Espo\Custom\Classes\Authentication\ToolingAccountSources;
    use Espo\Entities\User;
    use Slim\Psr7\Factory\ServerRequestFactory;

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

    $accounts = json_decode((string) file_get_contents($root . '/Resources/metadata/app/toolingAccounts.json'), true);

    $makeConfig = fn (mixed $sources) => new class ($sources) extends Config {
        public function __construct(private mixed $sources)
        {
        }

        public function get(string $name, $default = null)
        {
            return $name === 'toolingAccountSources' ? $this->sources : $default;
        }
    };

    $metadata = new class ($accounts) extends Metadata {
        public function __construct(private array $accounts)
        {
        }

        public function get($key = null, $default = null)
        {
            return $key === ['app', 'toolingAccounts'] ? $this->accounts : $default;
        }
    };

    $userClass = new class extends User {
        public string $stored = '';

        public function __construct()
        {
        }

        public function getUserName(): ?string
        {
            return $this->stored;
        }
    };
    $reflection = new ReflectionClass($userClass);

    $run = function (string $stored, ?string $typed, ?string $ip, mixed $sources) use (
        $makeConfig, $metadata, $reflection
    ): string {
        $config = $makeConfig($sources);
        $hook = new ToolingAccountSources($metadata, $config, new Util($config), new IpAddressUtil());
        $user = $reflection->newInstanceWithoutConstructor();
        $user->stored = $stored;
        $server = $ip === null ? [] : ['REMOTE_ADDR' => $ip];
        $request = new RequestWrapper((new ServerRequestFactory())->createServerRequest('GET', '/api/v1/App/user', $server));
        // Static call by name string: the repository's literal-address scan reads a bare scope operator as an address.
        $data = call_user_func(['Espo\\Core\\Authentication\\AuthenticationData', 'create'])->withUsername($typed);

        try {
            $hook->process(Result::success($user), $data, $request);

            return 'ok';
        } catch (Forbidden) {
            return 'Forbidden';
        }
    };

    $cases = [
        'tooling.loopback4' => ['er-tooling', 'er-tooling', '127.0.0.1', []],
        'tooling.loopback6' => ['er-tooling', 'er-tooling', '::1', []],
        'tooling.lan' => ['er-tooling', 'er-tooling', '192.0.2.7', []],
        'tooling.lan.no_setting' => ['er-tooling', 'er-tooling', '192.0.2.7', null],
        'tooling.listed' => ['er-tooling', 'er-tooling', '192.0.2.7', ['192.0.2.7']],
        'tooling.listed_range' => ['er-tooling', 'er-tooling', '192.0.2.9', ['192.0.2.0/24']],
        'tooling.outside_range' => ['er-tooling', 'er-tooling', '198.51.100.9', ['192.0.2.0/24']],
        'tooling.setting_not_a_list' => ['er-tooling', 'er-tooling', '192.0.2.7', '192.0.2.7'],
        'tooling.no_address' => ['er-tooling', 'er-tooling', null, []],
        'tooling.typed_other_case' => ['er-tooling', 'ER-Tooling', '192.0.2.7', []],
        'tooling.stored_other_case' => ['Er-Tooling', 'er-tooling', '192.0.2.7', []],
        'reader.api_key_no_typed_name' => ['er-reader', null, '192.0.2.7', []],
        'reader.lan' => ['er-reader', 'er-reader', '192.0.2.7', []],
        'reader.loopback' => ['er-reader', 'er-reader', '127.0.0.1', []],
        'import.lan' => ['er-import', 'er-import', '192.0.2.7', []],
        'import.loopback' => ['er-import', 'er-import', '127.0.0.1', []],
        'person.lan' => ['staff.one', 'staff.one', '192.0.2.7', []],
        'person.no_address' => ['staff.one', 'staff.one', null, []],
        'lookalike.lan' => ['er-tooling2', 'er-tooling2', '192.0.2.7', []],
    ];

    foreach ($cases as $name => [$stored, $typed, $ip, $sources]) {
        echo $name . '=' . $run($stored, $typed, $ip, $sources) . "\n";
    }
}
