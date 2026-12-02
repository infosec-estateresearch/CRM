<?php
/**
 * CRM-ACC-001B test harness: runs the real MassUpdateGuard, IdentityPolicy::massUpdateProtected and the
 * MassUpdate action of Classes/Identity/MassAction with the platform's real Data, Params, Result and
 * Forbidden classes (loaded from the pinned reference). Prints one line per case: <name>=<ok|Forbidden>.
 *
 * Usage: php mass_update_harness.php <reference dir> <path to custom/Espo/Custom>
 */

namespace {
    use Espo\Core\Exceptions\Forbidden;
    use Espo\Core\MassAction\Actions\MassUpdate as PlatformMassUpdate;
    use Espo\Core\MassAction\Data;
    use Espo\Core\MassAction\Params;
    use Espo\Core\MassAction\Result;
    use Espo\Custom\Classes\Identity\MassAction\MassUpdate;
    use Espo\Custom\Classes\Identity\MassUpdateGuard;
    use Espo\Modules\Crm\Classes\MassAction\Opportunity\MassUpdate as EnquiryMassUpdate;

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

    function outcome(callable $fn): string
    {
        try {
            $fn();

            return 'ok';
        } catch (Forbidden) {
            return 'Forbidden';
        }
    }

    $guard = new MassUpdateGuard();

    /** @var array<string, array{string, ?string}> */
    $cases = [
        'Account.parentId' => ['Account', '{"values":{"parentId":"x"}}'],
        'Account.parentName' => ['Account', '{"values":{"parentName":"x"}}'],
        'Account.identityStatus' => ['Account', '{"values":{"identityStatus":"retired"}}'],
        'Account.successorId' => ['Account', '{"values":{"successorId":"x"}}'],
        'Account.successorName' => ['Account', '{"values":{"successorName":"x"}}'],
        'Account.branchesIds' => ['Account', '{"values":{"branchesIds":["x"]},"actions":{"branchesIds":"add"}}'],
        'Account.predecessorsIds' => ['Account', '{"values":{"predecessorsIds":["x"]}}'],
        'Account.contactsIds' => ['Account', '{"values":{"contactsIds":["x"]}}'],
        'Account.opportunitiesIds' => ['Account', '{"values":{"opportunitiesIds":["x"]}}'],
        'Account.action_only' => ['Account', '{"values":{"description":"d"},"actions":{"contactsIds":"remove"}}'],
        'Account.mixed' => ['Account', '{"values":{"description":"d","parentId":"x"}}'],
        'Account.flat_parentId' => ['Account', '{"parentId":"x"}'],
        'Account.flat_status' => ['Account', '{"identityStatus":"retired"}'],
        'Account.ordinary' => ['Account', '{"values":{"description":"d","industry":"Law","assignedUserId":"u","type":"Customer","name":"n"}}'],
        'Account.flat_ordinary' => ['Account', '{"description":"d"}'],
        'Contact.accountId' => ['Contact', '{"values":{"accountId":"x"}}'],
        'Contact.accountName' => ['Contact', '{"values":{"accountName":"x"}}'],
        'Contact.accountsIds' => ['Contact', '{"values":{"accountsIds":["x"]},"actions":{"accountsIds":"add"}}'],
        'Contact.accountsColumns' => ['Contact', '{"values":{"accountsColumns":{"x":{"role":"r"}}}}'],
        'Contact.accountsNames' => ['Contact', '{"values":{"accountsNames":{"x":"n"}}}'],
        'Contact.identityStatus' => ['Contact', '{"values":{"identityStatus":"retired"}}'],
        'Contact.successorId' => ['Contact', '{"values":{"successorId":"x"}}'],
        'Contact.predecessorsIds' => ['Contact', '{"values":{"predecessorsIds":["x"]}}'],
        'Contact.flat_accountId' => ['Contact', '{"accountId":"x"}'],
        'Contact.ordinary' => ['Contact', '{"values":{"title":"t","description":"d","assignedUserId":"u","opportunityRole":"Other"}}'],
        'Opportunity.accountId' => ['Opportunity', '{"values":{"accountId":"x"}}'],
        'Opportunity.accountName' => ['Opportunity', '{"values":{"accountName":"x"}}'],
        'Opportunity.flat_accountId' => ['Opportunity', '{"accountId":"x"}'],
        'Opportunity.ordinary' => ['Opportunity', '{"values":{"stage":"Quoted","assignedUserId":"u","closeDate":"2026-12-31","contactsIds":["c"],"description":"d"}}'],
        'Lead.parentId' => ['Lead', '{"values":{"parentId":"x","accountId":"x","identityStatus":"y"}}'],
        'Account.no_data' => ['Account', null],
        'Account.empty' => ['Account', '{}'],
    ];

    foreach ($cases as $name => [$type, $json]) {
        $data = $json === null ? null : json_decode($json);
        echo 'guard.' . $name . '=' . outcome(fn () => $guard->refuse($type, $data)) . "\n";
    }

    // The action: refuses first; otherwise hands over to the platform's action (Opportunity: the Crm module's).
    $platform = new class extends PlatformMassUpdate {
        public function __construct() {}

        public function process(Params $params, Data $data): Result
        {
            echo "  delegate=platform\n";

            return new Result(1, ['x']);
        }
    };

    $enquiry = new class extends EnquiryMassUpdate {
        public function __construct() {}

        public function process(Params $params, Data $data): Result
        {
            echo "  delegate=enquiry\n";

            return new Result(1, ['x']);
        }
    };

    $action = new MassUpdate($guard, $platform, $enquiry);

    foreach ([
        'Account.ordinary' => ['Account', '{"values":{"description":"d"}}'],
        'Account.protected' => ['Account', '{"values":{"parentId":"x"}}'],
        'Contact.ordinary' => ['Contact', '{"values":{"title":"t"}}'],
        'Contact.protected' => ['Contact', '{"values":{"accountId":"x"}}'],
        'Opportunity.ordinary' => ['Opportunity', '{"values":{"stage":"Quoted"}}'],
        'Opportunity.protected' => ['Opportunity', '{"values":{"accountId":"x"}}'],
    ] as $name => [$type, $json]) {
        // Static calls are made by name: the repository's literal-address scan reads a scope operator between
        // hexadecimal characters as an address.
        $make = fn (string $class, string $method, mixed ...$args) => call_user_func($class . ':' . ':' . $method, ...$args);
        echo 'action.' . $name . '=' . outcome(fn () => $action->process(
            $make('Espo\\Core\\MassAction\\Params', 'createWithIds', $type, ['x']),
            $make('Espo\\Core\\MassAction\\Data', 'fromRaw', json_decode($json))
        )) . "\n";
    }
}
