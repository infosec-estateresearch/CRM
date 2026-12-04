<?php
/**
 * CRM-SYNC-001: the sync service's view of the fake persistence layer (identity_fake.php).
 *
 * It adds only what the sync service asks of the ORM and the identity harness never did: ordered, limited and
 * operator-bearing selects (a status in a list, "field<" for before, "field!=" for not equal), soft-deleted rows read
 * through a Select with withDeleted, the signed-in administrator returned for a user id, and a field validator whose
 * answer the scenario controls. Rows, hooks, transactions (a rollback restores every row) and the audit store are
 * those of FakePlatform, so the real hooks, the real identity guard and the real business auditor run unchanged.
 */

namespace CrmTest {
    use Espo\ORM\Entity;
    use Espo\ORM\Query\Select;

    class SyncSelect extends \Espo\ORM\Repository\RDBSelectBuilder
    {
        private array $conditions = [];
        private array $order = [];
        private ?int $offset = null;
        private ?int $count = null;
        private bool $withDeleted = false;

        public function __construct(private SyncPlatform $platform, private string|Select $from)
        {
            if ($from instanceof Select) {
                $raw = $from->getRaw();
                $this->conditions = $raw['whereClause'] ?? [];
                $this->withDeleted = !empty($raw['withDeleted']);
            }
        }

        private function type(): string
        {
            return is_string($this->from) ? $this->from : $this->from->getFrom();
        }

        public function where($clause = [], $value = null): static
        {
            $this->conditions = array_merge($this->conditions, is_array($clause) ? $clause : [$clause => $value]);

            return $this;
        }

        public function forUpdate(): static
        {
            return $this;
        }

        public function sth(): static
        {
            return $this;
        }

        public function select($select = [], ?string $alias = null): static
        {
            return $this;
        }

        public function order($orderBy = null, $direction = null): static
        {
            $this->order[] = [(string) $orderBy, strtoupper((string) ($direction ?? 'ASC'))];

            return $this;
        }

        public function limit(?int $offset = null, ?int $limit = null): static
        {
            [$this->offset, $this->count] = [$offset, $limit];

            return $this;
        }

        public function find(): \Espo\ORM\EntityCollection|\Espo\ORM\SthCollection
        {
            $rows = $this->platform->selectOperators($this->type(), $this->conditions, $this->withDeleted);

            foreach (array_reverse($this->order) as [$field, $dir]) {
                usort($rows, fn($a, $b) => $dir === 'DESC' ? strcmp((string) $b->get($field), (string) $a->get($field))
                    : strcmp((string) $a->get($field), (string) $b->get($field)));
            }

            if ($this->count !== null) {
                $rows = array_slice($rows, (int) $this->offset, $this->count);
            }

            return new \Espo\ORM\EntityCollection($rows);
        }

        public function findOne(): ?Entity
        {
            foreach ($this->find() as $entity) {
                return $entity;
            }

            return null;
        }
    }

    class SyncRepository extends \Espo\ORM\Repository\RDBRepository
    {
        public function __construct(private SyncPlatform $platform, private string $type = '')
        {}

        public function clone(Select $query): \Espo\ORM\Repository\RDBSelectBuilder
        {
            return new SyncSelect($this->platform, $query);
        }

        public function where($clause = [], $value = null): \Espo\ORM\Repository\RDBSelectBuilder
        {
            return (new SyncSelect($this->platform, $this->type))->where($clause, $value);
        }

        public function forUpdate(): \Espo\ORM\Repository\RDBSelectBuilder
        {
            return new SyncSelect($this->platform, $this->type);
        }

        public function order($orderBy = null, $direction = null): SyncSelect
        {
            return (new SyncSelect($this->platform, $this->type))->order($orderBy, $direction);
        }

        public function find(): \Espo\ORM\EntityCollection|\Espo\ORM\SthCollection
        {
            return (new SyncSelect($this->platform, $this->type))->find();
        }
    }

    /** The platform's field validation, with the answers a scenario needs: a name over 249 characters, a contact with no last name. */
    class FakeValidation extends \Espo\Core\FieldValidation\FieldValidationManager
    {
        public bool $refuseAll = false;

        public static function make(): self
        {
            return (new \ReflectionClass(get_called_class()))->newInstanceWithoutConstructor();
        }

        public function process(Entity $entity, ?\stdClass $data = null, ?\Espo\Core\FieldValidation\FieldValidationParams $params = null): void
        {
            $name = $data->name ?? null;

            if ($this->refuseAll || (is_string($name) && strlen($name) > 249) || ($entity->getEntityType() === 'Contact' && $entity->isNew() && empty($data->lastName))) {
                throw new \Espo\Core\Exceptions\BadRequest('validation');
            }
        }
    }

    class SyncMetadata extends \Espo\Core\Utils\Metadata
    {
        public function __construct(private string $customDir)
        {}

        public function get($key = null, $default = null)
        {
            if (is_array($key) && array_slice($key, 0, 3) === ['app', 'syncOwnership', 'entities']) {
                $doc = json_decode((string) file_get_contents($this->customDir . '/Resources/metadata/app/syncOwnership.json'), true);

                return $doc['entities'][$key[3]] ?? $default;
            }

            return $default;
        }
    }

    /** The service under test, with the signed-in administrator standing for a user id. */
    class SyncUnderTest extends \Espo\Custom\Classes\Sync\SyncService
    {
        public ?\Espo\Entities\User $admin = null;

        protected function loadUser(string $id): ?\Espo\Entities\User
        {
            return $this->admin !== null && $this->admin->getId() === $id ? $this->admin : null;
        }
    }

    class SyncPlatform extends FakePlatform
    {
        public function getRDBRepository(string $entityType): \Espo\ORM\Repository\RDBRepository
        {
            return new SyncRepository($this, $entityType);
        }

        /** @return list<FakeEntity> */
        public function selectOperators(string $type, array $where, bool $withDeleted): array
        {
            $out = [];

            foreach (array_keys($this->rows[$type] ?? []) as $id) {
                $row = $this->rows[$type][$id];

                if (!$withDeleted && ($row['deleted'] ?? false)) {
                    continue;
                }

                foreach ($where as $key => $want) {
                    $op = preg_match('/^(\w+)(<|!=)$/', $key, $m) ? $m[2] : '=';
                    $field = $m[1] ?? $key;
                    $have = $row[$field] ?? null;
                    $ok = match ($op) {
                        '<' => $have !== null && (string) $have < (string) $want,
                        '!=' => $want === null ? $have !== null : (string) $have !== (string) $want,
                        default => is_array($want) ? in_array($have, $want, true) : ($want === null ? $have === null : (string) ($have ?? '') === (string) $want),
                    };

                    if (!$ok) {
                        continue 2;
                    }
                }

                $out[] = $this->load($type, (string) $id);
            }

            return $out;
        }
    }
}
