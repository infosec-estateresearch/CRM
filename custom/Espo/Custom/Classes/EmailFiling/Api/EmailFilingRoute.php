<?php

namespace Espo\Custom\Classes\EmailFiling\Api;

use Espo\Core\Api\Action;
use Espo\Core\Api\Request;
use Espo\Core\Api\Response;
use Espo\Core\Api\ResponseComposer;
use Espo\Core\Exceptions\BadRequest;
use Espo\Core\Exceptions\Forbidden;
use Espo\Custom\Classes\EmailFiling\EmailFilingService;
use Espo\Custom\Classes\EmailFiling\EmlParser;
use Espo\Custom\Classes\EmailFiling\MessageDocument;
use Espo\Custom\Classes\EmailFiling\Refusal;
use Espo\Entities\User;

/**
 * CRM-OUTLOOK-001: the routes of email filing (Resources/routes.json). Only a named person's own session may use them: an
 * API account or a portal user is refused here before anything is read, and the service checks again. Every answer is one
 * of filed / already_filed / refused with a reason code; no message content is ever returned.
 *
 *   POST /EmailFiling/file       {enquiryId, eml: "<raw synthetic message>"}  or  {enquiryId, message: {...normalised...}}
 *   GET  /EmailFiling/enquiries  ?q=<name>   the enquiries the person may file against
 */
class EmailFilingRoute implements Action
{
    public function __construct(
        private EmailFilingService $service,
        private EmlParser $parser,
        private User $user,
    ) {}

    public function process(Request $request): Response
    {
        if ($this->user->isApi() || $this->user->isPortal()) {
            throw new Forbidden('Email filing is for signed-in staff.');
        }

        $action = (string) ($request->getRouteParam('action') ?? '');
        $method = strtoupper($request->getMethod());

        if ($action === 'enquiries' && $method === 'GET') {
            return ResponseComposer::json(['enquiries' => $this->service->enquiries($this->user, (string) ($request->getQueryParam('q') ?? ''))]);
        }

        if ($action !== 'file' || $method !== 'POST') {
            throw new BadRequest('Unknown email filing action.');
        }

        $body = json_decode((string) json_encode($request->getParsedBody()), true);
        $body = is_array($body) ? $body : [];
        $enquiryId = is_string($body['enquiryId'] ?? null) ? $body['enquiryId'] : '';

        try {
            if (is_string($body['eml'] ?? null) && !isset($body['message'])) {
                $document = $this->parser->parse($body['eml']);
            } elseif (is_array($body['message'] ?? null) && !isset($body['eml'])) {
                $document = MessageDocument::fromArray($body['message']);
            } else {
                throw new Refusal(Refusal::REQUEST_INVALID);
            }
        } catch (Refusal $refusal) {
            return ResponseComposer::json(['result' => 'refused', 'reason' => $refusal->reason()]);
        }

        return ResponseComposer::json($this->service->file($this->user, $enquiryId, $document));
    }
}
