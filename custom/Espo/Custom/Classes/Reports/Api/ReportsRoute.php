<?php

namespace Espo\Custom\Classes\Reports\Api;

use Espo\Core\Api\Action;
use Espo\Core\Api\Request;
use Espo\Core\Api\Response;
use Espo\Core\Api\ResponseComposer;
use Espo\Core\Exceptions\BadRequest;
use Espo\Core\Exceptions\Forbidden;
use Espo\Custom\Classes\Reports\ReportRefusal;
use Espo\Custom\Classes\Reports\ReportService;
use Espo\Entities\User;

/**
 * CRM-RPT-001: the routes of the Reports page (Resources/routes.json). Only a named person's own session may use them; an
 * API account or portal user is refused before anything is read. All three are GET and read-only (the export writes only its
 * audit record). A request that cannot be answered gets a 200 with {"refused": "<reason>"} so the page can say why in words.
 *
 *   GET /Reports/options
 *   GET /Reports/run?report=<id>&from=&to=&...      totals, plus detail rows when groupBy=none
 *   GET /Reports/detail?report=<id>&...             the underlying rows, for a drill-down
 *   GET /Reports/export?report=<id>&...             {filename, csv, rows}
 */
class ReportsRoute implements Action
{
    public function __construct(private ReportService $service, private User $user) {}

    public function process(Request $request): Response
    {
        if ($this->user->isApi() || $this->user->isPortal() || $this->user->isSystem()) {
            throw new Forbidden('Reports are for signed-in staff.');
        }

        $action = (string) ($request->getRouteParam('action') ?? '');

        if (strtoupper($request->getMethod()) !== 'GET' || !in_array($action, ['options', 'run', 'detail', 'export'], true)) {
            throw new BadRequest('Unknown report action.');
        }

        $query = [];

        foreach ($request->getQueryParams() as $k => $v) {
            if (is_string($k) && (is_string($v) || is_array($v))) {
                $query[$k] = $v;
            }
        }

        try {
            if ($action === 'options') {
                return ResponseComposer::json($this->service->options($this->user));
            }

            $report = is_string($query['report'] ?? null) ? $query['report'] : '';

            if ($action === 'export') {
                return ResponseComposer::json($this->service->export($this->user, $report, $query));
            }

            return ResponseComposer::json($this->service->run($this->user, $report, $query, $action === 'detail'));
        } catch (ReportRefusal $refusal) {
            return ResponseComposer::json(['refused' => $refusal->reason()]);
        }
    }
}
