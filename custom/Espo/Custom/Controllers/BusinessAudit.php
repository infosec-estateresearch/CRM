<?php

namespace Espo\Custom\Controllers;

/**
 * REST controller for the custom BusinessAudit scope (CRM-AUDIT). As for IdentityAudit and SecurityEvent, EspoCRM
 * does not route a custom entity without one. Writes are refused by Hooks/BusinessAudit/ProtectBusinessAudit.php.
 */
class BusinessAudit extends \Espo\Core\Templates\Controllers\Base
{
}
