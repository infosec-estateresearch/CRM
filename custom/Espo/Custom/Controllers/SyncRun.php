<?php

namespace Espo\Custom\Controllers;

/**
 * REST controller for the custom SyncRun scope (CRM-SYNC-001). EspoCRM does not route a custom entity without one.
 * Writes are refused by Hooks/SyncRun/ProtectSyncRun.php; no business role has access (config/access/roles.json).
 */
class SyncRun extends \Espo\Core\Templates\Controllers\Base
{
}
