<?php
/**
 * CRM-SYNC-001 test harness: runs the real SyncService, the real protection hooks, the real identity guard and the real
 * business auditor on the fake persistence layer (identity_fake.php + sync_fake.php). It prints one line per property:
 * <name>=<value>. Properties are the rules of the run's state machine, which are hard to provoke live: a confirmation or an
 * apply start that cannot be audited, an interruption, an inconsistent finish, a retried item, a stale preview.
 *
 * Usage: php sync_harness.php <reference dir> <path to custom/Espo/Custom>
 */

namespace {
    use CrmTest\FakeEntity;
    use CrmTest\FakeValidation;
    use CrmTest\SyncMetadata;
    use CrmTest\SyncUnderTest;
    use CrmTest\SyncPlatform;
    use Espo\Custom\Classes\Sync\SyncService as S;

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
    require __DIR__ . '/sync_fake.php';

    const SF_A = '001AAAAAAAAAAAAAAA';
    const SF_B = '001BBBBBBBBBBBBBBB';
    const SF_C = '003CCCCCCCCCCCCCCC';
    const DIGEST = 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa';
    const SNAP = 'bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb';

    function world(): array
    {
        global $root;
        $p = new SyncPlatform($root, true);
        $svc = new SyncUnderTest($p, new SyncMetadata($root), FakeValidation::make(), fn(callable $work) => $work());
        $svc->admin = $p->userForTest();
        $now = gmdate('Y-m-d H:i:s');
        $p->rows['SyncSource']['seed-1'] = ['id' => 'seed-1', 'name' => 'good.run-1', 'eligible' => true, 'seenAt' => $now, 'sourceId' => 'SRC-A', 'snapshotAt' => '2026-11-01 00:00:00'];
        $p->rows['SyncSource']['seed-3'] = ['id' => 'seed-3', 'name' => 'plain.run-1', 'eligible' => true, 'seenAt' => $now];
        $p->rows['SyncSource']['seed-4'] = ['id' => 'seed-4', 'name' => 'old.run-1', 'eligible' => true, 'seenAt' => $now, 'sourceId' => 'SRC-A', 'snapshotAt' => '2026-10-01 00:00:00'];
        $p->rows['SyncSource']['seed-5'] = ['id' => 'seed-5', 'name' => 'other.run-1', 'eligible' => true, 'seenAt' => $now, 'sourceId' => 'SRC-B', 'snapshotAt' => '2026-11-02 00:00:00'];
        $p->rows['SyncSource']['seed-2'] = ['id' => 'seed-2', 'name' => 'bad.run-1', 'eligible' => false, 'seenAt' => gmdate('Y-m-d H:i:s')];

        return [$p, $svc, $p->userForTest()];
    }

    function attempt(callable $fn): string
    {
        try {
            $r = $fn();

            return is_string($r) ? $r : json_encode($r);
        } catch (\Throwable $e) {
            return substr(strrchr('\\' . get_class($e), '\\'), 1);
        }
    }

    function line(string $name, mixed $value): void
    {
        echo $name . '=' . (is_string($value) ? $value : json_encode($value)) . "\n";
    }

    function kinds(SyncPlatform $p, ?string $run = null): string
    {
        $out = [];

        foreach ($p->rows['BusinessAudit'] ?? [] as $a) {
            if ($run === null || $a['recordId'] === $run) {
                $out[] = preg_replace('/^sync/', '', $a['kind']);
            }
        }

        return implode(',', $out);
    }

    function status(SyncPlatform $p, string $id): string
    {
        return (string) ($p->rows['SyncRun'][$id]['status'] ?? 'none');
    }

    /** A preview taken to the previewed state by the processor "p1" with $planned planned items. */
    function previewed(SyncPlatform $p, S $svc, $admin, int $planned = 2, string $mode = 'full', string $source = 'good.run-1', string $sourceId = 'SRC-A'): array
    {
        $run = $svc->requestPreview($admin, $source, $mode);
        $svc->claim($admin, 'p1');
        $done = $svc->previewResult($run['id'], 'p1', ['previewDigest' => DIGEST, 'snapshotDigest' => SNAP, 'mappingVersion' => 2,
            'ownershipVersion' => 2, 'counts' => ['planned' => $planned, 'create' => $planned, 'conflict_resolvable' => 1], 'reasons' => ['conflict' => 1],
            'sourceId' => $sourceId, 'snapshotAt' => '2026-11-01T00:00:00Z',
            'conflicts' => [['key' => 'Account:' . SF_A, 'entity' => 'Account', 'recordId' => 'a1', 'fields' => ['name', 'website']]]]);

        return $done;
    }

    /** An apply run, confirmed and claimed by "p1". */
    function applying(SyncPlatform $p, S $svc, $admin, int $planned = 2): array
    {
        $preview = previewed($p, $svc, $admin, $planned);
        $apply = $svc->confirm($admin, $preview['id'], DIGEST);
        $svc->claim($admin, 'p1');

        return $apply;
    }

    function create(string $sf, array $set = ['name' => 'Firm'], string $entity = 'Account'): array
    {
        return ['entity' => $entity, 'op' => 'create', 'sfId' => $sf, 'set' => $set, 'base' => ['name' => '0123456789abcdef'], 'mapping' => 2];
    }

    function update(string $id, string $sf, array $set, array $expect): array
    {
        return ['entity' => 'Account', 'op' => 'update', 'sfId' => $sf, 'id' => $id, 'set' => $set, 'expect' => $expect, 'base' => ['name' => 'fedcba9876543210'], 'mapping' => 2];
    }

    // ------------------------------------------------------------------------------------------------ preview requests
    [$p, $svc, $admin] = world();
    line('preview.unknown_source', attempt(fn() => $svc->requestPreview($admin, 'nope.run-1', 'full')));
    line('preview.ineligible_source', attempt(fn() => $svc->requestPreview($admin, 'bad.run-1', 'full')));
    line('preview.bad_mode', attempt(fn() => $svc->requestPreview($admin, 'good.run-1', 'all')));
    $r = $svc->requestPreview($admin, 'good.run-1', 'incremental');
    line('preview.requested', [$r['status'], $r['kind'], $r['mode'], $r['requestedByName'], kinds($p)]);
    line('preview.second_while_active', attempt(fn() => $svc->requestPreview($admin, 'good.run-1', 'full')));

    [$p, $svc, $admin] = world();
    $one = previewed($p, $svc, $admin);
    line('preview.ready', [$one['status'], $one['previewDigest'] === DIGEST, $one['counts']['planned'], $one['reasons'], kinds($p, $one['id'])]);
    $two = $svc->requestPreview($admin, 'good.run-1', 'full');
    line('preview.newer_replaces_older', [status($p, $one['id']), status($p, $two['id'])]);
    line('preview.stale_cannot_be_confirmed', attempt(fn() => $svc->confirm($admin, $one['id'], DIGEST)));
    line('preview.cancel_requested', [$svc->cancel($admin, $two['id'])['status'], attempt(fn() => $svc->cancel($admin, $two['id']))]);

    [$p, $svc, $admin] = world();
    $run = $svc->requestPreview($admin, 'good.run-1', 'full');
    $svc->claim($admin, 'p1');
    line('preview.result_bad_digest', attempt(fn() => $svc->previewResult($run['id'], 'p1', ['previewDigest' => 'xyz', 'snapshotDigest' => SNAP, 'counts' => []])));
    line('preview.result_other_processor', attempt(fn() => $svc->previewResult($run['id'], 'p2', ['previewDigest' => DIGEST, 'snapshotDigest' => SNAP, 'counts' => []])));
    $failed = $svc->previewResult($run['id'], 'p1', ['errorCode' => 'snapshot_changed']);
    line('preview.result_error', [$failed['status'], $failed['errorCode'], kinds($p, $run['id'])]);
    line('preview.result_again_is_answered', $svc->previewResult($run['id'], 'p1', ['errorCode' => 'snapshot_changed'])['status']);

    [$p, $svc, $admin] = world();
    $run = $svc->requestPreview($admin, 'good.run-1', 'full');
    $svc->claim($admin, 'p1');
    $svc->previewResult($run['id'], 'p1', ['snapshotAt' => '2026-11-01T00:00:00Z', 'previewDigest' => DIGEST, 'snapshotDigest' => SNAP, 'counts' => ['planned' => 99999999999, 'x y' => 1, 'ok' => 3, 'neg' => -1, 'big' => 2000000000], 'reasons' => ['conflict' => 1], 'sourceId' => 'SRC-A']);
    line('preview.counts_are_cleaned', $p->rows['SyncRun'][$run['id']]['counts']);

    // ------------------------------------------------------------------------------------------------ confirmation
    [$p, $svc, $admin] = world();
    $pv = previewed($p, $svc, $admin);
    line('confirm.wrong_digest', attempt(fn() => $svc->confirm($admin, $pv['id'], str_repeat('0', 64))));
    $p->failAudit = true;
    line('confirm.audit_fails', attempt(fn() => $svc->confirm($admin, $pv['id'], DIGEST)));
    $p->failAudit = false;
    line('confirm.audit_fails_nothing_changed', [status($p, $pv['id']), count(array_filter($p->rows['SyncRun'], fn($r) => $r['kind'] === 'apply'))]);
    $ap = $svc->confirm($admin, $pv['id'], DIGEST);
    line('confirm.ok', [$ap['status'], $ap['kind'], $ap['previewRunId'] === $pv['id'], $ap['previewDigest'] === DIGEST, status($p, $pv['id']), kinds($p, $ap['id'])]);
    line('confirm.twice', attempt(fn() => $svc->confirm($admin, $pv['id'], DIGEST)));
    line('confirm.preview_while_applying', attempt(fn() => $svc->requestPreview($admin, 'good.run-1', 'full')));

    [$p, $svc, $admin] = world();
    $pv = previewed($p, $svc, $admin, 2, 'incremental');
    $p->rows['SyncRun']['done1'] = ['id' => 'done1', 'name' => 'x', 'kind' => 'apply', 'status' => 'completed', 'sourceId' => 'SRC-A', 'watermarkOut' => '2026-12-01 00:00:00', 'finishedAt' => '2026-12-01 00:00:01', 'snapshotAt' => '2026-11-01 00:00:00'];
    line('confirm.checkpoint_moved', [attempt(fn() => $svc->confirm($admin, $pv['id'], DIGEST)), status($p, $pv['id'])]);
    [$p, $svc, $admin] = world();
    $pv = previewed($p, $svc, $admin, 2, 'full');
    $p->rows['SyncRun']['done1'] = ['id' => 'done1', 'name' => 'x', 'kind' => 'apply', 'status' => 'completed', 'sourceId' => 'SRC-A', 'watermarkOut' => '2026-12-01 00:00:00', 'finishedAt' => '2026-12-01 00:00:01', 'snapshotAt' => '2026-11-01 00:00:00'];
    line('confirm.full_comparison_not_bound_to_the_checkpoint', attempt(fn() => $svc->confirm($admin, $pv['id'], DIGEST)['status']));
    [$p, $svc, $admin] = world();
    $pv = previewed($p, $svc, $admin, 2, 'full');
    $p->rows['SyncRun']['done2'] = ['id' => 'done2', 'name' => 'x', 'kind' => 'apply', 'status' => 'completed', 'sourceId' => 'SRC-A', 'watermarkOut' => '2026-12-01 00:00:00', 'finishedAt' => '2026-12-01 00:00:01', 'snapshotAt' => '2026-11-15 00:00:00'];
    line('confirm.older_extract_refused', [attempt(fn() => $svc->confirm($admin, $pv['id'], DIGEST)), status($p, $pv['id'])]);

    // ------------------------------------------------------------------------------------------------ claiming
    [$p, $svc, $admin] = world();
    $pv = previewed($p, $svc, $admin);
    $ap = $svc->confirm($admin, $pv['id'], DIGEST);
    $p->failAudit = true;
    line('claim.audit_fails_run_does_not_start', [attempt(fn() => $svc->claim($admin, 'p1')), status($p, $ap['id'])]);
    $p->failAudit = false;
    $claimed = $svc->claim($admin, 'p1');
    line('claim.apply', [$claimed['status'], kinds($p, $ap['id'])]);
    line('claim.other_processor_gets_nothing', json_encode($svc->claim($admin, 'p2')));
    $again = $svc->claim($admin, 'p1');
    line('claim.same_processor_resumes', [$again['id'] === $ap['id'], $again['resumed'] ?? false, kinds($p, $ap['id'])]);
    line('claim.bad_name', attempt(fn() => $svc->claim($admin, 'a b')));

    // ------------------------------------------------------------------------------------------------ one record at a time
    [$p, $svc, $admin] = world();
    $ap = applying($p, $svc, $admin, 6);
    $id = $ap['id'];
    $p->seed('Account', 'a1', ['sfId' => SF_A, 'name' => 'Old name', 'identityStatus' => 'active', 'sfSyncBase' => null]);
    $p->seed('Account', 'r1', ['sfId' => SF_B, 'name' => 'Retired firm', 'identityStatus' => 'retired']);
    line('item.expect_required', attempt(fn() => $svc->applyItem($id, 'p1', update('a1', SF_A, ['name' => 'New'], []))));
    line('item.field_not_owned', attempt(fn() => $svc->applyItem($id, 'p1', update('a1', SF_A, ['identityStatus' => 'retired'], ['identityStatus' => 'active']))));
    line('item.sfid_immutable', attempt(fn() => $svc->applyItem($id, 'p1', update('a1', SF_A, ['sfId' => '001ZZZZZZZZZZZZZZZ'], ['sfId' => SF_A]))));
    line('item.createonly_not_on_update', attempt(fn() => $svc->applyItem($id, 'p1', update('a1', SF_A, ['parentId' => 'x'], ['parentId' => '']))));
    line('item.changed_after_preview', attempt(fn() => $svc->applyItem($id, 'p1', update('a1', SF_A, ['name' => 'New'], ['name' => 'What the engine saw']))));
    line('item.nothing_written_on_refusal', [$p->rows['Account']['a1']['name'], $p->rows['Account']['a1']['sfSyncBase']]);
    line('item.wrong_record', attempt(fn() => $svc->applyItem($id, 'p1', update('zzz', SF_A, ['name' => 'New'], ['name' => 'Old name']))));
    line('item.validation_refuses', attempt(fn() => $svc->applyItem($id, 'p1', update('a1', SF_A, ['name' => str_repeat('x', 250)], ['name' => 'Old name']))));
    $good = update('a1', SF_A, ['name' => 'New name'], ['name' => 'Old name']);
    line('item.update', attempt(fn() => $svc->applyItem($id, 'p1', $good)));
    $stamp = json_decode($p->rows['Account']['a1']['sfSyncBase'], true);
    line('item.update_stamp', [$p->rows['Account']['a1']['name'], $stamp['run'] === $id, $stamp['mapping'], $stamp['s'], $stamp['f']]);
    line('item.update_again_is_not_counted_twice', attempt(fn() => $svc->applyItem($id, 'p1', $good)));
    line('item.create', attempt(fn() => $svc->applyItem($id, 'p1', create('001DDDDDDDDDDDDDDD', ['name' => 'Fresh', 'sfOwnerId' => '005X', 'website' => 'https://w.example.test']))));
    line('item.create_again_is_not_counted_twice', attempt(fn() => $svc->applyItem($id, 'p1', create('001DDDDDDDDDDDDDDD', ['name' => 'Fresh']))));
    line('item.create_for_existing_not_ours', attempt(fn() => $svc->applyItem($id, 'p1', create(SF_B, ['name' => 'Again']))));
    $p->rows['Account']['gone'] = ['id' => 'gone', 'sfId' => '001GGGGGGGGGGGGGGG', 'name' => 'Deleted here', 'deleted' => true];
    line('item.create_for_firm_deleted_here', attempt(fn() => $svc->applyItem($id, 'p1', create('001GGGGGGGGGGGGGGG'))));
    line('item.deleted_ids', $svc->deletedSfIds('Account'));
    line('item.contact_for_retired_firm', attempt(fn() => $svc->applyItem($id, 'p1', create('003CCCCCCCCCCCCCCC', ['lastName' => 'Smith', 'accountId' => 'r1'], 'Contact'))));
    line('item.contact_not_created', count($p->rows['Contact'] ?? []));
    line('item.contact_for_active_firm', attempt(fn() => $svc->applyItem($id, 'p1', create('003EEEEEEEEEEEEEEE', ['lastName' => 'Smith', 'accountId' => 'a1'], 'Contact'))));
    line('item.not_a_synced_type', attempt(fn() => $svc->applyItem($id, 'p1', ['entity' => 'Opportunity', 'op' => 'create', 'sfId' => SF_A, 'set' => []])));
    line('item.bad_shape', attempt(fn() => $svc->applyItem($id, 'p1', ['entity' => 'Account', 'op' => 'delete', 'sfId' => SF_A, 'set' => []])));
    line('item.bad_sfid', attempt(fn() => $svc->applyItem($id, 'p1', create('x'))));
    line('item.other_processor', attempt(fn() => $svc->applyItem($id, 'p2', $good)));
    line('item.tally', json_decode($p->rows['SyncRun'][$id]['tally'], true));

    // ------------------------------------------------------------------------------------------------ the end of an apply
    $finishCase = function (int $planned, callable $items, array $result = []) {
        [$p, $svc, $admin] = world();
        $ap = applying($p, $svc, $admin, $planned);
        $p->seed('Account', 'a1', ['sfId' => SF_A, 'name' => 'Old', 'identityStatus' => 'active']);
        $items($svc, $ap['id']);
        $done = $svc->finish($ap['id'], 'p1', $result + ['watermarkOut' => '2026-12-02 03:04:05']);

        return [$done['status'], $done['errorCode'], $done['watermarkOut'], kinds($p, $ap['id']), $svc->checkpoint('SRC-A')];
    };
    $two = fn($svc, $id) => [$svc->applyItem($id, 'p1', create('001DDDDDDDDDDDDDDD')), $svc->applyItem($id, 'p1', create('001EEEEEEEEEEEEEEE'))];
    line('finish.everything_applied', $finishCase(2, $two));
    line('finish.nothing_planned', $finishCase(0, fn() => null));
    line('finish.one_missing', $finishCase(3, $two));
    line('finish.none_applied', $finishCase(2, fn() => null));
    line('finish.engine_held_one_back', $finishCase(2, $two, ['held' => ['changed_after_preview' => 1]]));
    line('finish.engine_reports_an_error', $finishCase(2, $two, ['errorCode' => 'snapshot_changed']));
    line('finish.one_refused', $finishCase(2, fn($svc, $id) => [$svc->applyItem($id, 'p1', create('001DDDDDDDDDDDDDDD')), $svc->applyItem($id, 'p1', update('a1', SF_A, ['name' => 'x'], ['name' => 'not what is there']))]));
    line('finish.more_than_planned', $finishCase(1, $two));

    [$p, $svc, $admin] = world();
    $ap = applying($p, $svc, $admin, 1);
    $svc->applyItem($ap['id'], 'p1', create('001DDDDDDDDDDDDDDD'));
    $p->failAudit = true;
    line('finish.audit_fails', [attempt(fn() => $svc->finish($ap['id'], 'p1', [])), status($p, $ap['id'])]);
    $p->failAudit = false;
    line('finish.then_completes', [$svc->finish($ap['id'], 'p1', [])['status'], kinds($p, $ap['id'])]);
    line('finish.other_processor', attempt(fn() => $svc->finish($ap['id'], 'p2', [])));
    line('finish.again_is_answered_not_redone', [$svc->finish($ap['id'], 'p1', [])['status'], substr_count(kinds($p, $ap['id']), 'RunCompleted')]);

    // ------------------------------------------------------------------------------------------------ checkpoint
    [$p, $svc, $admin] = world();
    line('checkpoint.none_yet', json_encode($svc->checkpoint('SRC-A')));
    $ap = applying($p, $svc, $admin, 1);
    $svc->applyItem($ap['id'], 'p1', create('001DDDDDDDDDDDDDDD'));
    $svc->finish($ap['id'], 'p1', ['watermarkOut' => '2026-12-02 03:04:05', 'held' => ['x' => 1]]);
    line('checkpoint.partial_does_not_move_it', json_encode($svc->checkpoint('SRC-A')));
    $ap = applying($p, $svc, $admin, 1);
    $svc->applyItem($ap['id'], 'p1', create('001EEEEEEEEEEEEEEE'));
    $svc->finish($ap['id'], 'p1', ['watermarkOut' => '2026-12-03 03:04:05']);
    line('checkpoint.completed_moves_it', json_encode($svc->checkpoint('SRC-A')));
    $next = $svc->requestPreview($admin, 'good.run-1', 'incremental');
    line('checkpoint.preview_starts_from_it', $next['watermarkIn']);
    $svc->cancel($admin, $next['id']);
    line('checkpoint.another_source_has_its_own', json_encode($svc->checkpoint('SRC-B')));
    $other = $svc->requestPreview($admin, 'other.run-1', 'incremental');
    line('checkpoint.another_source_starts_empty', [$other['sourceId'], $other['watermarkIn']]);
    $svc->cancel($admin, $other['id']);
    line('checkpoint.unidentified_source_has_none', json_encode($svc->checkpoint(null)));

    // ------------------------------------------------------------------------------------------------ sources
    [$p, $svc, $admin] = world();
    line('source.unidentified_incremental_refused', attempt(fn() => $svc->requestPreview($admin, 'plain.run-1', 'incremental')));
    $plain = $svc->requestPreview($admin, 'plain.run-1', 'full');
    line('source.unidentified_full_allowed', [$plain['status'], $plain['sourceId'], $plain['watermarkIn']]);
    $svc->cancel($admin, $plain['id']);
    $p->rows['SyncRun']['done9'] = ['id' => 'done9', 'name' => 'x', 'kind' => 'apply', 'status' => 'completed', 'sourceId' => 'SRC-A', 'watermarkOut' => '2026-12-01 00:00:00', 'finishedAt' => '2026-12-01 00:00:01', 'snapshotAt' => '2026-11-15 00:00:00'];
    line('source.older_extract_refused', attempt(fn() => $svc->requestPreview($admin, 'old.run-1', 'full')));
    line('source.older_extract_of_another_source_is_not_affected', attempt(fn() => $svc->requestPreview($admin, 'other.run-1', 'full')['sourceId']));
    [$p, $svc, $admin] = world();
    $run = $svc->requestPreview($admin, 'good.run-1', 'full');
    $svc->claim($admin, 'p1');
    $outcome = function (array $extra) {
        [$p, $svc, $admin] = world();
        $run = $svc->requestPreview($admin, 'good.run-1', 'full');
        $svc->claim($admin, 'p1');
        $done = $svc->previewResult($run['id'], 'p1', array_merge(['previewDigest' => DIGEST, 'snapshotDigest' => SNAP, 'counts' => [],
            'sourceId' => 'SRC-A', 'snapshotAt' => '2026-11-01T00:00:00Z'], $extra));

        return [$done['status'], $done['errorCode'], implode(',', array_map(fn($a) => $a['kind'], array_values($p->rows['BusinessAudit'] ?? [])))];
    };
    line('source.preview_from_another_source_fails_the_run', $outcome(['sourceId' => 'SRC-B']));
    line('source.preview_without_identity_fails_the_run', $outcome(['sourceId' => null]));
    line('source.an_older_extract_under_the_same_name_fails_the_run', $outcome(['snapshotAt' => '2026-10-01T00:00:00Z']));
    line('source.the_requested_extract_is_accepted', $outcome([]));

    // ------------------------------------------------------------------------------------------------ conflicts
    [$p, $svc, $admin] = world();
    $pv = previewed($p, $svc, $admin, 2);
    line('conflict.listed_without_values', [$pv['conflicts'][0]['key'], $pv['conflicts'][0]['fields'], array_keys($pv['conflicts'][0])]);
    line('conflict.unlisted_record_refused', attempt(fn() => $svc->confirm($admin, $pv['id'], DIGEST, ['Account:001ZZZZZZZZZZZZZZZ' => 'keep'])));
    line('conflict.bad_choice_refused', attempt(fn() => $svc->confirm($admin, $pv['id'], DIGEST, ['Account:' . SF_A => 'overwrite'])));
    line('conflict.all_is_not_a_choice', attempt(fn() => $svc->confirm($admin, $pv['id'], DIGEST, ['all' => 'use'])));
    line('conflict.refusals_changed_nothing', [status($p, $pv['id']), count(array_filter($p->rows['SyncRun'], fn($r) => $r['kind'] === 'apply'))]);
    $ap = $svc->confirm($admin, $pv['id'], DIGEST, ['Account:' . SF_A => 'use']);
    line('conflict.confirmed_with_use', [$ap['resolutions'], $ap['counts']['planned'], $ap['counts']['resolved_use'], $ap['counts']['resolved_keep']]);
    line('conflict.audit_counts_the_choices', array_values(array_filter(array_map(fn($a) => $a['kind'] === 'syncConfirmed' ? $a['detail'] : null, $p->rows['BusinessAudit'] ?? []))));
    $svc->claim($admin, 'p1');
    $p->seed('Account', 'a1', ['sfId' => SF_A, 'name' => 'Local edit', 'website' => 'https://local.example.test', 'identityStatus' => 'active', 'sfSyncBase' => json_encode(['v' => 1, 'mapping' => 2, 'run' => 'r0', 's' => 'SRC-A', 'f' => ['name' => '0000000000000000']])]);
    $use = ['entity' => 'Account', 'op' => 'update', 'sfId' => SF_A, 'id' => 'a1', 'set' => ['name' => 'From Salesforce'], 'expect' => ['name' => 'Local edit'], 'base' => ['name' => 'fedcba9876543210'], 'mapping' => 2, 'resolution' => 'use'];
    line('conflict.use_is_refused_if_the_record_changed_again', attempt(fn() => $svc->applyItem($ap['id'], 'p1', array_replace($use, ['expect' => ['name' => 'Something else']]))));
    line('conflict.keep_is_not_what_was_confirmed', attempt(fn() => $svc->applyItem($ap['id'], 'p1', array_replace($use, ['resolution' => 'keep', 'set' => [], 'op' => 'rebase']))));
    line('conflict.use_writes_only_what_was_confirmed', attempt(fn() => $svc->applyItem($ap['id'], 'p1', $use)));
    $stamp = json_decode($p->rows['Account']['a1']['sfSyncBase'], true);
    line('conflict.use_result', [$p->rows['Account']['a1']['name'], $p->rows['Account']['a1']['website'], $stamp['s'], $stamp['f']['name']]);
    $other = array_replace($use, ['sfId' => SF_B, 'id' => 'r1']);
    line('conflict.unconfirmed_record_refused', attempt(fn() => $svc->applyItem($ap['id'], 'p1', $other)));
    line('conflict.a_create_cannot_carry_a_resolution', attempt(fn() => $svc->applyItem($ap['id'], 'p1', array_replace(create('001FFFFFFFFFFFFFFF'), ['resolution' => 'use']))));
    line('conflict.finish_with_the_other_planned_items_missing_is_partial', $svc->finish($ap['id'], 'p1', ['watermarkOut' => '2026-12-02 00:00:00'])['status']);

    [$p, $svc, $admin] = world();
    $pv = previewed($p, $svc, $admin, 0);
    $ap = $svc->confirm($admin, $pv['id'], DIGEST, ['Account:' . SF_A => 'keep']);
    $svc->claim($admin, 'p1');
    $p->seed('Account', 'a1', ['sfId' => SF_A, 'name' => 'Local edit', 'identityStatus' => 'active', 'sfSyncBase' => json_encode(['v' => 1, 'mapping' => 2, 'run' => 'r0', 's' => 'SRC-A', 'f' => ['name' => '0000000000000000', 'website' => '1111111111111111']])]);
    $keep = ['entity' => 'Account', 'op' => 'rebase', 'sfId' => SF_A, 'id' => 'a1', 'set' => [], 'expect' => ['name' => 'Local edit'], 'base' => ['name' => 'fedcba9876543210'], 'mapping' => 2, 'resolution' => 'keep'];
    line('conflict.keep_changes_only_the_baseline', attempt(fn() => $svc->applyItem($ap['id'], 'p1', $keep)));
    $stamp = json_decode($p->rows['Account']['a1']['sfSyncBase'], true);
    line('conflict.keep_result', [$p->rows['Account']['a1']['name'], $stamp['f']['name'], $stamp['f']['website']]);
    line('conflict.keep_run_completes', [$svc->finish($ap['id'], 'p1', ['watermarkOut' => '2026-12-02 00:00:00'])['status']]);

    [$p, $svc, $admin] = world();
    $pv = previewed($p, $svc, $admin, 1);
    $ap = $svc->confirm($admin, $pv['id'], DIGEST);
    line('conflict.holding_is_the_default', [$ap['resolutions'], $ap['counts']['planned']]);

    // ------------------------------------------------------------------------------------------------ interruption
    [$p, $svc, $admin] = world();
    $ap = applying($p, $svc, $admin, 2);
    $svc->applyItem($ap['id'], 'p1', create('001DDDDDDDDDDDDDDD'));
    $svc->heartbeat($ap['id'], 'p1');
    $svc->state();
    line('interrupt.alive_run_is_left_alone', [status($p, $ap['id']), $svc->state()['processorAlive']]);
    $p->rows['SyncRun'][$ap['id']]['heartbeatAt'] = gmdate('Y-m-d H:i:s', time() - S::SILENCE_SECONDS - 5);
    $state = $svc->state();
    line('interrupt.silent_run_is_interrupted', [status($p, $ap['id']), kinds($p, $ap['id']), $p->rows['SyncRun'][$ap['id']]['errorCode']]);
    line('interrupt.late_finish_refused', attempt(fn() => $svc->finish($ap['id'], 'p1', [])));
    line('interrupt.late_item_refused', attempt(fn() => $svc->applyItem($ap['id'], 'p1', create('001EEEEEEEEEEEEEEE'))));
    line('interrupt.never_completed', [json_encode($svc->checkpoint('SRC-A')), $p->rows['SyncRun'][$ap['id']]['watermarkOut'] ?? null]);
    line('interrupt.next_preview_allowed', attempt(fn() => $svc->requestPreview($admin, 'good.run-1', 'full')['status']));

    // ------------------------------------------------------------------------------------------------ cancel
    [$p, $svc, $admin] = world();
    $pv = previewed($p, $svc, $admin);
    $ap = $svc->confirm($admin, $pv['id'], DIGEST);
    line('cancel.confirmed', [$svc->cancel($admin, $ap['id'])['status'], kinds($p, $ap['id'])]);
    $pv = previewed($p, $svc, $admin);
    $ap = $svc->confirm($admin, $pv['id'], DIGEST);
    $svc->claim($admin, 'p1');
    line('cancel.running_apply_refused', attempt(fn() => $svc->cancel($admin, $ap['id'])));
    line('cancel.unknown', attempt(fn() => $svc->cancel($admin, 'nope')));

    // ------------------------------------------------------------------------------------------------ the records protect themselves
    [$p, $svc, $admin] = world();
    $ap = applying($p, $svc, $admin, 1);
    $svc->applyItem($ap['id'], 'p1', create('001DDDDDDDDDDDDDDD'));
    $svc->finish($ap['id'], 'p1', []);
    $ended = $p->load('SyncRun', $ap['id']);
    $ended->set('status', 'failed');
    line('protect.run_save_without_the_service', attempt(function () use ($p, $ended) { $p->saveEntity($ended, []); return 'saved'; }));
    line('protect.ended_run_with_the_option', attempt(function () use ($p, $ended) { $p->saveEntity($ended, [S::WRITE_OPTION => true]); return 'saved'; }));
    line('protect.new_run_without_the_option', attempt(function () use ($p) { $p->saveEntity($p->getNewEntity('SyncRun'), []); return 'saved'; }));
    line('protect.run_status_unchanged', status($p, $ap['id']));
    line('protect.source_without_the_option', attempt(function () use ($p) { $e = $p->load('SyncSource', 'seed-1'); $e->set('eligible', false); $p->saveEntity($e, []); return 'saved'; }));
    $p->seed('Account', 'q1', ['sfId' => SF_A, 'name' => 'Q', 'identityStatus' => 'active']);
    line('protect.baseline_edit', attempt(function () use ($p) { $e = $p->load('Account', 'q1'); $e->set('sfSyncBase', '{"v":1}'); $p->saveEntity($e, []); return 'saved'; }));
    line('protect.baseline_new_record', attempt(function () use ($p) { $e = $p->getNewEntity('Account'); $e->set(['name' => 'N', 'sfSyncBase' => '{}']); $p->saveEntity($e, []); return 'saved'; }));
    line('protect.ordinary_edit_is_untouched', attempt(function () use ($p) { $e = $p->load('Account', 'q1'); $e->set('name', 'Q2'); $p->saveEntity($e, []); return $p->rows['Account']['q1']['name']; }));

    // ------------------------------------------------------------------------------------------------ the source list
    [$p, $svc, $admin] = world();
    $svc->publishSources([['name' => 'one.run-1', 'eligible' => true, 'digest' => SNAP, 'counts' => ['account_rows' => 3, 'bad key' => 1]],
        ['name' => '../etc', 'eligible' => true], ['name' => 'two.run-1', 'eligible' => true], ['name' => 'three.run-1', 'eligible' => false, 'reason' => 'not_synthetic']]);
    $names = array_map(fn($r) => $r['name'] . ':' . ($r['eligible'] ? 'yes' : 'no'), array_values($p->rows['SyncSource']));
    line('sources.published', $names);
    line('sources.counts_are_cleaned', array_values(array_filter($p->rows['SyncSource'], fn($r) => $r['name'] === 'one.run-1'))[0]['counts']);
    $svc->publishSources([['name' => 'one.run-1', 'eligible' => true]]);
    line('sources.unlisted_becomes_ineligible', array_map(fn($r) => $r['name'] . ':' . ($r['eligible'] ? 'yes' : 'no'), array_values($p->rows['SyncSource'])));
}
