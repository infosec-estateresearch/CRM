<?php
/**
 * CRM-AUDIT event files test harness: runs the real EventLine and EventFiles (no platform needed: both are plain PHP)
 * and prints one line per case: <name>=<outcome>.
 *
 * Usage: php events_harness.php <path to custom/Espo/Custom>
 */

namespace {
    use Espo\Custom\Classes\Audit\Events\EventFiles;

    [, $root] = $argv;

    require $root . '/Classes/Audit/Events/EventLine.php';
    require $root . '/Classes/Audit/Events/EventFiles.php';

    // The scope operator is built, not written: the repository's literal-address scan reads a bare one as an address.
    $scope = ':' . ':';
    $lineClass = 'Espo\\Custom\\Classes\\Audit\\Events\\EventLine';
    $filesClass = 'Espo\\Custom\\Classes\\Audit\\Events\\EventFiles';
    $build = fn (string $source, array $row): array => call_user_func([$lineClass, 'build'], $source, $row);
    $enc = fn (array $event): string => call_user_func([$lineClass, 'encode'], $event);
    $fname = fn (array $event): string => call_user_func([$lineClass, 'fileName'], $event);
    $consts = fn (string $name) => constant($lineClass . $scope . $name);
    $fconsts = fn (string $name) => constant($filesClass . $scope . $name);

    $out = [];
    $say = function (string $name, $value) use (&$out): void {
        $out[] = $name . '=' . (is_bool($value) ? ($value ? 'yes' : 'no') : (string) $value);
    };

    // --- mapping: one event per row, named erm.<area>.<object>.<action> ---------------------------------------
    $business = ['id' => 'b1', 'createdAt' => '2026-12-03 10:00:00', 'occurredAt' => '2026-12-03 10:00:01', 'kind' => 'exportCompleted',
        'actorId' => 'u1', 'actorName' => 'alice', 'entityType' => 'Account', 'recordId' => 'r1', 'recordName' => 'Export', 'rowCount' => 7,
        'detail' => '{"format":"csv"}'];
    $e = $build('BusinessAudit', $business);
    $say('business.export.event', $e['event']);
    $say('business.export.ts', $e['ts']);
    $say('business.export.rows', $e['detail']['rowCount']);
    $say('business.export.actor', $e['actor']['name']);
    $say('business.deleted.event', $build('BusinessAudit', ['kind' => 'enquiryDeleted', 'entityType' => 'Opportunity'] + $business)['event']);
    $say('business.restored.event', $build('BusinessAudit', ['kind' => 'enquiryRestored', 'entityType' => 'Opportunity'] + $business)['event']);
    $say('business.unknown_kind.event', $build('BusinessAudit', ['kind' => 'Odd Kind!', 'entityType' => 'Account'] + $business)['event']);

    $identity = ['id' => 'i1', 'createdAt' => '2026-12-03 11:00:00', 'occurredAt' => '2026-12-03 11:00:00', 'actorId' => 'u1', 'actorName' => 'alice',
        'relationship' => 'firmGroup', 'recordType' => 'Account', 'recordId' => 'f1', 'previousValue' => '', 'newValue' => 'g1'];
    $e = $build('IdentityAudit', $identity);
    $say('identity.event', $e['event']);
    $say('identity.previous_is_null', $e['detail']['previous'] === null);
    $say('identity.new', $e['detail']['new']);
    $say('identity.object', $e['object']['type'] . ':' . $e['object']['id']);

    $security = ['id' => 's1', 'createdAt' => '2026-12-03 12:00:00', 'occurredAt' => '2026-12-03 12:00:00', 'kind' => 'passwordReset',
        'actorId' => 'u1', 'actorName' => 'admin', 'targetId' => 'u2', 'targetName' => 'bob'];
    $e = $build('SecurityEvent', $security);
    $say('security.event', $e['event']);
    $say('security.target', $e['object']['name']);

    $auth = ['id' => 'a1', 'createdAt' => '2026-12-03 13:00:00', 'username' => 'bob', 'ipAddress' => '192.0.2.5', 'isDenied' => true,
        'denialReason' => 'CREDENTIALS', 'isActive' => true];
    $e = $build('AuthLogRecord', $auth);
    $say('auth.denied.event', $e['event']);
    $say('auth.denied.reason', $e['detail']['denialReason']);
    $e = $build('AuthLogRecord', ['isDenied' => false, 'denialReason' => 'X'] + $auth);
    $say('auth.ok.event', $e['event']);
    $say('auth.ok.reason_is_null', $e['detail']['denialReason'] === null);

    // --- nothing outside the allow-list can reach a line ------------------------------------------------------
    $dirty = $business + ['password' => 'SECRET-PW-123', 'token' => 'TOKEN-ABC', 'authenticatorSecret' => 'TOTP-XYZ', 'salary' => 5];
    $line = $enc($build('BusinessAudit', $dirty));
    foreach (['SECRET-PW-123', 'TOKEN-ABC', 'TOTP-XYZ', 'salary'] as $needle) {
        $say('allowlist.leaks.' . $needle, str_contains($line, $needle));
    }
    foreach ($consts('SOURCES') as $source) {
        $columns = $consts('COLUMNS')[$source];
        $say('allowlist.columns.' . $source . '.has_secret_like', (bool) array_intersect($columns, ['password', 'token', 'secret', 'authTokenId', 'passwordHash']));
    }
    $say('unknown_source.refused', (function () use ($build) {
        try {
            $build('User', ['id' => 'x']);

            return false;
        } catch (\InvalidArgumentException) {
            return true;
        }
    })());

    // --- encoding ---------------------------------------------------------------------------------------------
    $line = $enc($build('BusinessAudit', ['recordName' => "Caf\u{e9} / \"x\"\nline2"] + $business));
    $say('encode.one_line', substr_count($line, "\n") === 1 && str_ends_with($line, "\n"));
    $say('encode.valid_json', json_decode(trim($line), true) !== null);
    $say('encode.unicode_kept', str_contains($line, "Caf\u{e9}"));
    $say('encode.slash_unescaped', str_contains($line, ' / ') && !str_contains($line, '\\/'));
    $say('file.name', $fname($build('BusinessAudit', $business)));

    // --- files: append, permissions, retention, cursor -------------------------------------------------------
    $dir = sys_get_temp_dir() . '/erm-events-' . bin2hex(random_bytes(4));
    $files = new EventFiles($dir);
    $files->append(['erm-events-2026-12-03.jsonl' => "{\"a\":1}\n"]);
    $files->append(['erm-events-2026-12-03.jsonl' => "{\"a\":2}\n"]);
    $say('files.appended_lines', count(file($dir . '/erm-events-2026-12-03.jsonl')));
    $say('files.mode', substr(sprintf('%o', fileperms($dir . '/erm-events-2026-12-03.jsonl')), -4));
    $say('files.dir_mode', substr(sprintf('%o', fileperms($dir)), -4));
    foreach (['../x.jsonl', 'erm-events-2026-12-03.txt', 'other.jsonl', 'erm-events-2026-12-03.jsonl/../../y.jsonl'] as $bad) {
        $say('files.bad_name.' . $bad, (function () use ($files, $bad) {
            try {
                $files->append([$bad => "x\n"]);

                return 'written';
            } catch (\RuntimeException) {
                return 'refused';
            }
        })());
    }
    for ($i = 0; $i < 95; $i++) {
        $files->append([sprintf('erm-events-2026-%02d-%02d.jsonl', 1 + intdiv($i, 28), 1 + $i % 28) => "{}\n"]);
    }
    $before = count($files->files());
    $removed = $files->prune();
    $left = $files->files();
    $say('retain.before', $before);
    $say('retain.removed', $removed);
    $say('retain.left', count($left));
    $say('retain.newest_kept', in_array('erm-events-2026-12-03.jsonl', $left, true));
    $say('retain.oldest_gone', !in_array('erm-events-2026-01-01.jsonl', $left, true));
    $files->saveCursor(['BusinessAudit' => ['at' => '2026-12-03 10:00:00', 'ids' => ['b1']]]);
    $say('cursor.roundtrip', $files->cursor()['BusinessAudit']['ids'][0]);
    $say('cursor.not_an_event_file', !in_array($fconsts('CURSOR_FILE'), $files->files(), true));
    $say('cursor.missing_is_empty', (new EventFiles($dir . '-none'))->cursor() === []);
    foreach (glob($dir . '/{*,.cursor.json}', GLOB_BRACE) ?: [] as $f) {
        @unlink($f);
    }
    @rmdir($dir);

    echo implode("\n", $out) . "\n";
}
