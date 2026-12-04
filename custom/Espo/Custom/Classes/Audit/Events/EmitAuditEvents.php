<?php

namespace Espo\Custom\Classes\Audit\Events;

use Espo\Core\Job\JobDataLess;
use Espo\Core\Utils\Log;
use Espo\ORM\EntityManager;
use Throwable;

/**
 * CRM-AUDIT (structured event files): a system scheduled job, every minute. It reads the audit rows that are stored
 * (business audit, identity audit, security events, sign-in log) and appends one JSON line for each to the day's event
 * file. Reading what is stored, after it is stored, means a file can never describe an action that was rolled back,
 * and writing it cannot make an audited action fail: the database records stay the single source of truth and are
 * written (and refused) exactly as before.
 *
 * Delivery is at least once. A row is selected from the cursor's time minus OVERLAP_SECONDS (a row committed a moment
 * after a later one is still met) and skipped when its id is already in the cursor. A run reads in pages of BATCH rows
 * by (createdAt, id), saves the cursor after each page, and stops at TIME_BUDGET seconds, so a burst (a bulk load)
 * is caught up over a few runs and a run can never be long. If a run is cut off between a file write and the cursor
 * save, the next run writes that page again; the event's own `id` lets a reader drop the repeat. No history is
 * back-filled: the first run starts from now. A failure is logged (the class name only, never a message that could
 * carry a value) and leaves the cursor where it was, so the next minute retries.
 */
class EmitAuditEvents implements JobDataLess
{
    public const OVERLAP_SECONDS = 120;
    public const BATCH = 1000;
    public const TIME_BUDGET = 45;

    private ?EventFiles $files = null;

    public function __construct(private EntityManager $entityManager, private Log $log, private ?string $directory = null)
    {}

    private function files(): EventFiles
    {
        return $this->files ??= new EventFiles($this->directory ?? 'data/logs/events');
    }

    public function run(): void
    {
        $started = time();

        try {
            $files = $this->files();
            $cursor = $files->cursor();

            foreach (EventLine::SOURCES as $source) {
                $cursor[$source] = $this->emit($source, $cursor[$source] ?? null, $files, $cursor, $started);
            }

            $files->saveCursor($cursor);
            $files->prune();
        } catch (Throwable $e) {
            $this->log->error('Audit event files: a run failed (' . get_class($e) . '). It is retried next minute.');
        }
    }

    /**
     * @param ?array{at: string, ids: string[]} $state
     * @param array<string, mixed> $cursor
     * @return array{at: string, ids: string[]}
     */
    private function emit(string $source, ?array $state, EventFiles $files, array &$cursor, int $started): array
    {
        $state ??= ['at' => gmdate('Y-m-d H:i:s'), 'ids' => []];
        $latest = $state['at'];
        $seen = array_flip($state['ids']);
        $window = [];
        $after = null;   // [createdAt, id] of the last row of the previous page
        $from = gmdate('Y-m-d H:i:s', strtotime($state['at'] . ' UTC') - self::OVERLAP_SECONDS);

        do {
            $where = ['createdAt>=' => $from];

            if ($after) {
                $where = ['createdAt>=' => $from, 'OR' => [
                    ['createdAt>' => $after[0]],
                    ['AND' => [['createdAt' => $after[0]], ['id>' => $after[1]]]],
                ]];
            }

            $rows = $this->entityManager->getRDBRepository($source)
                ->select(EventLine::COLUMNS[$source])
                ->where($where)
                ->order('createdAt')->order('id')
                ->limit(0, self::BATCH)
                ->find();

            $lines = [];
            $count = 0;

            foreach ($rows as $row) {
                $count++;
                $id = (string) $row->getId();
                $created = (string) $row->get('createdAt');
                $after = [$created, $id];
                $latest = max($latest, $created);
                $window[$id] = $created;

                if (isset($seen[$id])) {
                    continue;
                }

                $values = [];

                foreach (EventLine::COLUMNS[$source] as $column) {
                    $values[$column] = $row->get($column);
                }

                $event = EventLine::build($source, $values);
                $name = EventLine::fileName($event);
                $lines[$name] = ($lines[$name] ?? '') . EventLine::encode($event);
                $seen[$id] = true;
            }

            if ($lines) {
                $files->append($lines);
            }

            // Progress is saved after each page: a long catch-up survives being cut off.
            $keep = gmdate('Y-m-d H:i:s', strtotime($latest . ' UTC') - self::OVERLAP_SECONDS * 2);
            $cursor[$source] = ['at' => $latest, 'ids' => array_keys(array_filter($window, fn ($c) => $c >= $keep))];
            $files->saveCursor($cursor);
        } while ($count === self::BATCH && time() - $started < self::TIME_BUDGET);

        return $cursor[$source];
    }
}
