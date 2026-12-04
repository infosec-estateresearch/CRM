<?php

namespace Espo\Custom\Classes\EmailFiling;

use RuntimeException;

/**
 * CRM-OUTLOOK-001: a filing that cannot go ahead, with a short code the screen turns into plain words. The code never
 * carries content from the message.
 */
class Refusal extends RuntimeException
{
    public const TOO_LARGE = 'too_large';
    public const PARSE_FAILED = 'parse_failed';
    public const TOO_COMPLEX = 'too_complex';
    public const MESSAGE_ID_INVALID = 'message_id_invalid';
    public const SENDER_INVALID = 'sender_invalid';
    public const DATE_INVALID = 'date_invalid';
    public const REQUEST_INVALID = 'request_invalid';
    public const ENQUIRY_UNAVAILABLE = 'enquiry_unavailable';
    public const CALLER_NOT_PERMITTED = 'caller_not_permitted';
    public const STORE_FAILED = 'store_failed';
    public const AUDIT_UNAVAILABLE = 'audit_unavailable';
    public const BUSY = 'busy';

    public function __construct(private string $reason)
    {
        parent::__construct($reason);
    }

    public function reason(): string
    {
        return $this->reason;
    }
}
