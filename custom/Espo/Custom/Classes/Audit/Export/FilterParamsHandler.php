<?php

namespace Espo\Custom\Classes\Audit\Export;

use Espo\Tools\Export\Params;
use Espo\Tools\Export\Processor\Params as ProcessorParams;
use Espo\Tools\Export\ProcessorParamsHandler;

/**
 * CRM-AUDIT: carries the request's filter (the search conditions or the chosen ids) to the processor, which writes it
 * into the audit record. The platform gives a processor no access to the request, only to this handler.
 */
class FilterParamsHandler implements ProcessorParamsHandler
{
    public function handle(Params $params, ProcessorParams $processorParams): ProcessorParams
    {
        return $processorParams->withParam(AuditedProcessor::FILTER_PARAM, $this->filterJson($params));
    }

    public function filterJson(Params $params): string
    {
        $where = $params->getSearchParams()->getWhere();

        $json = json_encode(['where' => $where ? $where->getRaw() : null]);

        return $json === false ? '{}' : $json;
    }
}
