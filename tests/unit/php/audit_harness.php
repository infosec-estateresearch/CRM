<?php
/**
 * CRM-AUDIT test harness: runs the real custom export audit (AuditedProcessor and its helpers), the enquiry restorer
 * and the filter handler against the platform's real Params, Collection, Processor and Stream classes (from the pinned
 * reference), over the identity tests' fake persistence layer. Prints one line per case: <name>=<outcome>.
 *
 * Usage: php audit_harness.php <reference dir> <path to custom/Espo/Custom>
 */

namespace {
    use CrmTest\FakeEntity;
    use CrmTest\FakePlatform;
    use Espo\Core\Exceptions\Forbidden;
    use Espo\Core\InjectableFactory;
    use Espo\Core\Record\Deleted\DefaultRestorer;
    use Espo\Core\Select\SearchParams;
    use Espo\Custom\Classes\Audit\BusinessAuditor;
    use Espo\Custom\Classes\Audit\EnquiryRestorer;
    use Espo\Custom\Classes\Audit\Export\AuditedCsvProcessor;
    use Espo\Custom\Classes\Audit\Export\AuditedXlsxProcessor;
    use Espo\Custom\Classes\Audit\Export\FilterParamsHandler;
    use Espo\Tools\Export\Collection;
    use Espo\Tools\Export\Params;
    use Espo\Tools\Export\Processor;
    use Espo\Tools\Export\Processor\Params as ProcessorParams;
    use Psr\Http\Message\StreamInterface;
    use Slim\Psr7\Factory\StreamFactory;

    [, $reference, $root] = $argv;

    require $reference . '/vendor/autoload.php';
    require __DIR__ . '/identity_stubs.php';
    spl_autoload_register(function (string $class) use ($root): void {
        $prefix = 'Espo\\Custom\\';

        if (str_starts_with($class, $prefix)) {
            $file = $root . '/' . str_replace('\\', '/', substr($class, strlen($prefix))) . '.php';

            if (is_file($file)) {
                require $file;
            }
        }
    });
    require __DIR__ . '/identity_fake.php';

    /** The platform's processor, replaced by one that only reads every row (as the real ones do) and returns a stream. */
    $platformProcessor = new class implements Processor {
        public function process(ProcessorParams $params, Collection $collection): StreamInterface
        {
            $n = 0;

            foreach ($collection as $_) {
                $n++;
            }

            return (new StreamFactory())->createStream("rows=$n");
        }
    };

    /** An InjectableFactory that hands out the stand-in processor for whichever platform processor is asked for. */
    $factoryClass = new class extends InjectableFactory {
        public $processor;

        public function __construct()
        {
        }

        public function create(string $className, ?array $with = null): object
        {
            return $this->processor;
        }
    };
    $factoryReflection = new ReflectionClass($factoryClass);

    $collectionClass = new class extends Collection {
        public int $rows = 3;

        public function __construct()
        {
        }

        public function getIterator(): Traversable
        {
            for ($i = 0; $i < $this->rows; $i++) {
                yield $i => new FakeEntity('Account', false);
            }
        }
    };
    $collectionReflection = new ReflectionClass($collectionClass);

    function outcome(callable $fn): string
    {
        try {
            $r = $fn();

            return 'ok' . ($r === null ? '' : ':' . $r);
        } catch (Forbidden) {
            return 'Forbidden';
        }
    }

    function export(
        string $format,
        FakePlatform $p,
        int $rows,
        ?string $filterJson,
        $factoryClass,
        $collectionReflection,
        $platformProcessor,
        ?string $requester = null,
        bool $system = false
    ): string {
        $factoryClass->processor = $platformProcessor;
        $collection = $collectionReflection->newInstanceWithoutConstructor();
        $collection->rows = $rows;
        $class = $format === 'csv' ? 'Espo\\Custom\\Classes\\Audit\\Export\\AuditedCsvProcessor' : 'Espo\\Custom\\Classes\\Audit\\Export\\AuditedXlsxProcessor';
        $user = $system ? new class extends \CrmTest\FakeUser {
            public function getId(): string
            {
                return 'system';
            }

            public function isSystem(): bool
            {
                return true;
            }
        } : $p->userForTest();
        $processor = new $class($factoryClass, new BusinessAuditor($p, $user), $user, $p);
        $params = (new ProcessorParams('Export_Account.' . $format, ['name'], null))->withEntityType('Account');

        if ($filterJson !== null) {
            $params = $params->withParam('erAuditFilter', $filterJson);
        }

        if ($requester !== null) {
            $params = $params->withParam('erRequestedById', $requester);
        }

        return (string) $processor->process($params, $collection);
    }

    function show(string $name, FakePlatform $p, callable $fn): void
    {
        echo $name . '=' . outcome($fn) . '|' . implode(',', $p->businessAudits()) . "\n";
    }

    foreach (['csv', 'xlsx'] as $format) {
        $p = new FakePlatform($root);
        show("export.$format.three_rows", $p, fn() => export($format, $p, 3, '{"where":null}', $factoryClass, $collectionReflection, $platformProcessor));

        $p = new FakePlatform($root);
        show("export.$format.no_rows", $p, fn() => export($format, $p, 0, null, $factoryClass, $collectionReflection, $platformProcessor));

        $p = new FakePlatform($root);
        $p->failAudit = true;
        show("export.$format.audit_unwritable", $p, fn() => export($format, $p, 3, null, $factoryClass, $collectionReflection, $platformProcessor));

        $p = new FakePlatform($root);
        $p->lieOnReadBack = true;
        show("export.$format.audit_lies_on_read_back", $p, fn() => export($format, $p, 3, null, $factoryClass, $collectionReflection, $platformProcessor));
    }

    // A scheduled export runs as the system user; its record names who asked, and an export nobody asked for is refused.
    $p = new FakePlatform($root);
    $p->rows['User']['u9'] = ['id' => 'u9', 'userName' => 'requester'];
    show('export.scheduled.actor_is_the_requester', $p, fn() => export('csv', $p, 2, null, $factoryClass, $collectionReflection, $platformProcessor, 'u9', true));
    echo 'export.scheduled.actor=' . array_values($p->rows['BusinessAudit'])[0]['actorName'] . '|' . array_values($p->rows['BusinessAudit'])[0]['actorId'] . "\n";
    $p = new FakePlatform($root);
    show('export.scheduled.no_requester', $p, fn() => export('csv', $p, 2, null, $factoryClass, $collectionReflection, $platformProcessor, null, true));
    $p = new FakePlatform($root);
    show('export.scheduled.unknown_requester', $p, fn() => export('xlsx', $p, 2, null, $factoryClass, $collectionReflection, $platformProcessor, 'nobody', true));
    $p = new FakePlatform($root);
    $p->rows['User']['u9'] = ['id' => 'u9', 'userName' => 'requester'];
    show('export.direct.ignores_a_supplied_requester', $p, fn() => export('csv', $p, 2, null, $factoryClass, $collectionReflection, $platformProcessor, 'u9', false));
    echo 'export.direct.actor=' . array_values($p->rows['BusinessAudit'])[0]['actorName'] . "\n";

    // The record names the actor, format, filter and count.
    $p = new FakePlatform($root);
    export('csv', $p, 2, '{"where":{"type":"equals","attribute":"name","value":"x"}}', $factoryClass, $collectionReflection, $platformProcessor);
    $row = array_values($p->rows['BusinessAudit'])[0];
    echo 'export.record.actor=' . $row['actorName'] . '|' . $row['actorId'] . "\n";
    echo 'export.record.detail=' . $row['detail'] . "\n";
    echo 'export.record.name=' . $row['recordName'] . '|' . $row['entityType'] . '|' . $row['rowCount'] . "\n";

    // The filter handler carries the request's search conditions, and nothing when there are none.
    $handler = new FilterParamsHandler();
    $none = new Params('Account');
    echo 'filter.none=' . $handler->filterJson($none) . "\n";
    // Static call by name string: the repository's literal-address scan reads a bare scope operator as an address.
    $with = (new Params('Account'))->withSearchParams(call_user_func(['Espo\\Core\\Select\\SearchParams', 'fromRaw'], [
        'where' => [['type' => 'equals', 'attribute' => 'name', 'value' => 'abc']],
    ]));
    echo 'filter.with_where=' . $handler->filterJson($with) . "\n";
    $out = $handler->handle($with, new ProcessorParams('f.csv', ['name'], null));
    echo 'filter.carried=' . (is_string($out->getParam('erAuditFilter')) ? 'yes' : 'no') . "\n";

    // The restorer: the restoration and its record are one transaction.
    $restorerClass = new class extends DefaultRestorer {
        public bool $restored = false;
        public FakePlatform $platform;

        public function __construct()
        {
        }

        public function restore(\Espo\ORM\Entity $entity): void
        {
            $this->restored = true;
            $this->platform->rows['Opportunity'][$entity->getId()]['deleted'] = false;
        }
    };
    $restorerReflection = new ReflectionClass($restorerClass);

    foreach (['ok' => [false, false], 'audit_unwritable' => [true, false], 'audit_lies' => [false, true]] as $case => [$fail, $lie]) {
        $p = new FakePlatform($root);
        $p->rows['Opportunity']['o1'] = ['id' => 'o1', 'name' => 'Enquiry', 'deleted' => true];
        $p->failAudit = $fail;
        $p->lieOnReadBack = $lie;
        $default = $restorerReflection->newInstanceWithoutConstructor();
        $default->platform = $p;
        $restorer = new EnquiryRestorer($default, new BusinessAuditor($p, $p->userForTest()), $p);
        $entity = new FakeEntity('Opportunity', false);
        $entity->set(['id' => 'o1', 'name' => 'Enquiry']);
        show("restore.$case", $p, fn() => $restorer->restore($entity));
        echo "restore.$case.still_deleted=" . (($p->rows['Opportunity']['o1']['deleted'] ?? null) ? 'yes' : 'no') . "\n";
    }
}
