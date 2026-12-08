<?php

namespace Espo\Custom\Classes\Reports;

/** CRM-RPT-001: a report request that cannot be answered; the code is shown to the person in plain words by the page. */
final class ReportRefusal extends \RuntimeException
{
    public function __construct(private string $reason)
    {
        parent::__construct($reason);
    }

    public function reason(): string
    {
        return $this->reason;
    }
}
