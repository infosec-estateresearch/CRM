<?php

namespace Espo\Custom\Classes\EmailFiling;

/**
 * CRM-OUTLOOK-001: the one shape the filing service accepts, whatever carried it here (a synthetic .eml today, an Outlook
 * add-in later). Everything in it is asserted by the sender of the request: the service cannot tell a genuine message from
 * a made-up one, so authenticity rests on the named CRM user who files it (who is recorded and audited), never on this
 * content. Every field is validated and bounded here, from whichever adapter it came, so the service never sees an
 * unchecked value:
 *
 * - a canonical Message-ID (the local@domain without brackets), the key for "already filed";
 * - plain text only (HTML is reduced to text before it gets here; nothing active or markup is ever stored), bounded, with
 *   truncation recorded;
 * - no attachment or inline image content: only a count of how many were left out;
 * - addresses that are valid, bounded in number and length.
 */
final class MessageDocument
{
    public const MAX_TEXT_BYTES = 100000;
    public const MAX_SUBJECT = 255;
    public const MAX_ADDRESSES = 50;
    public const MAX_NAME = 100;
    public const TRUNCATION_NOTE = "\n\n[The rest of this email was longer than the CRM stores and was not filed.]";

    /**
     * @param list<array{address: string, name: string}> $to
     * @param list<array{address: string, name: string}> $cc
     */
    public function __construct(
        public readonly string $messageId,
        public readonly string $subject,
        public readonly string $fromAddress,
        public readonly string $fromName,
        public readonly array $to,
        public readonly array $cc,
        public readonly string $sentAt,
        public readonly string $text,
        public readonly bool $truncated,
        public readonly int $attachmentsIgnored,
        public readonly bool $htmlReduced,
        public readonly int $addressesDropped,
    ) {}

    /** The key every duplicate check uses: the canonical id, lower-cased, hashed. */
    public function key(): string
    {
        return hash('sha256', strtolower($this->messageId));
    }

    /** @return string the id without brackets and spaces, or '' when it is not a valid Message-ID */
    public static function canonicalMessageId(mixed $value): string
    {
        if (!is_string($value)) {
            return '';
        }

        $id = trim($value);

        if (str_starts_with($id, '<') && str_ends_with($id, '>')) {
            $id = substr($id, 1, -1);
        }

        $dot = "[A-Za-z0-9!#$%&'*+\\/=?^_`{|}~-]+(?:\\.[A-Za-z0-9!#$%&'*+\\/=?^_`{|}~-]+)*";
        $right = "(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*)";

        if (strlen($id) > 250 || !preg_match('/\A' . $dot . '@' . $right . '\z/D', $id)) {
            return '';
        }

        return $id;
    }

    /** A header-like single line: no control characters, bounded, valid UTF-8. */
    public static function line(mixed $value, int $max): string
    {
        $text = is_string($value) ? $value : '';

        if (!mb_check_encoding($text, 'UTF-8')) {
            $text = mb_convert_encoding($text, 'UTF-8', 'UTF-8');
        }

        $text = preg_replace('/[\x00-\x1F\x7F\x{200E}\x{200F}\x{202A}-\x{202E}\x{2066}-\x{2069}]+/u', ' ', $text) ?? '';
        $text = trim(preg_replace('/\s+/u', ' ', $text) ?? '');

        return mb_strlen($text, 'UTF-8') > $max ? rtrim(mb_substr($text, 0, $max, 'UTF-8')) : $text;
    }

    /** @return ?array{address: string, name: string} */
    public static function address(mixed $address, mixed $name): ?array
    {
        $email = is_string($address) ? trim($address) : '';

        if ($email === '' || strlen($email) > 254 || !filter_var($email, FILTER_VALIDATE_EMAIL) || preg_match('/[\x00-\x20\x7F]/', $email)) {
            return null;
        }

        return ['address' => $email, 'name' => self::line($name, self::MAX_NAME)];
    }

    /**
     * Plain text for storage: valid UTF-8, no control characters but the line break and the tab, bounded in bytes at a
     * character boundary. Returns [text, truncated].
     *
     * @return array{0: string, 1: bool}
     */
    public static function plainText(mixed $value): array
    {
        $text = is_string($value) ? $value : '';

        if (!mb_check_encoding($text, 'UTF-8')) {
            $text = mb_convert_encoding($text, 'UTF-8', 'UTF-8');
        }

        $text = str_replace(["\r\n", "\r"], "\n", $text);
        $text = preg_replace('/[\x00-\x08\x0B\x0C\x0E-\x1F\x7F\x{200E}\x{200F}\x{202A}-\x{202E}\x{2066}-\x{2069}]/u', '', $text) ?? '';
        $text = trim(preg_replace("/\n{4,}/", "\n\n\n", $text) ?? '');

        if (strlen($text) <= self::MAX_TEXT_BYTES) {
            return [$text, false];
        }

        return [rtrim(mb_strcut($text, 0, self::MAX_TEXT_BYTES, 'UTF-8')) . self::TRUNCATION_NOTE, true];
    }

    /** HTML to plain text: nothing that could run or load survives; the result is text and is stored as text. */
    public static function textFromHtml(string $html): string
    {
        $html = preg_replace('#<(script|style|head|template|noscript|object|embed|iframe|svg|math)\b[^>]*>.*?</\1\s*>#is', ' ', $html) ?? '';
        $html = preg_replace('#<!--.*?-->#s', ' ', $html) ?? '';
        $html = preg_replace('#<\s*br\s*/?\s*>#i', "\n", $html) ?? '';
        $html = preg_replace('#</\s*(p|div|li|tr|h[1-6]|blockquote|table|ul|ol)\s*>#i', "\n", $html) ?? '';
        $text = strip_tags($html);
        $text = html_entity_decode($text, ENT_QUOTES | ENT_HTML5, 'UTF-8');

        return preg_replace("/[ \t]+/", ' ', $text) ?? '';
    }

    /**
     * Builds a document from an array (the add-in path or a parsed message). Throws Refusal for anything invalid.
     *
     * @param array<string, mixed> $in
     */
    public static function fromArray(array $in): self
    {
        $id = self::canonicalMessageId($in['messageId'] ?? null);

        if ($id === '') {
            throw new Refusal(Refusal::MESSAGE_ID_INVALID);
        }

        $from = self::address($in['fromAddress'] ?? null, $in['fromName'] ?? '');

        if ($from === null) {
            throw new Refusal(Refusal::SENDER_INVALID);
        }

        $sent = $in['sentAt'] ?? null;
        $time = is_string($sent) && preg_match('/\A\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}(?:Z|\+00:00)?\z/', $sent) ? strtotime(str_replace('T', ' ', rtrim(substr($sent, 0, 19))) . ' UTC') : false;

        if ($time === false || $time < strtotime('1990-01-01 UTC') || $time > time() + 86400) {
            throw new Refusal(Refusal::DATE_INVALID);
        }

        $dropped = 0;
        $lists = [];

        foreach (['to', 'cc'] as $field) {
            $list = [];

            foreach (is_array($in[$field] ?? null) ? $in[$field] : [] as $item) {
                $item = is_array($item) ? $item : ['address' => $item];
                $one = self::address($item['address'] ?? null, $item['name'] ?? '');

                if ($one === null || count($list) >= self::MAX_ADDRESSES) {
                    $dropped++;

                    continue;
                }

                $list[strtolower($one['address'])] = $one;
            }

            $lists[$field] = array_values($list);
        }

        [$text, $cut] = self::plainText($in['text'] ?? '');
        $subject = self::line($in['subject'] ?? '', self::MAX_SUBJECT);

        return new self($id, $subject === '' ? '(no subject)' : $subject, $from['address'], $from['name'], $lists['to'], $lists['cc'],
            gmdate('Y-m-d H:i:s', $time), $text, $cut || !empty($in['truncated']), max(0, min(10000, (int) ($in['attachmentsIgnored'] ?? 0))),
            !empty($in['htmlReduced']), $dropped);
    }
}
