<?php

namespace Espo\Custom\Classes\Sync;

use Espo\Core\Exceptions\BadRequest;
use Espo\Core\Exceptions\Conflict;
use Espo\Core\Exceptions\Forbidden;
use Espo\Core\FieldValidation\FieldValidationManager;
use Espo\Core\Utils\Json;
use Espo\Core\Utils\Metadata;
use Espo\Custom\Classes\Audit\BusinessAuditor;
use Espo\Entities\User;
use Espo\ORM\Entity;
use Espo\ORM\EntityManager;
use Espo\ORM\Query\SelectBuilder;
use Closure;
use stdClass;
use Throwable;

/**
 * CRM-SYNC-001: the server side of the manual Salesforce Sync. It holds the run records, the rules for moving a run
 * from one state to the next, the audit, and the one guarded write the sync engine uses for each record. The engine
 * itself (the comparison of a sealed snapshot with the CRM, the preview and the apply) is a command-line program on
 * the host (sync/, scripts/sync.sh); this class never reads Salesforce data and never contacts Salesforce.
 *
 * Rules held here, whatever the caller:
 * - only an administrator starts a preview, confirms an apply or cancels (server-side check, in the API action);
 * - only the sync processor (the API account er-sync, which holds the read-only role) claims runs, reports and
 *   writes records, and only through the routes here;
 * - a checkpoint belongs to the source that was imported (the identity its sealed manifest declares): a source with
 *   no declared identity has none and is compared in full only, and an older extract of a source is refused;
 * - a conflicting record is held unless the administrator chose, for that record and in the confirmation of that
 *   preview, to keep the CRM's values or to take Salesforce's; the choice is stored on the run and checked again
 *   for every record written;
 * - one run is active at a time; a preview can be confirmed once, only while it is the latest and the checkpoint has
 *   not moved; the apply it makes is bound to the preview's digest;
 * - the audit of a confirmation, of an apply starting and of every outcome is written in the same transaction as the
 *   change it records, and a run that cannot be audited does not start or end;
 * - "completed" is only ever stored for an apply whose counts add up with no refusal, failure or stale record;
 * - a run whose processor stops reporting is marked interrupted, never completed;
 * - a record is written only through applyItem: fields on the declared Salesforce-owned list, and only if the stored
 *   values it expects are still there (compare-and-set under a row lock); ERm-owned fields, the FirmID, the group and
 *   the Salesforce id are never written; nothing is deleted.
 */
class SyncService
{
    public const WRITE_OPTION = 'syncWrite';
    public const RUN = 'SyncRun';
    public const SOURCE = 'SyncSource';

    public const KIND_PREVIEW_REQUESTED = 'syncPreviewRequested';
    public const KIND_PREVIEW_READY = 'syncPreviewReady';
    public const KIND_CONFIRMED = 'syncConfirmed';
    public const KIND_APPLY_STARTED = 'syncApplyStarted';
    public const KIND_COMPLETED = 'syncRunCompleted';
    public const KIND_PARTIAL = 'syncRunPartial';
    public const KIND_FAILED = 'syncRunFailed';
    public const KIND_INTERRUPTED = 'syncRunInterrupted';
    public const KIND_CANCELLED = 'syncCancelled';

    public const KINDS = [
        self::KIND_PREVIEW_REQUESTED, self::KIND_PREVIEW_READY, self::KIND_CONFIRMED, self::KIND_APPLY_STARTED,
        self::KIND_COMPLETED, self::KIND_PARTIAL, self::KIND_FAILED, self::KIND_INTERRUPTED, self::KIND_CANCELLED,
    ];

    /** A run in one of these states blocks the next. */
    public const ACTIVE = ['requested', 'running', 'confirmed', 'applying'];
    public const TERMINAL = ['completed', 'partial', 'failed', 'cancelled', 'interrupted', 'stale', 'used'];
    public const MODES = ['incremental', 'full'];
    public const PROCESSOR_USER = 'er-sync';
    public const CONFLICT_LIMIT = 40;
    public const SOURCE_LIMIT = 200;
    public const SOURCE_SHOWN_DAYS = 3;

    /** Seconds without a report after which a running run is interrupted; and the processor is taken as stopped. */
    public const SILENCE_SECONDS = 600;
    public const PROCESSOR_SECONDS = 90;
    private const LOCK = 'erm-salesforce-sync';
    private const TEXT_LIMIT = 3900;

    /** @param ?Closure $mutex Replaces the database lock in tests: fn(callable $work): mixed */
    public function __construct(
        private EntityManager $entityManager,
        private Metadata $metadata,
        private FieldValidationManager $validation,
        private ?Closure $mutex = null,
    ) {}

    // ---------------------------------------------------------------- the one-run-at-a-time lock

    /** @template T @param callable():T $work @return T */
    private function exclusively(callable $work): mixed
    {
        if ($this->mutex !== null) {
            return ($this->mutex)(fn() => $this->entityManager->getTransactionManager()->run(fn() => $work()));
        }

        $pdo = $this->entityManager->getPDO();
        $got = $pdo->query("SELECT GET_LOCK('" . self::LOCK . "', 15)")->fetchColumn();

        if ((int) $got !== 1) {
            throw new Conflict('Another Salesforce Sync change is in progress. Try again in a moment.');
        }

        try {
            return $this->entityManager->getTransactionManager()->run(fn() => $work());
        } finally {
            $pdo->query("SELECT RELEASE_LOCK('" . self::LOCK . "')");
        }
    }

    // ---------------------------------------------------------------- helpers

    private function now(): string
    {
        return gmdate('Y-m-d H:i:s');
    }

    private function run(string $id, bool $lock = false): Entity
    {
        $repository = $this->entityManager->getRDBRepository(self::RUN);
        $run = ($lock ? $repository->forUpdate() : $repository)->where(['id' => $id])->findOne();

        if (!$run) {
            throw new BadRequest('That sync run does not exist.');
        }

        return $run;
    }

    private function save(Entity $run): void
    {
        $this->entityManager->saveEntity($run, [self::WRITE_OPTION => true]);
    }

    private function auditor(User $actor): BusinessAuditor
    {
        return new BusinessAuditor($this->entityManager, $actor);
    }

    /** @return array<string, int> */
    private function cleanCounts(mixed $counts): array
    {
        $out = [];

        foreach (is_array($counts) ? $counts : [] as $key => $value) {
            if (is_string($key) && preg_match('/^[a-z][a-z0-9_]{0,39}$/', $key) && is_int($value) && $value >= 0 && $value <= 1000000000 && count($out) < 80) {
                $out[$key] = $value;
            }
        }

        return $out;
    }

    /** @return array<string, mixed> */
    private function decode(?string $text): array
    {
        $data = $text ? json_decode($text, true) : null;

        return is_array($data) ? $data : [];
    }

    /** @return list<array<string, mixed>> */
    private function decodeList(?string $text): array
    {
        $data = $text ? json_decode($text, true) : null;

        return is_array($data) ? array_values($data) : [];
    }

    private function cleanId(mixed $value): ?string
    {
        return is_string($value) && preg_match('/^[A-Za-z0-9._-]{1,64}$/', $value) ? $value : null;
    }

    private function cleanStamp(mixed $value): ?string
    {
        return is_string($value) && preg_match('/^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}/', $value) ? str_replace('T', ' ', substr($value, 0, 19)) : null;
    }

    /** @return array<string, mixed> counts and codes only, never record content */
    public function describe(Entity $run): array
    {
        return [
            'id' => $run->getId(), 'name' => $run->get('name'), 'kind' => $run->get('kind'), 'status' => $run->get('status'),
            'mode' => $run->get('mode'), 'sourceName' => $run->get('sourceName'), 'previewRunId' => $run->get('previewRunId'),
            'snapshotDigest' => $run->get('snapshotDigest'), 'previewDigest' => $run->get('previewDigest'),
            'mappingVersion' => $run->get('mappingVersion'), 'ownershipVersion' => $run->get('ownershipVersion'),
            'watermarkIn' => $run->get('watermarkIn'), 'watermarkOut' => $run->get('watermarkOut'),
            'counts' => $this->decode($run->get('counts')), 'reasons' => $this->decode($run->get('reasons')),
            'tally' => $this->decode($run->get('tally')), 'errorCode' => $run->get('errorCode'), 'requestedByName' => $run->get('requestedByName'),
            'requestedAt' => $run->get('requestedAt'), 'confirmedByName' => $run->get('confirmedByName'),
            'confirmedAt' => $run->get('confirmedAt'), 'startedAt' => $run->get('startedAt'), 'finishedAt' => $run->get('finishedAt'),
            'sourceId' => $run->get('sourceId'), 'snapshotAt' => $run->get('snapshotAt'),
            'conflicts' => $this->decodeList($run->get('conflicts')), 'resolutions' => $this->decode($run->get('resolutions')),
        ];
    }

    /** The watermark of the last completed apply of this source. A source without a declared identity has none. */
    public function checkpoint(?string $sourceId): ?string
    {
        $run = $this->lastApplied($sourceId);

        return $run ? ($run->get('watermarkOut') ?: null) : null;
    }

    private function lastApplied(?string $sourceId): ?Entity
    {
        if ($sourceId === null || $sourceId === '') {
            return null;
        }

        return $this->entityManager->getRDBRepository(self::RUN)
            ->where(['kind' => 'apply', 'status' => 'completed', 'sourceId' => $sourceId])->order('finishedAt', 'DESC')->limit(0, 1)->findOne();
    }

    public function processorAlive(): bool
    {
        $latest = $this->entityManager->getRDBRepository(self::SOURCE)->order('seenAt', 'DESC')->limit(0, 1)->findOne();

        return $latest && strtotime((string) $latest->get('seenAt') . ' UTC') >= time() - self::PROCESSOR_SECONDS;
    }

    /** Marks a run whose processor has stopped reporting as interrupted (never completed), with its audit. */
    private function interruptSilent(): void
    {
        $limit = gmdate('Y-m-d H:i:s', time() - self::SILENCE_SECONDS);

        foreach ($this->entityManager->getRDBRepository(self::RUN)->forUpdate()
            ->where(['status' => ['running', 'applying'], 'heartbeatAt<' => $limit])->find() as $run) {
            $run->set(['status' => 'interrupted', 'errorCode' => 'processor_silent', 'finishedAt' => $this->now()]);
            $this->save($run);
            $this->auditor($this->actorOf($run))->record(
                self::KIND_INTERRUPTED, self::RUN, (string) $run->getId(), (string) $run->get('name'), null,
                'The sync processor stopped reporting; the run is interrupted and was not completed.'
            );
        }
    }

    private function actorOf(Entity $run): User
    {
        $id = $run->get('confirmedById') ?: $run->get('requestedById');
        $user = $id ? $this->loadUser((string) $id) : null;

        if (!$user instanceof User) {
            throw new Forbidden('The administrator who started this run no longer exists.');
        }

        return $user;
    }

    /** The person who started or confirmed a run (a seam the tests replace). */
    protected function loadUser(string $id): ?User
    {
        $user = $this->entityManager->getEntityById('User', $id);

        return $user instanceof User ? $user : null;
    }

    // ---------------------------------------------------------------- administrator actions

    /** @return array<string, mixed> */
    public function state(): array
    {
        $this->exclusively(fn() => $this->interruptSilent());
        $sources = [];

        $recent = gmdate('Y-m-d H:i:s', time() - self::SOURCE_SHOWN_DAYS * 86400);

        foreach ($this->entityManager->getRDBRepository(self::SOURCE)->order('name')->find() as $source) {
            // A source the worker stopped listing days ago is history, not a choice: it is left out of the page's list.
            if (!$source->get('eligible') && (string) $source->get('seenAt') < $recent) {
                continue;
            }

            $id = $source->get('sourceId') ?: null;
            $sources[] = ['name' => $source->get('name'), 'kind' => $source->get('kind'), 'eligible' => (bool) $source->get('eligible'),
                'reason' => $source->get('reason'), 'digest' => $source->get('digest'), 'counts' => $this->decode($source->get('counts')),
                'identified' => $id !== null, 'sourceId' => $id, 'snapshotAt' => $source->get('snapshotAt') ?: null, 'checkpoint' => $this->checkpoint($id)];
        }

        $runs = [];

        foreach ($this->entityManager->getRDBRepository(self::RUN)->order('createdAt', 'DESC')->limit(0, 30)->find() as $run) {
            $runs[] = $this->describe($run);
        }

        return ['sources' => $sources, 'runs' => $runs, 'processorAlive' => $this->processorAlive(), 'modes' => self::MODES];
    }

    /** @return array<string, mixed> */
    public function requestPreview(User $admin, string $source, string $mode): array
    {
        if (!in_array($mode, self::MODES, true)) {
            throw new BadRequest('The mode must be incremental or full.');
        }

        return $this->exclusively(function () use ($admin, $source, $mode): array {
            $this->interruptSilent();
            $catalogue = $this->entityManager->getRDBRepository(self::SOURCE)->where(['name' => $source])->findOne();

            if (!$catalogue || !$catalogue->get('eligible')) {
                throw new BadRequest('That source is not available for a sync here.');
            }

            $sourceId = $catalogue->get('sourceId') ?: null;
            $snapshotAt = $catalogue->get('snapshotAt') ?: null;

            if ($mode === 'incremental' && $sourceId === null) {
                throw new BadRequest('This source does not declare its identity, so only a full comparison is possible.');
            }

            $last = $this->lastApplied($sourceId);

            if ($last && $snapshotAt !== null && $last->get('snapshotAt') && (string) $snapshotAt < (string) $last->get('snapshotAt')) {
                throw new Conflict('This extract is older than the one last applied from this source. It cannot be used.');
            }

            if ($this->entityManager->getRDBRepository(self::RUN)->where(['status' => self::ACTIVE])->findOne()) {
                throw new Conflict('A sync run is already in progress.');
            }

            // A newer preview replaces every earlier one that was not confirmed.
            foreach ($this->entityManager->getRDBRepository(self::RUN)->forUpdate()->where(['kind' => 'preview', 'status' => 'previewed'])->find() as $old) {
                $old->set(['status' => 'stale']);
                $this->save($old);
            }

            $run = $this->entityManager->getNewEntity(self::RUN);
            $run->set([
                'name' => 'Preview ' . $this->now(), 'kind' => 'preview', 'status' => 'requested', 'mode' => $mode,
                'sourceName' => $source, 'sourceId' => $sourceId, 'snapshotAt' => $snapshotAt,
                'watermarkIn' => $mode === 'incremental' ? $this->checkpoint($sourceId) : null, 'requestedById' => $admin->getId(),
                'requestedByName' => $admin->getUserName(), 'requestedAt' => $this->now(), 'heartbeatAt' => $this->now(),
            ]);
            $this->save($run);
            $this->auditor($admin)->record(self::KIND_PREVIEW_REQUESTED, self::RUN, (string) $run->getId(), (string) $run->get('name'), null,
                json_encode(['mode' => $mode, 'source' => $source]) ?: '');

            return $this->describe($run);
        });
    }

    /** @return array<string, mixed> */
    public function confirm(User $admin, string $previewId, string $digest, array $resolutions = []): array
    {
        return $this->exclusively(function () use ($admin, $previewId, $digest, $resolutions): array {
            $this->interruptSilent();
            $preview = $this->run($previewId, true);

            if ($preview->get('kind') !== 'preview' || $preview->get('status') !== 'previewed') {
                throw new Conflict('That preview can no longer be confirmed. Run a new preview.');
            }

            if (!hash_equals((string) $preview->get('previewDigest'), $digest)) {
                throw new Conflict('The preview shown is not the preview held. Run a new preview.');
            }

            if ($this->entityManager->getRDBRepository(self::RUN)->where(['status' => self::ACTIVE])->findOne()) {
                throw new Conflict('A sync run is already in progress.');
            }

            $sourceId = $preview->get('sourceId') ?: null;

            if ($preview->get('mode') === 'incremental' && (string) $preview->get('watermarkIn') !== (string) $this->checkpoint($sourceId)) {
                throw new Conflict('The sync checkpoint moved after this preview. Run a new preview.');
            }

            $last = $this->lastApplied($sourceId);

            if ($last && $preview->get('snapshotAt') && $last->get('snapshotAt') && (string) $preview->get('snapshotAt') < (string) $last->get('snapshotAt')) {
                throw new Conflict('A newer extract of this source was applied after this preview. Run a new preview.');
            }

            $chosen = $this->cleanResolutions($resolutions, $this->decodeList($preview->get('conflicts')));
            $counts = $this->decode($preview->get('counts'));
            $counts['resolved_keep'] = count(array_filter($chosen, fn($c) => $c === 'keep'));
            $counts['resolved_use'] = count(array_filter($chosen, fn($c) => $c === 'use'));
            $planned = (int) ($counts['planned'] ?? 0) + count($chosen);
            $counts['planned'] = $planned;
            $apply = $this->entityManager->getNewEntity(self::RUN);
            $apply->set([
                'name' => 'Apply ' . $this->now(), 'kind' => 'apply', 'status' => 'confirmed', 'mode' => $preview->get('mode'),
                'sourceName' => $preview->get('sourceName'), 'previewRunId' => $preview->getId(),
                'snapshotDigest' => $preview->get('snapshotDigest'), 'previewDigest' => $preview->get('previewDigest'),
                'mappingVersion' => $preview->get('mappingVersion'), 'ownershipVersion' => $preview->get('ownershipVersion'),
                'sourceId' => $sourceId, 'snapshotAt' => $preview->get('snapshotAt'), 'resolutions' => json_encode($chosen) ?: '{}',
                'watermarkIn' => $preview->get('watermarkIn'), 'counts' => json_encode($counts) ?: '{}', 'reasons' => $preview->get('reasons'),
                'requestedById' => $preview->get('requestedById'), 'requestedByName' => $preview->get('requestedByName'),
                'requestedAt' => $preview->get('requestedAt'), 'confirmedById' => $admin->getId(),
                'confirmedByName' => $admin->getUserName(), 'confirmedAt' => $this->now(), 'heartbeatAt' => $this->now(),
            ]);
            $this->save($apply);
            $preview->set('status', 'used');
            $this->save($preview);
            // The audit is part of the same transaction: no confirmation without its record, no record without it.
            $this->auditor($admin)->record(self::KIND_CONFIRMED, self::RUN, (string) $apply->getId(), (string) $apply->get('name'), $planned,
                json_encode(['preview' => $preview->getId(), 'digest' => substr($digest, 0, 16),
                    'keep' => $counts['resolved_keep'], 'use' => $counts['resolved_use']]) ?: '');

            return $this->describe($apply);
        });
    }

    /**
     * What the administrator chose for conflicting records, as {"Entity:sfId": "keep"|"use"}. Only a record the preview
     * listed as a conflict can be chosen, and only one of the two choices; anything else refuses the confirmation.
     * There is no choice that applies to "all": each record is named.
     *
     * @param array<mixed> $given @param list<array<string, mixed>> $listed @return array<string, string>
     */
    private function cleanResolutions(array $given, array $listed): array
    {
        $keys = array_map(fn($c) => (string) ($c['key'] ?? ''), $listed);
        $out = [];

        foreach ($given as $key => $choice) {
            if (!is_string($key) || !in_array($key, $keys, true) || !in_array($choice, ['keep', 'use'], true)) {
                throw new BadRequest('A choice names a record that this preview does not list as a conflict, or is not Keep or Use.');
            }

            $out[$key] = $choice;
        }

        return $out;
    }

    /** @return array<string, mixed> */
    public function cancel(User $admin, string $runId): array
    {
        return $this->exclusively(function () use ($admin, $runId): array {
            $run = $this->run($runId, true);

            if (!in_array($run->get('status'), ['requested', 'previewed', 'confirmed'], true)) {
                throw new Conflict('That run has started or finished and cannot be cancelled.');
            }

            $run->set(['status' => 'cancelled', 'finishedAt' => $this->now()]);
            $this->save($run);
            $this->auditor($admin)->record(self::KIND_CANCELLED, self::RUN, (string) $run->getId(), (string) $run->get('name'), null, '');

            return $this->describe($run);
        });
    }

    // ---------------------------------------------------------------- processor actions

    /** @param list<array<string, mixed>> $sources */
    public function publishSources(array $sources): void
    {
        $this->exclusively(function () use ($sources): void {
            $seen = [];

            foreach (array_slice($sources, 0, self::SOURCE_LIMIT) as $item) {
                $name = is_array($item) ? (string) ($item['name'] ?? '') : '';

                if (!preg_match('/^[A-Za-z0-9._-]{1,120}$/', $name)) {
                    continue;
                }

                $source = $this->entityManager->getRDBRepository(self::SOURCE)->forUpdate()->where(['name' => $name])->findOne()
                    ?? $this->entityManager->getNewEntity(self::SOURCE);
                $source->set([
                    'name' => $name, 'kind' => 'synthetic', 'eligible' => (bool) ($item['eligible'] ?? false),
                    'reason' => substr((string) ($item['reason'] ?? ''), 0, 120), 'digest' => substr((string) ($item['digest'] ?? ''), 0, 64),
                    'sourceId' => $this->cleanId($item['sourceId'] ?? null), 'snapshotAt' => $this->cleanStamp($item['snapshotAt'] ?? null),
                    'counts' => json_encode($this->cleanCounts($item['counts'] ?? [])) ?: '{}', 'seenAt' => $this->now(),
                ]);
                $this->save($source);
                $seen[] = $name;
            }

            // A source the processor no longer lists is not offered (its row stays, ineligible).
            foreach ($this->entityManager->getRDBRepository(self::SOURCE)->forUpdate()->find() as $source) {
                if (!in_array($source->get('name'), $seen, true) && $source->get('eligible')) {
                    $source->set(['eligible' => false, 'reason' => 'not listed by the processor']);
                    $this->save($source);
                }
            }
        });
    }

    /** @return ?array<string, mixed> the next run to work on, or null */
    public function claim(User $processor, string $instance): ?array
    {
        if (!preg_match('/^[A-Za-z0-9._-]{1,64}$/', $instance)) {
            throw new BadRequest('The processor name is not valid.');
        }

        return $this->exclusively(function () use ($instance): ?array {
            $this->interruptSilent();

            $active = $this->entityManager->getRDBRepository(self::RUN)->where(['status' => ['running', 'applying']])->findOne();

            if ($active) {
                // The processor that holds the run asks again (it was restarted, or a reply was lost): it gets the same
                // run back, with no second "started" audit. Any other processor gets nothing while a run is active.
                if ((string) $active->get('claimedBy') !== $instance) {
                    return null;
                }

                $active->set('heartbeatAt', $this->now());
                $this->save($active);

                return $this->describe($active) + ['resumed' => true];
            }

            $run = $this->entityManager->getRDBRepository(self::RUN)->forUpdate()
                ->where(['status' => ['requested', 'confirmed']])->order('createdAt')->limit(0, 1)->findOne();

            if (!$run) {
                return null;
            }

            $apply = $run->get('kind') === 'apply';
            $counts = $this->decode($run->get('counts'));
            $run->set(['status' => $apply ? 'applying' : 'running', 'claimedBy' => $instance, 'startedAt' => $this->now(), 'heartbeatAt' => $this->now()]);
            $this->save($run);

            if ($apply) {
                // The audit before the first write: if it cannot be stored, the run does not start.
                $admin = $this->actorOf($run);
                $this->auditor($admin)->record(self::KIND_APPLY_STARTED, self::RUN, (string) $run->getId(), (string) $run->get('name'),
                    (int) ($counts['planned'] ?? 0), json_encode(['preview' => $run->get('previewRunId'), 'by' => $instance]) ?: '');
            }

            return $this->describe($run);
        });
    }

    private function owned(string $runId, string $instance, array $statuses): Entity
    {
        $run = $this->run($runId, true);

        if ((string) $run->get('claimedBy') !== $instance || !in_array($run->get('status'), $statuses, true)) {
            throw new Conflict('That run is not held by this processor in the state expected.');
        }

        return $run;
    }

    /** @param list<string> $statuses */
    private function endedBy(Entity $run, string $instance, array $statuses): bool
    {
        return (string) $run->get('claimedBy') === $instance && in_array($run->get('status'), $statuses, true);
    }

    /** @param array<string, mixed> $result @return array<string, mixed> */
    public function previewResult(string $runId, string $instance, array $result): array
    {
        return $this->exclusively(function () use ($runId, $instance, $result): array {
            $current = $this->run($runId, true);

            if ($this->endedBy($current, $instance, ['previewed', 'failed'])) {
                return $this->describe($current);     // the same result sent again (a reply was lost)
            }

            $run = $this->owned($runId, $instance, ['running']);
            $failed = (string) ($result['errorCode'] ?? '');

            $digest = (string) ($result['previewDigest'] ?? '');
            $snapshot = (string) ($result['snapshotDigest'] ?? '');

            if ($failed === '' && (!preg_match('/^[0-9a-f]{64}$/', $digest) || !preg_match('/^[0-9a-f]{64}$/', $snapshot))) {
                throw new BadRequest('The digests are not valid.');
            }

            // The extract the worker read must be the one that was requested: the same source identity and the same extract
            // time. If the source was replaced in between (even by an older extract of the same source) the run ends here.
            if ($failed === '' && (
                ($this->cleanId($result['sourceId'] ?? null) ?? '') !== (string) ($run->get('sourceId') ?? '')
                || ($this->cleanStamp($result['snapshotAt'] ?? null) ?? '') !== (string) ($run->get('snapshotAt') ?? '')
            )) {
                $failed = 'source_changed';
            }

            if ($failed !== '') {
                $run->set(['status' => 'failed', 'errorCode' => substr($failed, 0, 60), 'finishedAt' => $this->now()]);
                $this->save($run);
                $actor = $this->actorOf($run);
                $this->auditor($actor)->record(self::KIND_FAILED, self::RUN, (string) $run->getId(), (string) $run->get('name'), null,
                    json_encode(['error' => $run->get('errorCode')]) ?: '');

                return $this->describe($run);
            }

            $counts = $this->cleanCounts($result['counts'] ?? []);
            $reasons = $this->cleanCounts($result['reasons'] ?? []);
            $conflicts = $this->cleanConflicts($result['conflicts'] ?? []);
            $run->set([
                'conflicts' => json_encode($conflicts) ?: '[]',
                'status' => 'previewed', 'previewDigest' => $digest, 'snapshotDigest' => $snapshot,
                'mappingVersion' => (int) ($result['mappingVersion'] ?? 0), 'ownershipVersion' => (int) ($result['ownershipVersion'] ?? 0),
                'counts' => json_encode($counts) ?: '{}', 'reasons' => json_encode($reasons) ?: '{}', 'finishedAt' => $this->now(),
            ]);
            $this->save($run);
            $actor = $this->actorOf($run);
            $this->auditor($actor)->record(self::KIND_PREVIEW_READY, self::RUN, (string) $run->getId(), (string) $run->get('name'),
                (int) ($counts['planned'] ?? 0), json_encode(['digest' => substr($digest, 0, 16)]) ?: '');

            return $this->describe($run);
        });
    }

    /**
     * The conflicts a preview lists for the administrator: the record, and the NAMES of the fields that differ on both
     * sides. No value, from either side, ever reaches the run record or the page.
     *
     * @param mixed $listed @return list<array<string, mixed>>
     */
    private function cleanConflicts(mixed $listed): array
    {
        $out = [];

        foreach (is_array($listed) ? $listed : [] as $item) {
            if (!is_array($item) || count($out) >= self::CONFLICT_LIMIT) {
                continue;
            }

            $key = (string) ($item['key'] ?? '');
            $entity = (string) ($item['entity'] ?? '');
            $fields = array_values(array_filter((array) ($item['fields'] ?? []), fn($f) => is_string($f) && preg_match('/^[A-Za-z][A-Za-z0-9]{0,40}$/', $f)));

            if (!preg_match('/^(Account|Contact):[A-Za-z0-9]{15,18}$/', $key) || !str_starts_with($key, $entity . ':') || $fields === []
                || !preg_match('/^[A-Za-z0-9]{1,24}$/', (string) ($item['recordId'] ?? ''))) {
                continue;
            }

            $out[] = ['key' => $key, 'entity' => $entity, 'recordId' => (string) $item['recordId'], 'fields' => array_slice($fields, 0, 20)];
        }

        return $out;
    }

    public function heartbeat(string $runId, string $instance): void
    {
        $this->exclusively(function () use ($runId, $instance): void {
            $run = $this->owned($runId, $instance, ['running', 'applying']);
            $run->set('heartbeatAt', $this->now());
            $this->save($run);
        });
    }

    /**
     * The end of an apply. What is stored comes from the server's own tally of the items it handled (applyItem), the
     * plan size fixed at the preview, and what the engine held back before sending; the engine's own claim of success
     * is never used. "Completed" needs every planned item applied and nothing refused, failed, changed or held back.
     *
     * @param array<string, mixed> $result
     * @return array<string, mixed>
     */
    public function finish(string $runId, string $instance, array $result): array
    {
        return $this->exclusively(function () use ($runId, $instance, $result): array {
            $current = $this->run($runId, true);

            if ($this->endedBy($current, $instance, ['completed', 'partial', 'failed'])) {
                return $this->describe($current);     // the same finish asked again (a reply was lost)
            }

            $run = $this->owned($runId, $instance, ['applying']);
            $counts = $this->decode($run->get('counts'));
            $tally = $this->decode($run->get('tally'));
            $held = $this->cleanCounts($result['held'] ?? []);
            $error = substr((string) ($result['errorCode'] ?? ''), 0, 60);
            $planned = (int) ($counts['planned'] ?? 0);
            $applied = (int) ($tally['created'] ?? 0) + (int) ($tally['updated'] ?? 0) + (int) ($tally['rebased'] ?? 0);
            $bad = (int) ($tally['changed'] ?? 0) + (int) ($tally['refused'] ?? 0) + (int) ($tally['failed'] ?? 0) + array_sum($held);

            if ($error === '' && $bad === 0 && $applied === $planned) {
                $outcome = 'completed';
            } elseif ($applied > 0) {
                $outcome = 'partial';
            } else {
                $outcome = 'failed';
            }

            if ($error === '' && $outcome !== 'completed') {
                $error = $bad > 0 ? 'items_not_applied' : ($applied < $planned ? 'items_missing' : 'items_unplanned');
            }

            $watermark = $outcome === 'completed' ? substr((string) ($result['watermarkOut'] ?? ''), 0, 32) : '';
            $tally['applied'] = $applied;
            $tally['held_by_engine'] = array_sum($held);
            $run->set(['status' => $outcome, 'tally' => json_encode($tally) ?: '{}', 'errorCode' => $error ?: null,
                'watermarkOut' => $watermark ?: null, 'finishedAt' => $this->now()]);
            $this->save($run);
            $kind = ['completed' => self::KIND_COMPLETED, 'partial' => self::KIND_PARTIAL, 'failed' => self::KIND_FAILED][$outcome];
            $actor = $this->actorOf($run);
            $this->auditor($actor)->record($kind, self::RUN, (string) $run->getId(), (string) $run->get('name'), $applied,
                substr(json_encode(['planned' => $planned, 'tally' => $tally, 'error' => $error ?: null, 'watermark' => $watermark ?: null]) ?: '', 0, self::TEXT_LIMIT));

            return $this->describe($run);
        });
    }

    // ---------------------------------------------------------------- the guarded write of one record

    /** @return array<string, mixed> the declared ownership of the entity's fields */
    private function ownership(string $entityType): array
    {
        $table = $this->metadata->get(['app', 'syncOwnership', 'entities', $entityType]);

        if (!is_array($table)) {
            throw new BadRequest('That record type is not part of the sync.');
        }

        return $table;
    }

    /** One value as the sync compares it: blank is blank, a list is order-insensitive, a number equals its text. */
    public static function same(mixed $a, mixed $b): bool
    {
        $norm = static function (mixed $v): mixed {
            if ($v === '' || $v === [] || $v === null) {
                return null;
            }

            if (is_array($v)) {
                $v = array_values($v);
                sort($v);

                return json_encode($v);
            }

            return is_string($v) ? trim($v) : (is_bool($v) ? ($v ? '1' : '0') : (is_numeric($v) ? (string) $v : $v));
        };

        return $norm($a) === $norm($b);
    }

    /** @return list<string> */
    private function listOf(mixed $value): array
    {
        return is_array($value) ? array_values(array_filter($value, 'is_string')) : [];
    }

    private function bump(string $runId, string $key): void
    {
        $run = $this->run($runId, true);
        $tally = $this->decode($run->get('tally'));
        $tally[$key] = (int) ($tally[$key] ?? 0) + 1;
        $run->set(['tally' => json_encode($tally) ?: '{}', 'heartbeatAt' => $this->now()]);
        $this->save($run);
    }

    private function lookup(string $type, string $sfId, bool $deleted): ?Entity
    {
        $repository = $this->entityManager->getRDBRepository($type);

        if (!$deleted) {
            return $repository->forUpdate()->where(['sfId' => $sfId])->findOne();
        }

        $query = SelectBuilder::create()->from($type)->withDeleted()->where(['sfId' => $sfId, 'deleted' => true])->build();

        return $repository->clone($query)->findOne();
    }

    /** @return list<string> the Salesforce ids of firms or contacts that were deleted here (never recreated by a sync) */
    public function deletedSfIds(string $type): array
    {
        $this->ownership($type);
        $query = SelectBuilder::create()->from($type)->withDeleted()->select(['id', 'sfId'])
            ->where(['deleted' => true, 'sfId!=' => null])->build();
        $out = [];

        foreach ($this->entityManager->getRDBRepository($type)->clone($query)->sth()->find() as $row) {
            $out[] = (string) $row->get('sfId');
        }

        return $out;
    }

    /**
     * Creates, or updates, one firm or contact for the run that is applying. Three operations:
     * - create: the record does not exist; fields on the Salesforce-owned and create-only lists are set;
     * - update: only Salesforce-owned fields, and each one it replaces must still hold the value the engine saw
     *   (expect covers every field of set), checked under a row lock;
     * - rebase: nothing changes but the stored baseline (the CRM already holds the Salesforce value).
     * The baseline written is stamped with this run, so the same item sent twice (a lost reply) is recognised and not
     * counted twice. The record is saved through the normal save (identity rules and audit run) after the platform's own
     * field validation. Every outcome is tallied on the run row, in the same transaction as the write it describes.
     *
     * @param array<string, mixed> $item
     * @return array<string, mixed>
     */
    public function applyItem(string $runId, string $instance, array $item): array
    {
        $run = $this->run($runId);

        if ((string) $run->get('claimedBy') !== $instance || $run->get('status') !== 'applying') {
            throw new Conflict('That run is not applying here.');
        }

        $type = (string) ($item['entity'] ?? '');
        $op = (string) ($item['op'] ?? '');
        $ownership = $this->ownership($type);
        $set = is_array($item['set'] ?? null) ? $item['set'] : [];
        $expect = is_array($item['expect'] ?? null) ? $item['expect'] : [];
        $sfId = (string) ($item['sfId'] ?? '');
        $recordId = (string) ($item['id'] ?? '');

        if (!preg_match('/^[A-Za-z0-9]{15,18}$/', $sfId) || !in_array($op, ['create', 'update', 'rebase'], true)) {
            throw new BadRequest('The item is not valid.');
        }

        $owned = $this->listOf($ownership['salesforce'] ?? []);
        $allowed = $op === 'create' ? array_merge($owned, $this->listOf($ownership['createOnly'] ?? [])) : $owned;

        foreach (array_keys($set) as $field) {
            if (!in_array($field, $allowed, true)) {
                $this->exclusively(fn() => $this->bump($runId, 'refused'));

                return ['result' => 'refused', 'reason' => 'field_not_allowed'];
            }
        }

        if ($op !== 'create' && ($op === 'update' ? $set === [] : $set !== [])) {
            throw new BadRequest('The item is not valid.');
        }

        $resolution = (string) ($item['resolution'] ?? '');

        if ($resolution !== '' && ($op === 'create' || ($this->decode($run->get('resolutions'))[$type . ':' . $sfId] ?? null) !== $resolution)) {
            // A record whose conflict was not chosen in the confirmation of this very run is never written as a resolution.
            $this->exclusively(fn() => $this->bump($runId, 'refused'));

            return ['result' => 'refused', 'reason' => 'resolution_not_confirmed'];
        }

        $stamp = $this->stamp($item['base'] ?? [], (int) ($item['mapping'] ?? 0), $owned, $sfId, $runId, $run->get('sourceId') ?: null);

        try {
            $outcome = $this->exclusively(function () use ($type, $op, $set, $expect, $sfId, $recordId, $stamp, $owned, $runId, $instance): array {
                $this->owned($runId, $instance, ['applying']);
                $existing = $this->lookup($type, $sfId, false);

                if ($op === 'create') {
                    if ($existing) {
                        return $this->stampedBy($existing, $runId) ? ['result' => 'already', 'id' => $existing->getId()]
                            : $this->tally($runId, ['result' => 'changed', 'reason' => 'record_appeared'], 'changed');
                    }

                    if ($this->lookup($type, $sfId, true)) {
                        return $this->tally($runId, ['result' => 'refused', 'reason' => 'deleted_here'], 'refused');
                    }

                    $entity = $this->entityManager->getNewEntity($type);
                    $entity->set($set);
                    $entity->set(['sfId' => $sfId, 'sfSyncBase' => $stamp]);
                } else {
                    if (!$existing || ($recordId !== '' && (string) $existing->getId() !== $recordId)) {
                        return $this->tally($runId, ['result' => 'changed', 'reason' => 'record_gone_or_replaced'], 'changed');
                    }

                    if ($this->stampedBy($existing, $runId)) {
                        return ['result' => 'already', 'id' => $existing->getId()];
                    }

                    foreach (array_keys($set) as $field) {
                        if (!array_key_exists($field, $expect)) {
                            return $this->tally($runId, ['result' => 'refused', 'reason' => 'expect_missing'], 'refused');
                        }
                    }

                    foreach ($expect as $field => $value) {
                        if (!in_array($field, $owned, true) || !self::same($existing->get($field), $value)) {
                            return $this->tally($runId, ['result' => 'changed', 'reason' => 'changed_after_preview'], 'changed');
                        }
                    }

                    $entity = $existing;
                    $entity->set($set);
                    $entity->set('sfSyncBase', $this->mergeStamp((string) $existing->get('sfSyncBase'), $stamp));
                }

                $this->validate($entity, $set);
                $this->entityManager->saveEntity($entity, [self::WRITE_OPTION => true]);
                $key = ['create' => 'created', 'update' => 'updated', 'rebase' => 'rebased'][$op];

                return $this->tally($runId, ['result' => 'applied', 'id' => $entity->getId()], $key);
            });

            return $outcome;
        } catch (Forbidden | BadRequest $e) {
            // A rule (a retired firm takes no new contact, a loop, a value the field refuses) stops this record, not the run.
            $this->exclusively(fn() => $this->bump($runId, 'refused'));

            return ['result' => 'refused', 'reason' => $e instanceof Forbidden ? 'rule' : 'invalid', 'status' => $e instanceof Forbidden ? 403 : 400];
        } catch (Conflict) {
            $this->exclusively(fn() => $this->bump($runId, 'changed'));

            return ['result' => 'changed', 'reason' => 'in_progress_elsewhere'];
        } catch (Throwable $e) {
            // Class name only: a message could carry a value.
            error_log('Salesforce Sync: a record write failed (' . get_class($e) . ').');

            try {
                $this->exclusively(fn() => $this->bump($runId, 'failed'));
            } catch (Throwable) {
                // the tally then falls short and the run cannot complete
            }

            return ['result' => 'failed', 'reason' => 'write_failed'];
        }
    }

    /** @param array<string, mixed> $outcome @return array<string, mixed> */
    private function tally(string $runId, array $outcome, string $key): array
    {
        $this->bump($runId, $key);

        return $outcome;
    }

    private function validate(Entity $entity, array $set): void
    {
        $data = new stdClass();

        foreach ($set as $field => $value) {
            $data->{$field} = $value;
        }

        $this->validation->process($entity, $data);
    }

    private function stampedBy(Entity $entity, string $runId): bool
    {
        $stamp = json_decode((string) $entity->get('sfSyncBase'), true);

        return is_array($stamp) && ($stamp['run'] ?? null) === $runId;
    }

    /**
     * The baseline written with the record: for each Salesforce-owned field, a short hash of the imported value, keyed
     * by the record's Salesforce id and the field. The engine computes the hashes from the snapshot; no value is kept.
     */
    private function stamp(mixed $base, int $mapping, array $fields, string $sfId, string $runId, ?string $source): string
    {
        $out = [];

        foreach (is_array($base) ? $base : [] as $field => $hash) {
            if (in_array($field, $fields, true) && is_string($hash) && preg_match('/^[0-9a-f]{16}$/', $hash)) {
                $out[$field] = $hash;
            }
        }

        return json_encode(['v' => 1, 'mapping' => $mapping, 'run' => $runId, 's' => $source, 'f' => $out]) ?: '';
    }

    private function mergeStamp(string $current, string $new): string
    {
        $old = json_decode($current, true);
        $add = json_decode($new, true);

        if (!is_array($add)) {
            return $current;
        }

        $same = is_array($old) && ($old['mapping'] ?? null) === ($add['mapping'] ?? null) && ($old['s'] ?? null) === ($add['s'] ?? null);
        $merged = $same ? ($old['f'] ?? []) : [];

        return json_encode(['v' => 1, 'mapping' => $add['mapping'] ?? 0, 'run' => $add['run'] ?? '', 's' => $add['s'] ?? null,
            'f' => array_merge($merged, $add['f'] ?? [])]) ?: '';
    }
}
