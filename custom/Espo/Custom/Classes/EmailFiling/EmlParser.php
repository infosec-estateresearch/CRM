<?php

namespace Espo\Custom\Classes\EmailFiling;

use ZBateson\MailMimeParser\MailMimeParser;
use Throwable;

/**
 * CRM-OUTLOOK-001: one adapter that turns a raw RFC 5322 message (a synthetic .eml today) into a MessageDocument. It
 * uses the MIME library the platform already ships and treats its input as hostile:
 *
 * - the size is checked before anything is parsed, and the number of MIME parts after;
 * - only the text/plain part is used; when there is none, the HTML part is reduced to text (scripts, styles, frames and
 *   every tag removed). HTML is never stored, nothing is fetched, nothing is executed;
 * - attachments and inline images are not read into the result: they are only counted, and the count is shown to the
 *   person who files the message;
 * - every value is passed through the same validation as any other adapter (MessageDocument::fromArray).
 */
class EmlParser
{
    public const MAX_BYTES = 1048576;
    public const MAX_PARTS = 200;

    public function parse(string $raw): MessageDocument
    {
        if (strlen($raw) > self::MAX_BYTES) {
            throw new Refusal(Refusal::TOO_LARGE);
        }

        if ($raw === '' || !str_contains(substr($raw, 0, 65536), ':')) {
            throw new Refusal(Refusal::PARSE_FAILED);
        }

        $stream = fopen('php://temp', 'r+');

        if ($stream === false) {
            throw new Refusal(Refusal::PARSE_FAILED);
        }

        fwrite($stream, $raw);
        rewind($stream);

        try {
            $message = (new MailMimeParser())->parse($stream, true);
            $parts = $message->getAllParts();

            if (count($parts) > self::MAX_PARTS) {
                throw new Refusal(Refusal::TOO_COMPLEX);
            }

            $ids = $message->getAllHeadersByName('Message-ID');

            if (count($ids) !== 1) {
                throw new Refusal(Refusal::MESSAGE_ID_INVALID);                // none, or several that could disagree
            }

            $from = $message->getHeader('From');
            $sender = $from && method_exists($from, 'getAddresses') ? ($from->getAddresses()[0] ?? null) : null;
            $date = $message->getHeader('Date');
            $when = $date && method_exists($date, 'getDateTime') ? $date->getDateTime() : null;
            $text = $message->getTextContent();
            $html = false;

            if (!is_string($text) || trim($text) === '') {
                $markup = $message->getHtmlContent();
                $text = is_string($markup) ? MessageDocument::textFromHtml($markup) : '';
                $html = is_string($markup) && trim($markup) !== '';
            }

            return MessageDocument::fromArray([
                'messageId' => $ids[0]->getValue(),
                'subject' => $message->getHeaderValue('Subject'),
                'fromAddress' => $sender ? $sender->getEmail() : null,
                'fromName' => $sender ? $sender->getName() : '',
                'to' => $this->addresses($message->getHeader('To')),
                'cc' => $this->addresses($message->getHeader('Cc')),
                'sentAt' => $when ? gmdate('Y-m-d H:i:s', $when->getTimestamp()) : null,
                'text' => $text,
                'attachmentsIgnored' => $message->getAttachmentCount(),
                'htmlReduced' => $html,
            ]);
        } catch (Refusal $refusal) {
            throw $refusal;
        } catch (Throwable) {
            throw new Refusal(Refusal::PARSE_FAILED);       // the library's message could carry content: never passed on
        } finally {
            fclose($stream);
        }
    }

    /** @return list<array{address: string, name: string}> */
    private function addresses(mixed $header): array
    {
        if (!$header || !method_exists($header, 'getAddresses')) {
            return [];
        }

        $out = [];

        foreach ($header->getAddresses() as $address) {
            $out[] = ['address' => $address->getEmail(), 'name' => $address->getName()];

            if (count($out) > MessageDocument::MAX_ADDRESSES + 20) {
                break;
            }
        }

        return $out;
    }
}
