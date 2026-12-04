<?php

namespace Espo\Custom\Classes\ConsoleCommands;

use Espo\Core\Console\Command;
use Espo\Core\Console\Command\Params;
use Espo\Core\Console\IO;
use Espo\Core\ORM\EntityManager;
use Espo\Custom\Classes\Identity\IdentityPolicy;

/**
 * CRM-IDINT-002: a read-only report of identity anomalies that already exist. It repairs nothing and writes nothing.
 *
 *     php command.php identity-anomalies [--ids]
 *
 * It counts, and with --ids lists the record identifiers of (identifiers only, no names or other content):
 *   selfParent       a firm that is its own head office
 *   parentLoop       a firm whose head-office chain loops (including a loop it only leads into)
 *   inactiveLink     a contact linked to a retired or superseded firm (a link or a primary firm): history, not a fault by
 *                    itself, reported so that it can be resolved on purpose
 * Run it inside the application container; the exit status is always 0 unless the command cannot read the data.
 */
class IdentityAnomalies implements Command
{
    public function __construct(private EntityManager $entityManager) {}

    public function run(Params $params, IO $io): void
    {
        $withIds = $params->hasFlag('ids');
        $parents = [];
        $inactive = [];

        foreach ($this->entityManager->getRDBRepository('Account')->select(['id', 'parentId', 'identityStatus'])
            ->where(['deleted' => false])->sth()->find() as $firm) {
            $id = (string) $firm->get('id');
            $parents[$id] = IdentityPolicy::isEmpty($firm->get('parentId')) ? null : (string) $firm->get('parentId');

            if (IdentityPolicy::isInactiveStatus($firm->get('identityStatus'))) {
                $inactive[$id] = true;
            }
        }

        $self = [];
        $loops = [];

        foreach ($parents as $id => $parent) {
            if ($parent === $id) {
                $self[] = $id;

                continue;
            }

            if ($parent !== null && IdentityPolicy::parentLoop($id, $parent, fn(string $x): ?string => $parents[$x] ?? null)) {
                // A firm that only leads into a loop is reported too: the walk from it never ends.
                $loops[] = $id;
            }
        }

        $contacts = [];

        foreach ($this->entityManager->getRDBRepository(IdentityPolicy::JUNCTION)->select(['accountId', 'contactId'])
            ->where(['deleted' => false])->sth()->find() as $row) {
            if (isset($inactive[(string) $row->get('accountId')])) {
                $contacts[(string) $row->get('contactId')] = true;
            }
        }

        foreach ($this->entityManager->getRDBRepository('Contact')->select(['id', 'accountId'])
            ->where(['deleted' => false, 'accountId!=' => null])->sth()->find() as $contact) {
            if (isset($inactive[(string) $contact->get('accountId')])) {
                $contacts[(string) $contact->get('id')] = true;
            }
        }

        $this->line($io, 'selfParent', $self, $withIds);
        $this->line($io, 'parentLoop', $loops, $withIds);
        $this->line($io, 'inactiveLink', array_keys($contacts), $withIds);
        $io->writeLine('Nothing was changed.');
    }

    /** @param list<string> $ids */
    private function line(IO $io, string $name, array $ids, bool $withIds): void
    {
        $io->writeLine($name . ' ' . count($ids) . ($withIds && $ids ? ' ' . implode(',', $ids) : ''));
    }
}
