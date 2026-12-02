<?php

namespace Espo\Custom\Classes\Identity\Api;

use Espo\Core\Api\Action;
use Espo\Core\Api\Request;
use Espo\Core\Api\Response;
use Espo\Core\MassAction\Api\PostProcess;
use Espo\Custom\Classes\Identity\MassUpdateGuard;
use stdClass;

/**
 * CRM-ACC-001B (item 2): the route of POST /MassAction (resources/routes.json). The platform
 * schedules an "idle" mass action before it looks at the action class, so a refusal inside the
 * action would answer success with a job number and fail later. This route refuses first, for every
 * caller, then hands the request to the platform's own route.
 */
class PostMassAction implements Action
{
    public function __construct(
        private PostProcess $platform,
        private MassUpdateGuard $guard,
    ) {}

    public function process(Request $request): Response
    {
        $body = $request->getParsedBody();

        $entityType = $body->entityType ?? null;
        $action = $body->action ?? null;
        $data = $body->data ?? null;

        if (is_string($entityType) && $action === 'update') {
            $this->guard->refuse($entityType, $data instanceof stdClass ? $data : null);
        }

        return $this->platform->process($request);
    }
}
