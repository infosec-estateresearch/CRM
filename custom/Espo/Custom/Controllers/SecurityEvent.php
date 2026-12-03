<?php

namespace Espo\Custom\Controllers;

/**
 * REST controller for the custom SecurityEvent scope (CRM-ACC-001C). As for IdentityAudit, EspoCRM does not route
 * a custom entity without one. Writes are refused by Hooks/SecurityEvent/ProtectSecurityEvent.php.
 */
class SecurityEvent extends \Espo\Core\Templates\Controllers\Base
{
}
