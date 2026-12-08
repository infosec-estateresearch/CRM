<?php

namespace Espo\Custom\Classes\Reports;

use DateTimeImmutable;
use DateTimeZone;

/**
 * CRM-RPT-001: date handling for the reports. A person types calendar dates in their own time zone; the platform stores
 * UTC. A range is inclusive of both typed days in that person's zone, a week starts on Monday, and a stored UTC instant is
 * turned into the person's local calendar day before it is bucketed. Pure.
 */
final class Period
{
    public static function date(mixed $value): ?string
    {
        if (!is_string($value) || !preg_match('/^(\d{4})-(\d{2})-(\d{2})$/', $value, $m)) {
            return null;
        }

        return checkdate((int) $m[2], (int) $m[3], (int) $m[1]) ? $value : null;
    }

    public static function zone(?string $name): DateTimeZone
    {
        return new DateTimeZone($name !== null && in_array($name, DateTimeZone::listIdentifiers(), true) ? $name : 'UTC');
    }

    /** The local calendar day (Y-m-d) of a stored UTC "Y-m-d H:i:s", or null. */
    public static function localDay(?string $utc, DateTimeZone $zone): ?string
    {
        if ($utc === null || $utc === '' || str_starts_with($utc, '0000')) {
            return null;
        }

        $d = DateTimeImmutable::createFromFormat('!Y-m-d H:i:s', $utc, new DateTimeZone('UTC'));

        return $d === false ? null : $d->setTimezone($zone)->format('Y-m-d');
    }

    public static function localTime(?string $utc, DateTimeZone $zone): ?string
    {
        if ($utc === null || $utc === '' || str_starts_with($utc, '0000')) {
            return null;
        }

        $d = DateTimeImmutable::createFromFormat('!Y-m-d H:i:s', $utc, new DateTimeZone('UTC'));

        return $d === false ? null : $d->setTimezone($zone)->format('Y-m-d H:i');
    }

    /** The Monday on or before the given day. */
    public static function weekStart(string $day): string
    {
        $d = new DateTimeImmutable($day, new DateTimeZone('UTC'));

        return $d->modify('-' . ((int) $d->format('N') - 1) . ' days')->format('Y-m-d');
    }

    /**
     * The UTC bounds of a local range, widened by two days each side. SQL uses this only to avoid reading everything; the
     * exact inclusion test is the local-day comparison done afterwards, so a zone change or DST edge cannot lose a row.
     *
     * @return array{0: string, 1: string}
     */
    public static function sqlWindow(string $from, string $to): array
    {
        $a = (new DateTimeImmutable($from, new DateTimeZone('UTC')))->modify('-2 days')->format('Y-m-d 00:00:00');
        $b = (new DateTimeImmutable($to, new DateTimeZone('UTC')))->modify('+3 days')->format('Y-m-d 00:00:00');

        return [$a, $b];
    }

    public static function inRange(?string $day, ?string $from, ?string $to): bool
    {
        if ($from === null && $to === null) {
            return true;
        }

        return $day !== null && ($from === null || $day >= $from) && ($to === null || $day <= $to);
    }
}
