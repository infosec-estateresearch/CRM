<?php

namespace Espo\Custom\Classes\Audit\Export;

use Espo\Core\InjectableFactory;
use Espo\Tools\Export\Format\Xlsx\ParamsHandler as PlatformHandler;
use Espo\Tools\Export\Params;
use Espo\Tools\Export\Processor\Params as ProcessorParams;
use Espo\Tools\Export\ProcessorParamsHandler;

/** The platform's own spreadsheet handler first, then the filter for the audit record. */
class XlsxParamsHandler implements ProcessorParamsHandler
{
    public function __construct(private InjectableFactory $injectableFactory, private FilterParamsHandler $filter)
    {
    }

    public function handle(Params $params, ProcessorParams $processorParams): ProcessorParams
    {
        $processorParams = $this->injectableFactory->create(PlatformHandler::class)->handle($params, $processorParams);

        return $this->filter->handle($params, $processorParams);
    }
}
