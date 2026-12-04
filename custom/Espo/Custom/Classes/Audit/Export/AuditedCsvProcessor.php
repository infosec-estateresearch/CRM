<?php

namespace Espo\Custom\Classes\Audit\Export;

use Espo\Tools\Export\Format\Csv\Processor as PlatformProcessor;

class AuditedCsvProcessor extends AuditedProcessor
{
    protected function platformProcessorClassName(): string
    {
        return PlatformProcessor::class;
    }

    protected function formatName(): string
    {
        return 'csv';
    }
}
