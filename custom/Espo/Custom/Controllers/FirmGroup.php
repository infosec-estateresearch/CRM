<?php

namespace Espo\Custom\Controllers;

/**
 * REST controller for the custom FirmGroup scope (CRM-FG-001). EspoCRM 10.0.12 does not route a custom entity
 * without one. Membership is not changed here: see Controllers/Account.php (moveToGroup).
 */
class FirmGroup extends \Espo\Core\Templates\Controllers\Base
{
}
