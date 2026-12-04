<?php

namespace Espo\Custom\Controllers;

use Espo\Core\Acl\Table;
use Espo\Core\Api\Request;
use Espo\Core\Exceptions\BadRequest;
use Espo\Core\Exceptions\Forbidden;
use Espo\Custom\Classes\Audit\EnquiryRestorer;
use Espo\Modules\Crm\Controllers\Opportunity as PlatformOpportunity;

/**
 * CRM-AUDIT (A11): the platform's restore of a deleted record answers administrators only. Here a user may restore a
 * deleted enquiry exactly when the role lets them delete one (both user types, CRM-AUDIT), through the restorer that
 * stores the audit record in the same transaction. Nothing else about the platform controller changes.
 */
class Opportunity extends PlatformOpportunity
{
    public function postActionRestoreDeleted(Request $request): bool
    {
        if (!$this->acl->checkScope('Opportunity', Table::ACTION_DELETE)) {
            throw new Forbidden();
        }

        $id = $request->getParsedBody()->id ?? null;

        if (!is_string($id) || $id === '') {
            throw new BadRequest();
        }

        $this->injectableFactory->create(EnquiryRestorer::class)->restoreById($id);

        return true;
    }
}
