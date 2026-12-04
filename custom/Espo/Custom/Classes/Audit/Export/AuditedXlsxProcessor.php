<?php

namespace Espo\Custom\Classes\Audit\Export;

use Espo\Tools\Export\Format\Xlsx\Processor as PlatformProcessor;

class AuditedXlsxProcessor extends AuditedProcessor
{
    protected function platformProcessorClassName(): string
    {
        return PlatformProcessor::class;
    }

    protected function formatName(): string
    {
        return 'xlsx';
    }
}
