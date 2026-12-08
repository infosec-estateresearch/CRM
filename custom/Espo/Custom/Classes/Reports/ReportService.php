<?php

namespace Espo\Custom\Classes\Reports;

use DateTimeImmutable;
use DateTimeZone;
use Espo\Core\Acl;
use Espo\Core\Utils\Config;
use Espo\Custom\Classes\Audit\BusinessAuditor;
use Espo\Entities\User;
use Espo\ORM\EntityManager;
use PDO;

/**
 * CRM-RPT-001: the eight business reports. Read-only and parameterised: every value a person types reaches the database
 * only as a bound parameter, and the only SQL text built from names is taken from fixed lists in this class. Nothing is
 * written except the audit record of a CSV export. The person needs read access to all records of the entities a report
 * reads (both human roles have it), so this cannot show more than the lists do.
 *
 * Two engines, eight named reports:
 *   activity   calls, meetings (and presentations, bag drops) and tasks, by person, team, week, kind or status
 *   enquiry    enquiries, by firm, head office, group, service type, month, postcode area or stage
 *
 * Meanings (the Product Owner confirms the open ones): "team" is the team(s) the assigned person belongs to, because the
 * activity record carries no team of its own; a person in two teams is counted once under each team and once in the
 * total. "Booked" is when the record was made (the Salesforce creation date where one was imported, otherwise the CRM
 * creation date); "event" is when the activity happens (a task's event date is its due date). Dates are the person's own
 * calendar days, both ends included, weeks start on Monday.
 */
class ReportService
{
    public const MAX_ROWS = 20000;
    public const MAX_DETAIL = 5000;
    public const MAX_DAYS = 3660;

    public const KINDS = [
        'call' => 'Call',
        'meeting' => 'Meeting',
        'presentation' => 'Presentation',
        'bagdrop' => 'Bag drop',
        'othermeeting' => 'Other meeting',
        'task' => 'Task',
    ];

    public const OUTSTANDING = ['Not Started', 'Started'];
    private const TASK_STATUSES = ['Not Started', 'Started', 'Completed', 'Canceled', 'Deferred'];
    private const STAGES = ['Enquiry', 'Quoted', 'Instructed', 'Lost'];

    public const REPORTS = [
        'weekly-team-activity' => [
            'title' => 'Weekly sales team activity',
            'engine' => 'activity',
            'preset' => ['basis' => 'event', 'kinds' => ['call', 'meeting', 'presentation', 'bagdrop', 'othermeeting'], 'groupBy' => 'weekTeam'],
            'about' => 'Calls, meetings and presentations for each week and team, with totals. A person in two teams is counted under each team and once in the total. Click a count to see the activities behind it.',
        ],
        'individual-activity' => [
            'title' => 'Individual activity in a date range',
            'engine' => 'activity',
            'preset' => ['basis' => 'event', 'kinds' => ['call', 'meeting', 'presentation', 'bagdrop', 'othermeeting', 'task'], 'groupBy' => 'kind', 'needUser' => true],
            'about' => 'Everything one named person did or has planned between two dates, both days included. Tasks count on their due date.',
        ],
        'presentations-booked' => [
            'title' => 'Presentations booked in a date range',
            'engine' => 'activity',
            'preset' => ['basis' => 'booked', 'kinds' => ['presentation'], 'groupBy' => 'user'],
            'about' => 'Presentations by the day they were booked (created). Change "Date is" to the event date to see them by the day they take place; both dates are shown on every row.',
        ],
        'meetings-booked' => [
            'title' => 'Meetings booked in a date range',
            'engine' => 'activity',
            'preset' => ['basis' => 'booked', 'kinds' => ['meeting'], 'groupBy' => 'user'],
            'about' => 'Meetings (not presentations or bag drops) by the day they were booked. Change "Date is" to the event date to see them by the day they take place.',
        ],
        'enquiries-by-firm-group' => [
            'title' => 'Enquiries by firm, group and postcode',
            'engine' => 'enquiry',
            'preset' => ['dateBasis' => 'created', 'groupBy' => 'group'],
            'about' => 'Enquiries counted once each, by firm group (independent firms under "No group"), head office or firm. Filter by postcode area or district, taken from the firm\'s address or from the enquiry.',
        ],
        'enquiries-by-service-type' => [
            'title' => 'Enquiries by service type, firm and date',
            'engine' => 'enquiry',
            'preset' => ['dateBasis' => 'created', 'groupBy' => 'serviceType'],
            'about' => 'Enquiries by service type, firm or month in a date range, filtered by postcode area or district (for example PE, NG, PE1).',
        ],
        'meeting-geography' => [
            'title' => 'Where meetings are held (what the CRM records)',
            'engine' => 'activity',
            'preset' => ['basis' => 'event', 'kinds' => ['meeting', 'presentation', 'bagdrop', 'othermeeting'], 'groupBy' => 'postcodeArea', 'detailOnly' => false],
            'about' => 'A meeting has no address of its own. This groups meetings by the postcode area of the firm or enquiry they belong to, which is all the CRM records about where a meeting is. No map and no live tracking.',
        ],
        'outstanding-tasks' => [
            'title' => 'Outstanding tasks by individual',
            'engine' => 'activity',
            'preset' => ['basis' => 'event', 'kinds' => ['task'], 'groupBy' => 'user', 'statuses' => self::OUTSTANDING, 'noDates' => true],
            'about' => 'Tasks that are Not Started or Started (completed and cancelled are left out; tick "include Deferred" to add those) with how many are overdue today in your time zone.',
        ],
    ];

    public function __construct(
        private EntityManager $entityManager,
        private Config $config,
        private Acl $acl,
        private BusinessAuditor $auditor,
    ) {}

    /** @return array<string, mixed> what the page needs to build its form */
    public function options(User $user): array
    {
        $this->assertAllowed($user);

        $pdo = $this->entityManager->getPDO();

        $users = $this->rows($pdo, "SELECT id, user_name, first_name, last_name FROM user WHERE deleted = 0 AND is_active = 1 AND type IN ('regular','admin') AND last_name IS NOT NULL AND last_name <> '' ORDER BY last_name, first_name", []);
        $teams = $this->rows($pdo, 'SELECT id, name FROM team WHERE deleted = 0 ORDER BY name', []);
        $types = $this->rows($pdo, 'SELECT id, name FROM service_type WHERE deleted = 0 ORDER BY name', []);

        $reports = [];

        foreach (self::REPORTS as $id => $def) {
            $reports[] = ['id' => $id, 'title' => $def['title'], 'engine' => $def['engine'], 'about' => $def['about'], 'preset' => $def['preset']];
        }

        return [
            'reports' => $reports,
            'users' => array_map(fn ($r) => ['id' => $r['id'], 'name' => $this->personName($r)], $users),
            'teams' => array_map(fn ($r) => ['id' => $r['id'], 'name' => $r['name']], $teams),
            'serviceTypes' => array_map(fn ($r) => ['id' => $r['id'], 'name' => $r['name']], $types),
            'kinds' => self::KINDS,
            'stages' => self::STAGES,
            'timeZone' => $this->zoneName($user),
            'today' => (new DateTimeImmutable('now', $this->zone($user)))->format('Y-m-d'),
        ];
    }

    /**
     * @param array<string, mixed> $q the request parameters
     * @return array<string, mixed>
     */
    public function run(User $user, string $reportId, array $q, bool $detail = false): array
    {
        $this->assertAllowed($user);

        if (!isset(self::REPORTS[$reportId])) {
            throw new ReportRefusal('report_unknown');
        }

        $def = self::REPORTS[$reportId];
        $preset = $def['preset'];
        $zone = $this->zone($user);
        $today = (new DateTimeImmutable('now', $zone))->format('Y-m-d');

        $from = $this->optionalDate($q['from'] ?? null);
        $to = $this->optionalDate($q['to'] ?? null);

        if (!empty($preset['noDates'])) {
            $from = $to = null;
        } elseif (($from === null) !== ($to === null)) {
            throw new ReportRefusal('range_incomplete');
        }

        if ($from !== null && $to !== null) {
            if ($from > $to) {
                throw new ReportRefusal('range_reversed');
            }

            if ((new DateTimeImmutable($from))->diff(new DateTimeImmutable($to))->days > self::MAX_DAYS) {
                throw new ReportRefusal('range_too_long');
            }
        }

        if ($def['engine'] === 'activity') {
            $result = $this->activityReport($user, $reportId, $preset, $q, $from, $to, $zone, $today, $detail);
        } else {
            $result = $this->enquiryReport($user, $preset, $q, $from, $to, $zone, $detail);
        }

        $result['report'] = $reportId;
        $result['title'] = $def['title'];
        $result['from'] = $from;
        $result['to'] = $to;
        $result['timeZone'] = $zone->getName();

        return $result;
    }

    /**
     * A CSV of the detail rows (or of the totals when the report has no detail), written only after its audit record is
     * stored: the record is the same export audit the lists use, so an export cannot happen without being recorded.
     *
     * @param array<string, mixed> $q
     * @return array{filename: string, csv: string, rows: int}
     */
    public function export(User $user, string $reportId, array $q): array
    {
        $result = $this->run($user, $reportId, $q, true);

        $columns = $result['detailColumns'] ?? $result['columns'];
        $rows = $result['detail'] ?? $result['rows'];

        $lines = [$this->csvLine(array_column($columns, 'label'))];

        foreach ($rows as $row) {
            $cells = [];

            foreach ($columns as $c) {
                $cells[] = $row[$c['key']] ?? '';
            }

            $lines[] = $this->csvLine($cells);
        }

        $count = count($rows);
        $detail = json_encode(['report' => $reportId, 'params' => $this->auditParams($q)]);

        $this->auditor->record(BusinessAuditor::KIND_EXPORT, 'Report', '', $reportId, $count, $detail === false ? '' : $detail);

        return ['filename' => $reportId . '-' . gmdate('Ymd-His') . '.csv', 'csv' => implode("\r\n", $lines) . "\r\n", 'rows' => $count];
    }

    // ------------------------------------------------------------------ activities

    /**
     * @param array<string, mixed> $preset
     * @param array<string, mixed> $q
     * @return array<string, mixed>
     */
    private function activityReport(User $user, string $reportId, array $preset, array $q, ?string $from, ?string $to, DateTimeZone $zone, string $today, bool $detail): array
    {
        $basis = ($q['basis'] ?? $preset['basis']) === 'booked' ? 'booked' : 'event';
        $kinds = $this->kindList($q['kinds'] ?? $preset['kinds']);
        $userId = $this->optionalId($q['userId'] ?? null);
        $teamId = $this->optionalId($q['teamId'] ?? null);
        $groupBy = $this->pick($q['groupBy'] ?? $preset['groupBy'], ['weekTeam', 'user', 'team', 'week', 'kind', 'status', 'postcodeArea', 'none'], $preset['groupBy']);
        $weekStart = $this->optionalDate($q['weekStart'] ?? null);
        $teamFilterNone = ($q['teamId'] ?? '') === 'none';
        $tokens = $this->postcodeTokens($q['postcode'] ?? null);

        if (!empty($preset['needUser']) && $userId === null) {
            throw new ReportRefusal('user_required');
        }

        if ($kinds === []) {
            throw new ReportRefusal('kind_required');
        }

        $statuses = $preset['statuses'] ?? null;

        if (array_key_exists('statuses', $q)) {
            $statuses = array_values(array_intersect(self::TASK_STATUSES, is_array($q['statuses']) ? $q['statuses'] : [(string) $q['statuses']]));
        }

        if (!empty($preset['statuses']) && !empty($q['includeDeferred'])) {
            $statuses = array_merge($statuses ?? [], ['Deferred']);
        }

        $pdo = $this->entityManager->getPDO();
        $teamsOf = $this->teamsByUser($pdo);

        $items = [];

        foreach ($this->activitySources($kinds) as $source => $sourceKinds) {
            foreach ($this->fetchActivities($pdo, $source, $basis, $from, $to, $userId, $statuses) as $row) {
                $kind = $this->kindOf($source, $row['mtype'] ?? null);

                if (!in_array($kind, $sourceKinds, true)) {
                    continue;
                }

                $eventDay = $this->eventDay($row, $zone);
                $bookedDay = Period::localDay($row['booked_dt'], $zone);
                $day = $basis === 'booked' ? $bookedDay : $eventDay;

                if (!Period::inRange($day, $from, $to)) {
                    continue;
                }

                if ($weekStart !== null && ($day === null || Period::weekStart($day) !== $weekStart)) {
                    continue;
                }

                $postcode = $row['firm_pc'] !== null && $row['firm_pc'] !== '' ? $row['firm_pc'] : ($row['enq_pc'] ?? null);

                if ($tokens !== null && !Postcode::matches($postcode, $tokens) && !Postcode::matches($row['enq_pc'] ?? null, $tokens)) {
                    continue;
                }

                $teams = $teamsOf[$row['assigned_user_id'] ?? ''] ?? [];

                if ($teamId !== null && !isset($teams[$teamId])) {
                    continue;
                }

                if ($teamFilterNone && $teams !== []) {
                    continue;
                }

                $items[] = [
                    'id' => $row['id'],
                    'entity' => $this->entityOf($source),
                    'kind' => $kind,
                    'name' => (string) $row['name'],
                    'person' => $this->personName(['user_name' => $row['user_name'], 'first_name' => $row['first_name'], 'last_name' => $row['last_name']]),
                    'personId' => (string) ($row['assigned_user_id'] ?? ''),
                    'teams' => $teams === [] ? [['id' => 'none', 'name' => '(No team)']] : array_map(fn ($id, $n) => ['id' => $id, 'name' => $n], array_keys($teams), array_values($teams)),
                    'status' => (string) $row['status'],
                    'eventDay' => $eventDay,
                    'eventAt' => $this->eventAt($row, $zone),
                    'bookedDay' => $bookedDay,
                    'bookedAt' => Period::localTime($row['booked_dt'], $zone),
                    'day' => $day,
                    'about' => $this->aboutText($row),
                    'firm' => (string) ($row['firm'] ?? ''),
                    'firmPostcode' => (string) ($row['firm_pc'] ?? ''),
                    'enquiryPostcode' => (string) ($row['enq_pc'] ?? ''),
                    'postcodeArea' => Postcode::area($postcode) ?: '(none recorded)',
                ];

                if (count($items) > self::MAX_ROWS) {
                    throw new ReportRefusal('too_many_rows');
                }
            }
        }

        usort($items, fn ($a, $b) => [$a['day'] ?? '9999', $a['eventAt'] ?? '', $a['id']] <=> [$b['day'] ?? '9999', $b['eventAt'] ?? '', $b['id']]);

        $outstanding = $reportId === 'outstanding-tasks';
        $grouped = $this->groupActivities($items, $groupBy, $today, $outstanding);

        $result = [
            'engine' => 'activity',
            'basis' => $basis,
            'groupBy' => $groupBy,
            'columns' => $grouped['columns'],
            'rows' => $grouped['rows'],
            'total' => count($items),
            'totalLabel' => $outstanding ? 'Outstanding tasks' : 'Activities (each counted once)',
        ];

        if ($outstanding) {
            $result['overdue'] = count(array_filter($items, fn ($i) => $i['eventDay'] !== null && $i['eventDay'] < $today));
            $result['today'] = $today;
        }

        $result['detailColumns'] = $this->activityColumns();

        if ($detail || $groupBy === 'none') {
            $result['detail'] = array_map(fn ($i) => $this->activityDetailRow($i), array_slice($items, 0, $detail ? self::MAX_ROWS : self::MAX_DETAIL));
            $result['detailTruncated'] = !$detail && count($items) > self::MAX_DETAIL;
        }

        return $result;
    }

    /**
     * @param array<int, array<string, mixed>> $items
     * @return array{columns: array<int, array<string, string>>, rows: array<int, array<string, mixed>>}
     */
    private function groupActivities(array $items, string $groupBy, string $today, bool $outstanding): array
    {
        $kindKeys = array_keys(self::KINDS);

        $kindColumns = array_map(fn ($k) => ['key' => 'k_' . $k, 'label' => self::KINDS[$k], 'count' => true], $kindKeys);
        $present = array_unique(array_column($items, 'kind'));
        $kindColumns = array_values(array_filter($kindColumns, fn ($c) => in_array(self::KINDS[substr($c['key'], 2)], $present, true)));

        $buckets = [];

        foreach ($items as $item) {
            $keys = match ($groupBy) {
                'weekTeam' => array_map(fn ($t) => [($item['day'] ? Period::weekStart($item['day']) : '(no date)') . '|' . $t['id'], $item['day'] ? Period::weekStart($item['day']) : '(no date)', $t], $item['teams']),
                'team' => array_map(fn ($t) => [$t['id'], null, $t], $item['teams']),
                'user' => [[$item['personId'], null, null]],
                'week' => [[$item['day'] ? Period::weekStart($item['day']) : '(no date)', $item['day'] ? Period::weekStart($item['day']) : '(no date)', null]],
                'kind' => [[$item['kind'], null, null]],
                'status' => [[$item['status'], null, null]],
                'postcodeArea' => [[$item['postcodeArea'], null, null]],
                default => [['all', null, null]],
            };

            foreach ($keys as [$key, $week, $team]) {
                $b = &$buckets[$key];
                $b ??= ['week' => $week, 'team' => $team['name'] ?? null, 'teamId' => $team['id'] ?? null, 'person' => $item['person'], 'personId' => $item['personId'], 'kind' => $item['kind'], 'status' => $item['status'], 'area' => $item['postcodeArea'], 'total' => 0, 'overdue' => 0, 'noDue' => 0, 'kinds' => []];
                $b['total']++;
                $b['kinds'][$item['kind']] = ($b['kinds'][$item['kind']] ?? 0) + 1;

                if ($item['kind'] === 'Task' && $item['eventDay'] === null) {
                    $b['noDue']++;
                } elseif ($item['kind'] === 'Task' && $item['eventDay'] < $today) {
                    $b['overdue']++;
                }

                unset($b);
            }
        }

        $columns = [];

        match ($groupBy) {
            'weekTeam' => array_push($columns, ['key' => 'week', 'label' => 'Week starting (Monday)'], ['key' => 'team', 'label' => 'Team']),
            'team' => $columns[] = ['key' => 'team', 'label' => 'Team'],
            'user' => $columns[] = ['key' => 'person', 'label' => 'Person'],
            'week' => $columns[] = ['key' => 'week', 'label' => 'Week starting (Monday)'],
            'kind' => $columns[] = ['key' => 'kind', 'label' => 'Kind'],
            'status' => $columns[] = ['key' => 'status', 'label' => 'Status'],
            'postcodeArea' => $columns[] = ['key' => 'area', 'label' => 'Postcode area'],
            default => null,
        };

        if ($groupBy !== 'none') {
            if ($outstanding) {
                $columns[] = ['key' => 'total', 'label' => 'Outstanding', 'count' => true];
                $columns[] = ['key' => 'overdue', 'label' => 'Overdue', 'count' => true];
                $columns[] = ['key' => 'noDue', 'label' => 'No due date', 'count' => true];
            } else {
                foreach ($kindColumns as $c) {
                    $columns[] = $c;
                }

                $columns[] = ['key' => 'total', 'label' => 'Total', 'count' => true];
            }
        }

        $rows = [];

        foreach ($buckets as $b) {
            $row = ['week' => $b['week'], 'team' => $b['team'], 'person' => $b['person'], 'kind' => $b['kind'], 'status' => $b['status'], 'area' => $b['area'], 'total' => $b['total'], 'overdue' => $b['overdue'], 'noDue' => $b['noDue'],
                'drill' => array_filter([
                    'weekStart' => in_array($groupBy, ['weekTeam', 'week'], true) && $b['week'] !== '(no date)' ? $b['week'] : null,
                    'teamId' => in_array($groupBy, ['weekTeam', 'team'], true) ? $b['teamId'] : null,
                    'userId' => $groupBy === 'user' ? $b['personId'] : null,
                    'kinds' => $groupBy === 'kind' ? [array_search($b['kind'], self::KINDS, true)] : null,
                    'statuses' => $groupBy === 'status' ? [$b['status']] : null,
                    'postcode' => $groupBy === 'postcodeArea' && $b['area'] !== '(none recorded)' ? $b['area'] : null,
                ], fn ($v) => $v !== null && $v !== '')];

            foreach (self::KINDS as $k => $name) {
                $row['k_' . $k] = $b['kinds'][$name] ?? 0;
            }

            $rows[] = $row;
        }

        $sortKeys = match ($groupBy) {
            'weekTeam' => ['week', 'team'],
            'team' => ['team'],
            'user' => ['person'],
            'week' => ['week'],
            'kind' => ['kind'],
            'status' => ['status'],
            'postcodeArea' => ['area'],
            default => [],
        };

        usort($rows, function ($a, $b) use ($sortKeys) {
            foreach ($sortKeys as $k) {
                $c = strcmp((string) $a[$k], (string) $b[$k]);

                if ($c !== 0) {
                    return $c;
                }
            }

            return 0;
        });

        return ['columns' => $columns, 'rows' => $rows];
    }

    /** @return array<int, array<string, string>> */
    private function activityColumns(): array
    {
        return [
            ['key' => 'kind', 'label' => 'Kind'],
            ['key' => 'name', 'label' => 'Subject'],
            ['key' => 'person', 'label' => 'Assigned to'],
            ['key' => 'teams', 'label' => 'Team(s)'],
            ['key' => 'eventAt', 'label' => 'Event date'],
            ['key' => 'bookedAt', 'label' => 'Booked (created)'],
            ['key' => 'status', 'label' => 'Status'],
            ['key' => 'firm', 'label' => 'Firm'],
            ['key' => 'about', 'label' => 'About'],
            ['key' => 'firmPostcode', 'label' => 'Firm postcode'],
            ['key' => 'enquiryPostcode', 'label' => 'Enquiry postcode'],
        ];
    }

    /**
     * @param array<string, mixed> $i
     * @return array<string, mixed>
     */
    private function activityDetailRow(array $i): array
    {
        return [
            'id' => $i['id'],
            'entity' => $i['entity'],
            'kind' => $i['kind'],
            'name' => $i['name'],
            'person' => $i['person'],
            'teams' => implode(', ', array_column($i['teams'], 'name')),
            'eventAt' => $i['eventAt'] ?? '',
            'bookedAt' => $i['bookedAt'] ?? '',
            'status' => $i['status'],
            'firm' => $i['firm'],
            'about' => $i['about'],
            'firmPostcode' => $i['firmPostcode'],
            'enquiryPostcode' => $i['enquiryPostcode'],
        ];
    }

    /**
     * @param string[] $kinds
     * @return array<string, string[]> source table => the kinds wanted from it
     */
    private function activitySources(array $kinds): array
    {
        $out = [];
        $meetingKinds = array_values(array_intersect($kinds, ['Meeting', 'Presentation', 'Bag drop', 'Other meeting']));

        if (in_array('Call', $kinds, true)) {
            $out['call'] = ['Call'];
        }

        if ($meetingKinds !== []) {
            $out['meeting'] = $meetingKinds;
        }

        if (in_array('Task', $kinds, true)) {
            $out['task'] = ['Task'];
        }

        return $out;
    }

    /**
     * @param string[]|null $statuses
     * @return iterable<int, array<string, mixed>>
     */
    private function fetchActivities(PDO $pdo, string $source, string $basis, ?string $from, ?string $to, ?string $userId, ?array $statuses): iterable
    {
        $table = ['call' => '`call`', 'meeting' => '`meeting`', 'task' => '`task`'][$source];
        $evDt = $source === 'task' ? 'x.date_end' : 'x.date_start';
        $evD = $source === 'call' ? 'NULL' : ($source === 'task' ? 'x.date_end_date' : 'x.date_start_date');
        $mtype = $source === 'meeting' ? 'x.meeting_type' : 'NULL';

        $sql = "SELECT x.id, x.name, x.status, $evDt AS ev_dt, $evD AS ev_d, COALESCE(x.sf_created_at, x.created_at) AS booked_dt,
                       x.assigned_user_id, $mtype AS mtype, u.user_name, u.first_name, u.last_name,
                       a.name AS firm, a.billing_address_postal_code AS firm_pc, o.name AS enq_name, o.postcode AS enq_pc, x.parent_type
                FROM $table x
                LEFT JOIN user u ON u.id = x.assigned_user_id
                LEFT JOIN opportunity o ON x.parent_type = 'Opportunity' AND o.id = x.parent_id AND o.deleted = 0
                LEFT JOIN account a ON a.id = COALESCE(x.account_id, o.account_id) AND a.deleted = 0
                WHERE x.deleted = 0";
        $args = [];

        if ($from !== null && $to !== null) {
            [$lo, $hi] = Period::sqlWindow($from, $to);

            if ($basis === 'booked') {
                $sql .= ' AND COALESCE(x.sf_created_at, x.created_at) >= ? AND COALESCE(x.sf_created_at, x.created_at) < ?';
                array_push($args, $lo, $hi);
            } else {
                $sql .= " AND (($evDt >= ? AND $evDt < ?) OR ($evDt IS NULL AND $evD >= ? AND $evD <= ?))";
                array_push($args, $lo, $hi, substr($lo, 0, 10), substr($hi, 0, 10));
            }
        }

        if ($userId !== null) {
            $sql .= ' AND x.assigned_user_id = ?';
            $args[] = $userId;
        }

        if ($statuses !== null && $statuses !== []) {
            $sql .= ' AND x.status IN (' . implode(',', array_fill(0, count($statuses), '?')) . ')';
            array_push($args, ...$statuses);
        } elseif ($statuses === []) {
            $sql .= ' AND 1 = 0';
        }

        return $this->rows($pdo, $sql, $args);
    }

    private function kindOf(string $source, mixed $meetingType): string
    {
        if ($source === 'call') {
            return 'Call';
        }

        if ($source === 'task') {
            return 'Task';
        }

        return match ((string) $meetingType) {
            'Meeting', '' => 'Meeting',
            'Presentation' => 'Presentation',
            'Bag Drop' => 'Bag drop',
            default => 'Other meeting',
        };
    }

    private function entityOf(string $source): string
    {
        return ['call' => 'Call', 'meeting' => 'Meeting', 'task' => 'Task'][$source];
    }

    /** @param array<string, mixed> $row */
    private function eventDay(array $row, DateTimeZone $zone): ?string
    {
        return Period::localDay($row['ev_dt'] ?? null, $zone) ?? (($row['ev_d'] ?? null) ?: null);
    }

    /** @param array<string, mixed> $row */
    private function eventAt(array $row, DateTimeZone $zone): ?string
    {
        return Period::localTime($row['ev_dt'] ?? null, $zone) ?? (($row['ev_d'] ?? null) ?: null);
    }

    /** @param array<string, mixed> $row */
    private function aboutText(array $row): string
    {
        return (string) ($row['enq_name'] ?? '');
    }

    /** @return array<string, array<string, string>> user id => [team id => team name] */
    private function teamsByUser(PDO $pdo): array
    {
        $out = [];

        foreach ($this->rows($pdo, 'SELECT tu.user_id, t.id, t.name FROM team_user tu JOIN team t ON t.id = tu.team_id AND t.deleted = 0 WHERE tu.deleted = 0 ORDER BY t.name', []) as $r) {
            $out[$r['user_id']][$r['id']] = $r['name'];
        }

        return $out;
    }

    // ------------------------------------------------------------------ enquiries

    /**
     * @param array<string, mixed> $preset
     * @param array<string, mixed> $q
     * @return array<string, mixed>
     */
    private function enquiryReport(User $user, array $preset, array $q, ?string $from, ?string $to, DateTimeZone $zone, bool $detail): array
    {
        $dateBasis = $this->pick($q['dateBasis'] ?? $preset['dateBasis'], ['created', 'close'], 'created');
        $groupBy = $this->pick($q['groupBy'] ?? $preset['groupBy'], ['group', 'headOffice', 'firm', 'serviceType', 'month', 'postcodeArea', 'stage', 'none'], $preset['groupBy']);
        $source = $this->pick($q['postcodeSource'] ?? 'firm', ['firm', 'enquiry'], 'firm');
        $tokens = $this->postcodeTokens($q['postcode'] ?? null);
        $serviceTypeId = $this->optionalId($q['serviceTypeId'] ?? null);
        $firmName = $this->optionalText($q['firmName'] ?? null);
        $groupName = $this->optionalText($q['groupName'] ?? null);
        $stages = array_values(array_intersect(self::STAGES, is_array($q['stages'] ?? null) ? $q['stages'] : []));
        $userId = $this->optionalId($q['userId'] ?? null);
        $noGroup = ($q['groupName'] ?? '') === 'No group';
        $drill = [];

        foreach (['dGroup' => 'group', 'dHead' => 'headOffice', 'dFirm' => 'firm', 'dService' => 'serviceType', 'dMonth' => 'month', 'dStage' => 'stage', 'dArea' => 'area'] as $param => $field) {
            if (isset($q[$param]) && is_string($q[$param])) {
                $drill[$field] = mb_substr($q[$param], 0, 255);
            }
        }

        $sql = "SELECT o.id, o.name, o.stage, o.amount, o.close_date, COALESCE(o.sf_created_at, o.created_at) AS created_dt, o.postcode AS enq_pc,
                       o.assigned_user_id, u.user_name, u.first_name, u.last_name, o.service_type_id, st.name AS service_type,
                       a.id AS firm_id, a.name AS firm, a.billing_address_postal_code AS firm_pc, a.parent_id AS head_id, p.name AS head, a.firm_group_id, g.name AS grp
                FROM opportunity o
                LEFT JOIN account a ON a.id = o.account_id AND a.deleted = 0
                LEFT JOIN account p ON p.id = a.parent_id AND p.deleted = 0
                LEFT JOIN firm_group g ON g.id = a.firm_group_id AND g.deleted = 0
                LEFT JOIN service_type st ON st.id = o.service_type_id AND st.deleted = 0
                LEFT JOIN user u ON u.id = o.assigned_user_id
                WHERE o.deleted = 0";
        $args = [];

        if ($from !== null && $to !== null) {
            if ($dateBasis === 'close') {
                $sql .= ' AND o.close_date >= ? AND o.close_date <= ?';
                array_push($args, $from, $to);
            } else {
                [$lo, $hi] = Period::sqlWindow($from, $to);
                $sql .= ' AND COALESCE(o.sf_created_at, o.created_at) >= ? AND COALESCE(o.sf_created_at, o.created_at) < ?';
                array_push($args, $lo, $hi);
            }
        }

        if ($serviceTypeId !== null) {
            $sql .= ' AND o.service_type_id = ?';
            $args[] = $serviceTypeId;
        }

        if ($userId !== null) {
            $sql .= ' AND o.assigned_user_id = ?';
            $args[] = $userId;
        }

        if ($firmName !== null) {
            $sql .= " AND (a.name LIKE ? ESCAPE '!' OR p.name LIKE ? ESCAPE '!')";
            array_push($args, $this->like($firmName), $this->like($firmName));
        }

        if ($noGroup) {
            $sql .= ' AND a.firm_group_id IS NULL';
        } elseif ($groupName !== null) {
            $sql .= " AND g.name LIKE ? ESCAPE '!'";
            $args[] = $this->like($groupName);
        }

        if ($stages !== []) {
            $sql .= ' AND o.stage IN (' . implode(',', array_fill(0, count($stages), '?')) . ')';
            array_push($args, ...$stages);
        }

        if ($tokens !== null) {
            $col = $source === 'firm' ? 'a.billing_address_postal_code' : 'o.postcode';
            $sql .= ' AND (' . implode(' OR ', array_fill(0, count($tokens), "UPPER($col) LIKE ?")) . ')';

            foreach ($tokens as $t) {
                $args[] = $t . '%';
            }
        }

        $items = [];
        $pdo = $this->entityManager->getPDO();

        foreach ($this->rows($pdo, $sql, $args) as $r) {
            $createdDay = Period::localDay($r['created_dt'], $zone);
            $day = $dateBasis === 'close' ? ($r['close_date'] ?: null) : $createdDay;

            if (!Period::inRange($day, $from, $to)) {
                continue;
            }

            $pc = $source === 'firm' ? $r['firm_pc'] : $r['enq_pc'];

            if ($tokens !== null && !Postcode::matches($pc, $tokens)) {
                continue;
            }

            $item = [
                'id' => $r['id'],
                'name' => (string) $r['name'],
                'stage' => (string) $r['stage'],
                'fee' => $r['amount'] === null ? null : (float) $r['amount'],
                'closeDate' => (string) ($r['close_date'] ?? ''),
                'createdDay' => $createdDay ?? '',
                'month' => $day !== null ? substr($day, 0, 7) : '(no date)',
                'person' => $this->personName($r),
                'serviceType' => (string) ($r['service_type'] ?? '') ?: '(none)',
                'firmId' => (string) ($r['firm_id'] ?? ''),
                'firm' => (string) ($r['firm'] ?? '') ?: '(no firm)',
                'head' => (string) ($r['head'] ?? ''),
                'headOffice' => (string) ($r['head'] ?? '') ?: ((string) ($r['firm'] ?? '') ?: '(no firm)'),
                'group' => (string) ($r['grp'] ?? '') ?: 'No group',
                'firmPostcode' => (string) ($r['firm_pc'] ?? ''),
                'enquiryPostcode' => (string) ($r['enq_pc'] ?? ''),
                'area' => Postcode::area($pc) ?: '(none recorded)',
            ];

            foreach ($drill as $field => $wanted) {
                if ($item[$field] !== $wanted) {
                    continue 2;
                }
            }

            $items[] = $item;

            if (count($items) > self::MAX_ROWS * 4) {
                throw new ReportRefusal('too_many_rows');
            }
        }

        usort($items, fn ($a, $b) => [$a['firm'], $a['name'], $a['id']] <=> [$b['firm'], $b['name'], $b['id']]);

        $key = ['group' => 'group', 'headOffice' => 'headOffice', 'firm' => 'firm', 'serviceType' => 'serviceType', 'month' => 'month', 'postcodeArea' => 'area', 'stage' => 'stage', 'none' => null][$groupBy];
        $buckets = [];

        foreach ($items as $i) {
            $k = $key === null ? 'all' : $i[$key];
            $b = &$buckets[$k];
            $b ??= ['label' => $k, 'count' => 0, 'fee' => 0.0, 'firms' => [], 'group' => $i['group'], 'head' => $i['headOffice']];
            $b['count']++;
            $b['fee'] += $i['fee'] ?? 0.0;

            if ($i['firmId'] !== '') {
                $b['firms'][$i['firmId']] = true;
            }

            unset($b);
        }

        ksort($buckets, SORT_NATURAL | SORT_FLAG_CASE);
        $labels = ['group' => 'Firm group', 'headOffice' => 'Head office', 'firm' => 'Firm', 'serviceType' => 'Service type', 'month' => 'Month', 'postcodeArea' => 'Postcode area', 'stage' => 'Stage', 'none' => 'All'];

        $columns = [['key' => 'label', 'label' => $labels[$groupBy]]];

        if ($groupBy === 'firm') {
            $columns[] = ['key' => 'head', 'label' => 'Head office'];
            $columns[] = ['key' => 'group', 'label' => 'Firm group'];
        }

        if (in_array($groupBy, ['group', 'headOffice'], true)) {
            $columns[] = ['key' => 'firms', 'label' => 'Firms with enquiries', 'count' => true];
        }

        array_push($columns, ['key' => 'count', 'label' => 'Enquiries', 'count' => true], ['key' => 'fee', 'label' => 'Quoted fees (GBP)', 'money' => true]);

        $rows = [];

        foreach ($buckets as $b) {
            $rows[] = ['label' => $b['label'], 'head' => $b['head'], 'group' => $b['group'], 'firms' => count($b['firms']), 'count' => $b['count'], 'fee' => round($b['fee'], 2),
                'drill' => $key === null ? [] : [$this->drillKey($groupBy) => $b['label']]];
        }

        $detailColumns = [
            ['key' => 'name', 'label' => 'Enquiry'],
            ['key' => 'stage', 'label' => 'Stage'],
            ['key' => 'firm', 'label' => 'Firm'],
            ['key' => 'head', 'label' => 'Head office'],
            ['key' => 'group', 'label' => 'Firm group'],
            ['key' => 'serviceType', 'label' => 'Service type'],
            ['key' => 'fee', 'label' => 'Quoted fee (GBP)'],
            ['key' => 'person', 'label' => 'Owner'],
            ['key' => 'createdDay', 'label' => 'Created'],
            ['key' => 'closeDate', 'label' => 'Close date'],
            ['key' => 'firmPostcode', 'label' => 'Firm postcode'],
            ['key' => 'enquiryPostcode', 'label' => 'Enquiry postcode'],
        ];

        $result = [
            'engine' => 'enquiry',
            'dateBasis' => $dateBasis,
            'postcodeSource' => $source,
            'groupBy' => $groupBy,
            'columns' => $columns,
            'rows' => $rows,
            'total' => count($items),
            'totalLabel' => 'Enquiries (each counted once)',
            'totalFees' => round(array_sum(array_map(fn ($i) => $i['fee'] ?? 0.0, $items)), 2),
            'detailColumns' => $detailColumns,
        ];

        if ($detail || $groupBy === 'none') {
            $result['detail'] = array_map(fn ($i) => ['id' => $i['id']] + $i, array_slice($items, 0, $detail ? self::MAX_ROWS : self::MAX_DETAIL));
            $result['detailTruncated'] = !$detail && count($items) > self::MAX_DETAIL;
        }

        return $result;
    }

    private function drillKey(string $groupBy): string
    {
        return ['group' => 'dGroup', 'headOffice' => 'dHead', 'firm' => 'dFirm', 'serviceType' => 'dService', 'month' => 'dMonth', 'postcodeArea' => 'dArea', 'stage' => 'dStage'][$groupBy] ?? 'dNone';
    }

    // ------------------------------------------------------------------ helpers

    private function assertAllowed(User $user): void
    {
        if ($user->isApi() || $user->isPortal() || $user->isSystem()) {
            throw new ReportRefusal('caller_not_permitted');
        }

        foreach (['Call', 'Meeting', 'Task', 'Opportunity', 'Account'] as $scope) {
            if ($this->acl->getLevel($scope, 'read') !== 'all') {
                throw new ReportRefusal('caller_not_permitted');
            }
        }
    }

    private function zoneName(User $user): string
    {
        $prefs = $this->entityManager->getEntityById('Preferences', $user->getId());
        $name = $prefs ? (string) $prefs->get('timeZone') : '';
        $name = $name !== '' ? $name : (string) $this->config->get('timeZone');

        return Period::zone($name !== '' ? $name : null)->getName();
    }

    private function zone(User $user): DateTimeZone
    {
        return new DateTimeZone($this->zoneName($user));
    }

    private function optionalDate(mixed $v): ?string
    {
        if ($v === null || $v === '') {
            return null;
        }

        $d = Period::date($v);

        if ($d === null) {
            throw new ReportRefusal('date_invalid');
        }

        return $d;
    }

    private function optionalId(mixed $v): ?string
    {
        if (!is_string($v) || $v === '' || $v === 'none') {
            return null;
        }

        if (!preg_match('/^[A-Za-z0-9]{1,24}$/', $v)) {
            throw new ReportRefusal('id_invalid');
        }

        return $v;
    }

    private function optionalText(mixed $v): ?string
    {
        if (!is_string($v)) {
            return null;
        }

        $v = trim($v);

        return $v === '' ? null : mb_substr($v, 0, 100);
    }

    /** @return string[]|null */
    private function postcodeTokens(mixed $v): ?array
    {
        if (!is_string($v) || trim($v) === '') {
            return null;
        }

        $t = Postcode::parseTokens($v);

        if ($t === null) {
            throw new ReportRefusal('postcode_invalid');
        }

        return $t;
    }

    /** @param mixed $v @return string[] the kind labels wanted */
    private function kindList(mixed $v): array
    {
        $v = is_array($v) ? $v : [(string) $v];
        $out = [];

        foreach ($v as $k) {
            if (isset(self::KINDS[$k])) {
                $out[] = self::KINDS[$k];
            }
        }

        return array_values(array_unique($out));
    }

    /** @param string[] $allowed */
    private function pick(mixed $v, array $allowed, string $default): string
    {
        return is_string($v) && in_array($v, $allowed, true) ? $v : $default;
    }

    private function like(string $text): string
    {
        return '%' . str_replace(['!', '%', '_'], ['!!', '!%', '!_'], $text) . '%';
    }

    /** @param array<string, mixed> $r */
    private function personName(array $r): string
    {
        $name = trim(((string) ($r['first_name'] ?? '')) . ' ' . ((string) ($r['last_name'] ?? '')));

        if ($name !== '') {
            return $name;
        }

        $login = (string) ($r['user_name'] ?? '');

        return $login !== '' ? $login : '(unassigned)';
    }

    /**
     * @param array<int, mixed> $args
     * @return array<int, array<string, mixed>>
     */
    private function rows(PDO $pdo, string $sql, array $args): array
    {
        $st = $pdo->prepare($sql);
        $st->execute($args);

        return $st->fetchAll(PDO::FETCH_ASSOC);
    }

    /** @param array<int, mixed> $cells */
    private function csvLine(array $cells): string
    {
        return implode(',', array_map(function ($c) {
            $c = is_float($c) ? (string) $c : (string) ($c ?? '');

            if ($c !== '' && strpbrk($c[0], "=+-@\t\r") !== false) {
                $c = "'" . $c;
            }

            return '"' . str_replace('"', '""', $c) . '"';
        }, $cells));
    }

    /**
     * @param array<string, mixed> $q
     * @return array<string, mixed> only the filter values a person typed, never a secret
     */
    private function auditParams(array $q): array
    {
        $keep = ['from', 'to', 'basis', 'dateBasis', 'kinds', 'userId', 'teamId', 'groupBy', 'postcode', 'postcodeSource', 'serviceTypeId', 'firmName', 'groupName', 'stages', 'weekStart', 'statuses', 'includeDeferred', 'dGroup', 'dHead', 'dFirm', 'dService', 'dMonth', 'dStage', 'dArea'];

        return array_intersect_key($q, array_flip($keep));
    }
}
