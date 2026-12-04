<?php

namespace Espo\Custom\Controllers;

/**
 * REST controller for the custom SyncSource scope (CRM-SYNC-001). EspoCRM does not route a custom entity without one.
 * Writes are refused by Hooks/SyncSource/ProtectSyncSource.php; no business role has access (config/access/roles.json).
 */
class SyncSource extends \Espo\Core\Templates\Controllers\Base
{
}
