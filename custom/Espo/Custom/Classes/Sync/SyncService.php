<?php

namespace Espo\Custom\Classes\Sync;

use Espo\Core\Exceptions\BadRequest;
use Espo\Core\Exceptions\Conflict;
use Espo\Core\Exceptions\Forbidden;
use Espo\Core\Utils\Json;
use Espo\Core\Utils\Metadata;
use Espo\Custom\Classes\Audit\BusinessAuditor;
use Espo\Entities\User;
use Espo\ORM\Entity;
use Espo\ORM\EntityManager;
use Throwable;

/**
 * CRM-SYNC-001: the server side of the manual Salesforce Sync. It holds the run records, the rules for moving a run
 * from one state to the next, the audit, and the one guarded write the sync engine uses for each record. The engine
 * itself (the comparison of a sealed snapshot with the CRM, the preview and the apply) is a command-line program on
 * the host (sync/, scripts/sync.sh); this class never reads Salesforce data and never contacts Salesforce.
 *
 * Rules held here, whatever the caller:
 * - only an administrator starts a preview, confirms an apply or cancels (server-side check, in the API action);
 * - only the sync processor (an API account with the import role) claims runs, reports and writes records;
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

    /** Seconds without a report after which a running run is interrupted; and the processor is taken as stopped. */
    public const SILENCE_SECONDS = 600;
    public const PROCESSOR_SECONDS = 90;
    private const LOCK = 'erm-salesforce-sync';
    private const TEXT_LIMIT = 3900;

    public function __construct(
        private EntityManager $entityManager,
        private Metadata $metadata,
    ) {}

    // ---------------------------------------------------------------- the one-run-at-a-time lock

    /** @template T @param callable():T $work @return T */
    private function exclusively(callable $work): mixed
    {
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
            'errorCode' => $run->get('errorCode'), 'requestedByName' => $run->get('requestedByName'),
            'requestedAt' => $run->get('requestedAt'), 'confirmedByName' => $run->get('confirmedByName'),
            'confirmedAt' => $run->get('confirmedAt'), 'startedAt' => $run->get('startedAt'), 'finishedAt' => $run->get('finishedAt'),
        ];
    }

    public function checkpoint(): ?string
    {
        $run = $this->entityManager->getRDBRepository(self::RUN)
            ->where(['kind' => 'apply', 'status' => 'completed'])->order('finishedAt', 'DESC')->limit(0, 1)->findOne();

        return $run ? ($run->get('watermarkOut') ?: null) : null;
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
                'The sync processor stopped reporting; the run is interrupted and was not completed.',
                $this->actorOf($run)
            );
        }
    }

    private function actorOf(Entity $run): User
    {
        $id = $run->get('confirmedById') ?: $run->get('requestedById');
        $user = $id ? $this->entityManager->getEntityById('User', (string) $id) : null;

        if (!$user instanceof User) {
            throw new Forbidden('The administrator who started this run no longer exists.');
        }

        return $user;
    }

    // ---------------------------------------------------------------- administrator actions

    /** @return array<string, mixed> */
    public function state(): array
    {
        $this->exclusively(fn() => $this->interruptSilent());
        $sources = [];

        foreach ($this->entityManager->getRDBRepository(self::SOURCE)->order('name')->find() as $source) {
            $sources[] = ['name' => $source->get('name'), 'kind' => $source->get('kind'), 'eligible' => (bool) $source->get('eligible'),
                'reason' => $source->get('reason'), 'digest' => $source->get('digest'), 'counts' => $this->decode($source->get('counts'))];
        }

        $runs = [];

        foreach ($this->entityManager->getRDBRepository(self::RUN)->order('createdAt', 'DESC')->limit(0, 30)->find() as $run) {
            $runs[] = $this->describe($run);
        }

        return ['sources' => $sources, 'runs' => $runs, 'checkpoint' => $this->checkpoint(), 'processorAlive' => $this->processorAlive(),
            'modes' => self::MODES];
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
                'sourceName' => $source, 'watermarkIn' => $this->checkpoint(), 'requestedById' => $admin->getId(),
                'requestedByName' => $admin->getUserName(), 'requestedAt' => $this->now(), 'heartbeatAt' => $this->now(),
            ]);
            $this->save($run);
            $this->auditor($admin)->record(self::KIND_PREVIEW_REQUESTED, self::RUN, (string) $run->getId(), (string) $run->get('name'), null,
                json_encode(['mode' => $mode, 'source' => $source]) ?: '');

            return $this->describe($run);
        });
    }

    /** @return array<string, mixed> */
    public function confirm(User $admin, string $previewId, string $digest): array
    {
        return $this->exclusively(function () use ($admin, $previewId, $digest): array {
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

            if ((string) $preview->get('watermarkIn') !== (string) $this->checkpoint()) {
                $preview->set('status', 'stale');
                $this->save($preview);
                throw new Conflict('The sync checkpoint moved after this preview. Run a new preview.');
            }

            $counts = $this->decode($preview->get('counts'));
            $planned = (int) ($counts['planned'] ?? 0);
            $apply = $this->entityManager->getNewEntity(self::RUN);
            $apply->set([
                'name' => 'Apply ' . $this->now(), 'kind' => 'apply', 'status' => 'confirmed', 'mode' => $preview->get('mode'),
                'sourceName' => $preview->get('sourceName'), 'previewRunId' => $preview->getId(),
                'snapshotDigest' => $preview->get('snapshotDigest'), 'previewDigest' => $preview->get('previewDigest'),
                'mappingVersion' => $preview->get('mappingVersion'), 'ownershipVersion' => $preview->get('ownershipVersion'),
                'watermarkIn' => $preview->get('watermarkIn'), 'counts' => $preview->get('counts'), 'reasons' => $preview->get('reasons'),
                'requestedById' => $preview->get('requestedById'), 'requestedByName' => $preview->get('requestedByName'),
                'requestedAt' => $preview->get('requestedAt'), 'confirmedById' => $admin->getId(),
                'confirmedByName' => $admin->getUserName(), 'confirmedAt' => $this->now(), 'heartbeatAt' => $this->now(),
            ]);
            $this->save($apply);
            $preview->set('status', 'used');
            $this->save($preview);
            // The audit is part of the same transaction: no confirmation without its record, no record without it.
            $this->auditor($admin)->record(self::KIND_CONFIRMED, self::RUN, (string) $apply->getId(), (string) $apply->get('name'), $planned,
                json_encode(['preview' => $preview->getId(), 'digest' => substr($digest, 0, 16)]) ?: '');

            return $this->describe($apply);
        });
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

            foreach (array_slice($sources, 0, 50) as $item) {
                $name = is_array($item) ? (string) ($item['name'] ?? '') : '';

                if (!preg_match('/^[A-Za-z0-9._-]{1,120}$/', $name)) {
                    continue;
                }

                $source = $this->entityManager->getRDBRepository(self::SOURCE)->forUpdate()->where(['name' => $name])->findOne()
                    ?? $this->entityManager->getNewEntity(self::SOURCE);
                $source->set([
                    'name' => $name, 'kind' => 'synthetic', 'eligible' => (bool) ($item['eligible'] ?? false),
                    'reason' => substr((string) ($item['reason'] ?? ''), 0, 120), 'digest' => substr((string) ($item['digest'] ?? ''), 0, 64),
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

            if ($this->entityManager->getRDBRepository(self::RUN)->where(['status' => ['running', 'applying']])->findOne()) {
                return null;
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
                    (int) ($counts['planned'] ?? 0), json_encode(['preview' => $run->get('previewRunId'), 'by' => $instance]) ?: '', $admin);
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

    /** @param array<string, mixed> $result @return array<string, mixed> */
    public function previewResult(string $runId, string $instance, array $result): array
    {
        return $this->exclusively(function () use ($runId, $instance, $result): array {
            $run = $this->owned($runId, $instance, ['running']);
            $failed = (string) ($result['errorCode'] ?? '');

            if ($failed !== '') {
                $run->set(['status' => 'failed', 'errorCode' => substr($failed, 0, 60), 'finishedAt' => $this->now()]);
                $this->save($run);
                $actor = $this->actorOf($run);
                $this->auditor($actor)->record(self::KIND_FAILED, self::RUN, (string) $run->getId(), (string) $run->get('name'), null,
                    json_encode(['error' => $run->get('errorCode')]) ?: '', $actor);

                return $this->describe($run);
            }

            $digest = (string) ($result['previewDigest'] ?? '');
            $snapshot = (string) ($result['snapshotDigest'] ?? '');

            if (!preg_match('/^[0-9a-f]{64}$/', $digest) || !preg_match('/^[0-9a-f]{64}$/', $snapshot)) {
                throw new BadRequest('The digests are not valid.');
            }

            $counts = $this->cleanCounts($result['counts'] ?? []);
            $reasons = $this->cleanCounts($result['reasons'] ?? []);
            $run->set([
                'status' => 'previewed', 'previewDigest' => $digest, 'snapshotDigest' => $snapshot,
                'mappingVersion' => (int) ($result['mappingVersion'] ?? 0), 'ownershipVersion' => (int) ($result['ownershipVersion'] ?? 0),
                'counts' => json_encode($counts) ?: '{}', 'reasons' => json_encode($reasons) ?: '{}', 'finishedAt' => $this->now(),
            ]);
            $this->save($run);
            $actor = $this->actorOf($run);
            $this->auditor($actor)->record(self::KIND_PREVIEW_READY, self::RUN, (string) $run->getId(), (string) $run->get('name'),
                (int) ($counts['planned'] ?? 0), json_encode(['digest' => substr($digest, 0, 16)]) ?: '', $actor);

            return $this->describe($run);
        });
    }

    public function heartbeat(string $runId, string $instance, mixed $counts): void
    {
        $this->exclusively(function () use ($runId, $instance, $counts): void {
            $run = $this->owned($runId, $instance, ['running', 'applying']);
            $run->set(['heartbeatAt' => $this->now(), 'counts' => json_encode($this->cleanCounts($counts) + $this->decode($run->get('counts'))) ?: '{}']);
            $this->save($run);
        });
    }

    /** @param array<string, mixed> $result @return array<string, mixed> */
    public function finish(string $runId, string $instance, string $outcome, array $result): array
    {
        if (!in_array($outcome, ['completed', 'partial', 'failed'], true)) {
            throw new BadRequest('The outcome must be completed, partial or failed.');
        }

        return $this->exclusively(function () use ($runId, $instance, $outcome, $result): array {
            $run = $this->owned($runId, $instance, ['applying']);
            $counts = $this->cleanCounts($result['counts'] ?? []);
            $error = substr((string) ($result['errorCode'] ?? ''), 0, 60);
            $planned = (int) ($counts['planned'] ?? -1);
            $clean = ($counts['changed_after_preview'] ?? 0) === 0 && ($counts['refused'] ?? 0) === 0 && ($counts['failed'] ?? 0) === 0
                && $planned === (int) ($counts['applied'] ?? 0) + (int) ($counts['unchanged'] ?? 0);

            // "Completed" is stored only when the counts say everything planned was done; anything else is not.
            if ($outcome === 'completed' && !$clean) {
                $outcome = 'failed';
                $error = 'counts_inconsistent';
            }

            if ($outcome === 'partial' && $clean) {
                $outcome = 'completed';
            }

            $watermark = $outcome === 'completed' ? substr((string) ($result['watermarkOut'] ?? ''), 0, 32) : null;
            $run->set(['status' => $outcome, 'counts' => json_encode($counts) ?: '{}', 'errorCode' => $error ?: null,
                'watermarkOut' => $watermark ?: null, 'finishedAt' => $this->now()]);
            $this->save($run);
            $kind = ['completed' => self::KIND_COMPLETED, 'partial' => self::KIND_PARTIAL, 'failed' => self::KIND_FAILED][$outcome];
            $actor = $this->actorOf($run);
            $this->auditor($actor)->record($kind, self::RUN, (string) $run->getId(), (string) $run->get('name'), (int) ($counts['applied'] ?? 0),
                substr(json_encode(['counts' => $counts, 'error' => $error ?: null, 'watermark' => $watermark]) ?: '', 0, self::TEXT_LIMIT), $actor);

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

    private static function same(mixed $a, mixed $b): bool
    {
        $norm = static function (mixed $v): mixed {
            if ($v === '' || $v === [] || $v === null) {
                return null;
            }

            return is_array($v) ? json_encode($v) : (is_numeric($v) && !is_string($v) ? (string) $v : $v);
        };

        return $norm($a) === $norm($b);
    }

    /**
     * Creates, or updates, one firm or contact for the run that is applying. An update changes only fields on the
     * Salesforce-owned list, and only if each field it replaces still holds the value the engine saw ("expect"); the
     * row is locked while that is checked. Returns the outcome as data: applied, exists, changed or refused.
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
        $base = is_array($item['base'] ?? null) ? $item['base'] : [];
        $sfId = (string) ($item['sfId'] ?? '');

        if (!preg_match('/^[A-Za-z0-9]{15,18}$/', $sfId) || !in_array($op, ['create', 'update'], true)) {
            throw new BadRequest('The item is not valid.');
        }

        $allowed = array_merge($ownership['salesforce'] ?? [], $op === 'create' ? ($ownership['createOnly'] ?? []) : []);

        foreach (array_keys($set) as $field) {
            if (!in_array($field, $allowed, true)) {
                return ['result' => 'refused', 'reason' => 'field_not_allowed'];
            }
        }

        $stamp = $this->stamp($base, (int) ($item['mapping'] ?? 0), $ownership['salesforce'] ?? []);

        try {
            return $this->entityManager->getTransactionManager()->run(function () use ($type, $op, $item, $set, $expect, $sfId, $stamp, $ownership): array {
                $repository = $this->entityManager->getRDBRepository($type);
                $existing = $repository->forUpdate()->where(['sfId' => $sfId])->findOne();

                if ($op === 'create') {
                    if ($existing) {
                        return ['result' => 'exists', 'id' => $existing->getId()];
                    }

                    $entity = $this->entityManager->getNewEntity($type);
                    $entity->set($set);
                    $entity->set(['sfId' => $sfId, 'sfSyncBase' => $stamp]);
                } else {
                    $id = (string) ($item['id'] ?? '');

                    if (!$existing || (string) $existing->getId() !== $id) {
                        return ['result' => 'changed', 'reason' => 'record_gone_or_replaced'];
                    }

                    foreach ($expect as $field => $value) {
                        if (!in_array($field, $ownership['salesforce'] ?? [], true) || !self::same($existing->get($field), $value)) {
                            return ['result' => 'changed', 'reason' => 'changed_after_preview'];
                        }
                    }

                    $entity = $existing;
                    $entity->set($set);
                    $entity->set(['sfSyncBase' => $this->mergeStamp((string) $existing->get('sfSyncBase'), $stamp)]);
                }

                $this->entityManager->saveEntity($entity, [self::WRITE_OPTION => true]);

                return ['result' => 'applied', 'id' => $entity->getId()];
            });
        } catch (Forbidden | BadRequest $e) {
            // The identity rules (a retired firm takes no new contact, a loop, a duplicate) refuse a record, not the run.
            return ['result' => 'refused', 'reason' => 'rule', 'status' => $e instanceof Forbidden ? 403 : 400];
        } catch (Conflict) {
            return ['result' => 'changed', 'reason' => 'in_progress_elsewhere'];
        } catch (Throwable $e) {
            $this->logFailure($e);

            return ['result' => 'failed', 'reason' => 'write_failed'];
        }
    }

    private function logFailure(Throwable $e): void
    {
        // Class name only: a message could carry a value.
        error_log('Salesforce Sync: a record write failed (' . get_class($e) . ').');
    }

    /** The baseline written with the record: the hash of each Salesforce-owned field's imported value. */
    private function stamp(array $base, int $mapping, array $fields): string
    {
        $out = [];

        foreach ($base as $field => $hash) {
            if (in_array($field, $fields, true) && is_string($hash) && preg_match('/^[0-9a-f]{16}$/', $hash)) {
                $out[$field] = $hash;
            }
        }

        return json_encode(['v' => 1, 'mapping' => $mapping, 'f' => $out]) ?: '';
    }

    private function mergeStamp(string $current, string $new): string
    {
        $old = json_decode($current, true);
        $add = json_decode($new, true);

        if (!is_array($add)) {
            return $current;
        }

        $merged = is_array($old) && ($old['mapping'] ?? null) === ($add['mapping'] ?? null) ? ($old['f'] ?? []) : [];

        return json_encode(['v' => 1, 'mapping' => $add['mapping'] ?? 0, 'f' => array_merge($merged, $add['f'] ?? [])]) ?: '';
    }
}
