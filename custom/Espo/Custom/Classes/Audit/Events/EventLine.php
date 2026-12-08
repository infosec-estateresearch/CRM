<?php

namespace Espo\Custom\Classes\Audit\Events;

/**
 * CRM-AUDIT (structured event files): turns one stored audit row into one event, and an event into one JSON line.
 *
 * The event is built from an allow-list of fields per source, so nothing else a row carries can reach a file: there is
 * no password, token, code, secret or record content in any source, and the mapping has no parameter that could pass
 * one. Names follow erm.<area>.<object>.<action>; the same event can later be sent to Graylog unchanged (post-MVP).
 *
 * Pure: no database, no clock, no file. Rows are plain arrays so the mapping is tested without the platform.
 */
class EventLine
{
    public const SOURCE_BUSINESS = 'BusinessAudit';
    public const SOURCE_IDENTITY = 'IdentityAudit';
    public const SOURCE_SECURITY = 'SecurityEvent';
    public const SOURCE_AUTH = 'AuthLogRecord';

    public const SOURCES = [self::SOURCE_BUSINESS, self::SOURCE_IDENTITY, self::SOURCE_SECURITY, self::SOURCE_AUTH];

    /** The columns read for each source: the allow-list. */
    public const COLUMNS = [
        self::SOURCE_BUSINESS => ['id', 'createdAt', 'occurredAt', 'kind', 'actorId', 'actorName', 'entityType',
            'recordId', 'recordName', 'rowCount', 'detail'],
        self::SOURCE_IDENTITY => ['id', 'createdAt', 'occurredAt', 'actorId', 'actorName', 'relationship',
            'recordType', 'recordId', 'previousValue', 'newValue'],
        self::SOURCE_SECURITY => ['id', 'createdAt', 'occurredAt', 'kind', 'actorId', 'actorName', 'targetId',
            'targetName'],
        self::SOURCE_AUTH => ['id', 'createdAt', 'username', 'ipAddress', 'isDenied', 'denialReason'],
    ];

    private const BUSINESS_ACTION = [
        'exportCompleted' => ['export', 'completed'],
        'enquiryDeleted' => ['enquiry', 'deleted'],
        'enquiryRestored' => ['enquiry', 'restored'],
        'syncPreviewRequested' => ['sync', 'preview_requested'],
        'syncPreviewReady' => ['sync', 'preview_ready'],
        'syncConfirmed' => ['sync', 'confirmed'],
        'syncApplyStarted' => ['sync', 'apply_started'],
        'syncRunCompleted' => ['sync', 'completed'],
        'syncRunPartial' => ['sync', 'partial'],
        'syncRunFailed' => ['sync', 'failed'],
        'syncRunInterrupted' => ['sync', 'interrupted'],
        'syncCancelled' => ['sync', 'cancelled'],
        'emailFiled' => ['email', 'filed'],
        'emailFilingRefused' => ['email', 'refused'],
    ];

    /** Characters allowed in an event-name segment; anything else becomes an underscore. */
    private static function segment(string $value): string
    {
        $clean = preg_replace('/[^a-z0-9]+/', '_', strtolower(preg_replace('/([a-z0-9])([A-Z])/', '$1_$2', $value) ?? '')) ?? '';
        $clean = trim($clean, '_');

        return $clean === '' ? 'unknown' : $clean;
    }

    private static function text(mixed $value): ?string
    {
        return $value === null || $value === '' ? null : (string) $value;
    }

    private static function stamp(?string $value): string
    {
        $time = $value ? strtotime($value . ' UTC') : false;

        return gmdate('Y-m-d\TH:i:s\Z', $time === false ? 0 : $time);
    }

    /**
     * @param array<string, mixed> $row
     * @return array<string, mixed>
     */
    public static function build(string $source, array $row): array
    {
        $row = array_intersect_key($row, array_flip(self::COLUMNS[$source] ?? []));
        $id = (string) ($row['id'] ?? '');
        $when = self::stamp(self::text($row['occurredAt'] ?? null) ?? self::text($row['createdAt'] ?? null));

        switch ($source) {
            case self::SOURCE_BUSINESS:
                $kind = (string) ($row['kind'] ?? '');
                [$area, $action] = self::BUSINESS_ACTION[$kind] ?? ['business', self::segment($kind)];
                $type = (string) ($row['entityType'] ?? '');

                return [
                    'ts' => $when,
                    'event' => 'erm.' . $area . '.' . self::segment($type) . '.' . $action,
                    'source' => $source,
                    'id' => $id,
                    'actor' => ['id' => self::text($row['actorId'] ?? null), 'name' => self::text($row['actorName'] ?? null)],
                    'object' => ['type' => $type, 'id' => self::text($row['recordId'] ?? null),
                        'name' => self::text($row['recordName'] ?? null)],
                    'detail' => ['rowCount' => isset($row['rowCount']) ? (int) $row['rowCount'] : null,
                        'detail' => self::text($row['detail'] ?? null)],
                ];

            case self::SOURCE_IDENTITY:
                $type = (string) ($row['recordType'] ?? '');

                return [
                    'ts' => $when,
                    'event' => 'erm.identity.' . self::segment($type) . '.' . self::segment((string) ($row['relationship'] ?? '')) . '.changed',
                    'source' => $source,
                    'id' => $id,
                    'actor' => ['id' => self::text($row['actorId'] ?? null), 'name' => self::text($row['actorName'] ?? null)],
                    'object' => ['type' => $type, 'id' => self::text($row['recordId'] ?? null), 'name' => null],
                    'detail' => ['relationship' => self::text($row['relationship'] ?? null),
                        'previous' => self::text($row['previousValue'] ?? null), 'new' => self::text($row['newValue'] ?? null)],
                ];

            case self::SOURCE_SECURITY:
                return [
                    'ts' => $when,
                    'event' => 'erm.security.user.' . self::segment((string) ($row['kind'] ?? '')),
                    'source' => $source,
                    'id' => $id,
                    'actor' => ['id' => self::text($row['actorId'] ?? null), 'name' => self::text($row['actorName'] ?? null)],
                    'object' => ['type' => 'User', 'id' => self::text($row['targetId'] ?? null),
                        'name' => self::text($row['targetName'] ?? null)],
                    'detail' => (object) [],
                ];

            case self::SOURCE_AUTH:
                $denied = !empty($row['isDenied']);

                return [
                    'ts' => $when,
                    'event' => 'erm.auth.signin.' . ($denied ? 'denied' : 'succeeded'),
                    'source' => $source,
                    'id' => $id,
                    'actor' => ['id' => null, 'name' => self::text($row['username'] ?? null)],
                    'object' => ['type' => 'User', 'id' => null, 'name' => self::text($row['username'] ?? null)],
                    'detail' => ['ipAddress' => self::text($row['ipAddress'] ?? null),
                        'denialReason' => $denied ? self::text($row['denialReason'] ?? null) : null],
                ];
        }

        throw new \InvalidArgumentException('Unknown event source.');
    }

    /** One JSON object and a newline: no pretty printing, no escaped slashes or unicode. */
    public static function encode(array $event): string
    {
        $line = json_encode($event, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE | JSON_INVALID_UTF8_SUBSTITUTE);

        if ($line === false) {
            throw new \RuntimeException('The event could not be encoded.');
        }

        return $line . "\n";
    }

    /** The file an event belongs to, by the event's own UTC day: erm-events-YYYY-MM-DD.jsonl */
    public static function fileName(array $event): string
    {
        return 'erm-events-' . substr((string) $event['ts'], 0, 10) . '.jsonl';
    }
}
