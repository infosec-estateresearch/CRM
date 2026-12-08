<?php

namespace Espo\Custom\Classes\Reports;

/**
 * CRM-RPT-001: UK postcode area / district matching for the enquiry and meeting reports. A typed prefix is an area ("PE",
 * "NG": the letters before the first digit) or a district ("PE1", "EC1A"). A bare "N" must not match "NG1", and "PE1" must
 * not match "PE12", so matching is done on the outward code (the part before the space), never on the raw text prefix.
 * Pure: no database, no platform classes.
 */
final class Postcode
{
    /** @return string[]|null the upper-case tokens, or null when the text is empty or any token is not an area or district */
    public static function parseTokens(string $input): ?array
    {
        $parts = preg_split('/[\s,;]+/', strtoupper(trim($input)), -1, PREG_SPLIT_NO_EMPTY);

        if (!$parts || count($parts) > 20) {
            return null;
        }

        foreach ($parts as $part) {
            if (!preg_match('/^[A-Z]{1,2}([0-9][0-9A-Z]?)?$/', $part)) {
                return null;
            }
        }

        return array_values(array_unique($parts));
    }

    /** The outward code: the text before the space, or all but the last three characters of an unspaced full postcode. */
    public static function outward(string $postcode): string
    {
        $p = strtoupper(trim((string) preg_replace('/\s+/', ' ', $postcode)));

        if ($p === '') {
            return '';
        }

        if (str_contains($p, ' ')) {
            return explode(' ', $p, 2)[0];
        }

        return strlen($p) > 4 ? substr($p, 0, -3) : $p;
    }

    /** @param string[] $tokens from parseTokens() */
    public static function matches(?string $postcode, array $tokens): bool
    {
        if ($postcode === null) {
            return false;
        }

        $out = self::outward($postcode);

        if ($out === '') {
            return false;
        }

        foreach ($tokens as $token) {
            if (ctype_alpha($token)) {
                if (preg_match('/^' . $token . '[0-9]/', $out) === 1) {
                    return true;
                }

                continue;
            }

            if ($out === $token) {
                return true;
            }

            if (strlen($out) === strlen($token) + 1 && str_starts_with($out, $token) && ctype_alpha($out[-1])) {
                return true;
            }
        }

        return false;
    }

    /** The area (leading letters) of a postcode, for "by postcode area" totals; '' when there is none. */
    public static function area(?string $postcode): string
    {
        if ($postcode === null) {
            return '';
        }

        return preg_match('/^[A-Z]{1,2}(?=[0-9])/', self::outward($postcode), $m) === 1 ? $m[0] : '';
    }
}
