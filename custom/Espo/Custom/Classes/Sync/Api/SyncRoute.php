<?php

namespace Espo\Custom\Classes\Sync\Api;

use Espo\Core\Api\Action;
use Espo\Core\Api\Request;
use Espo\Core\Api\Response;
use Espo\Core\Api\ResponseComposer;
use Espo\Core\Exceptions\BadRequest;
use Espo\Core\Exceptions\Forbidden;
use Espo\Custom\Classes\Sync\SyncService;
use Espo\Entities\User;

/**
 * CRM-SYNC-001: the routes of the manual Salesforce Sync (resources/routes.json). Two kinds of caller, checked here on
 * the server for every request whatever the screen shows:
 *
 * - an administrator (a person's account of the administrator type): the state, a preview, a confirmation, a cancel;
 * - the sync processor (an API account with the import role): claiming a run, reporting, and writing records.
 *
 * Nobody else, and neither kind may use the other's routes. Every answer is counts and codes: no record content.
 */
class SyncRoute implements Action
{
    private const ADMIN = ['state', 'preview', 'confirm', 'cancel'];
    private const PROCESSOR = ['claim', 'sources', 'previewresult', 'heartbeat', 'finish', 'item', 'deletedids'];

    public function __construct(
        private SyncService $service,
        private User $user,
    ) {}

    public function process(Request $request): Response
    {
        $action = (string) ($request->getRouteParam('action') ?? 'state');
        $method = strtoupper($request->getMethod());

        if (in_array($action, self::ADMIN, true)) {
            $this->requireAdministrator();
        } elseif (in_array($action, self::PROCESSOR, true)) {
            $this->requireProcessor();
        } else {
            throw new BadRequest('Unknown sync action.');
        }

        if (($action === 'state') !== ($method === 'GET')) {
            throw new BadRequest('Wrong method for this sync action.');
        }

        $body = json_decode((string) json_encode($request->getParsedBody()), true);
        $body = is_array($body) ? $body : [];
        $text = fn(string $key): string => is_string($body[$key] ?? null) ? $body[$key] : '';

        $data = match ($action) {
            'state' => $this->service->state(),
            'preview' => $this->service->requestPreview($this->user, $text('source'), $text('mode') ?: 'incremental'),
            'confirm' => $this->service->confirm($this->user, $text('previewId'), $text('previewDigest'),
                is_array($body['resolutions'] ?? null) ? $body['resolutions'] : []),
            'cancel' => $this->service->cancel($this->user, $text('runId')),
            'claim' => ['run' => $this->service->claim($this->user, $text('instance'))],
            'sources' => $this->publish($body),
            'previewresult' => $this->service->previewResult($text('runId'), $text('instance'), $body),
            'heartbeat' => $this->beat($text('runId'), $text('instance')),
            'finish' => $this->service->finish($text('runId'), $text('instance'), $body),
            'item' => $this->service->applyItem($text('runId'), $text('instance'), $body),
            'deletedids' => ['sfIds' => $this->service->deletedSfIds($text('entity'))],
        };

        return ResponseComposer::json($data);
    }

    /** @param array<string, mixed> $body @return array<string, mixed> */
    private function publish(array $body): array
    {
        $this->service->publishSources(is_array($body['sources'] ?? null) ? $body['sources'] : []);

        return ['ok' => true];
    }

    /** @return array<string, mixed> */
    private function beat(string $runId, string $instance): array
    {
        $this->service->heartbeat($runId, $instance);

        return ['ok' => true];
    }

    private function requireAdministrator(): void
    {
        if (!$this->user->isAdmin() || $this->user->isApi() || $this->user->isPortal()) {
            throw new Forbidden('Salesforce Sync is for administrators.');
        }
    }

    private function requireProcessor(): void
    {
        if (!$this->user->isApi() || $this->user->getUserName() !== SyncService::PROCESSOR_USER) {
            throw new Forbidden('Only the sync processor account may use this route.');
        }
    }
}
