<?php

namespace Espo\Custom\Classes\Security\Api;

use Espo\Core\Api\Action;
use Espo\Core\Api\Request;
use Espo\Core\Api\Response;
use Espo\Core\Exceptions\Forbidden;

/**
 * CRM-ACC-001C (item 4): the platform's routes that mail a password, or a link that sets a password without the
 * current one, are switched off for everyone. A new or forgotten password is issued by an administrator in the
 * Administration screens (native Generate) and shown once; the last administrator is recovered from the server
 * console (docs/ACCESS.md). The platform's own settings that switch recovery off are applied as well; this route
 * answers the same way whatever those settings are.
 */
class RouteDisabled implements Action
{
    public function process(Request $request): Response
    {
        throw new Forbidden('Password routes that send a password or a link are not used by this application.');
    }
}
