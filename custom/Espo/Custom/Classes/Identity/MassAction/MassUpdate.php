<?php

namespace Espo\Custom\Classes\Identity\MassAction;

use Espo\Core\MassAction\Actions\MassUpdate as PlatformMassUpdate;
use Espo\Core\MassAction\Data;
use Espo\Core\MassAction\MassAction;
use Espo\Core\MassAction\Params;
use Espo\Core\MassAction\Result;
use Espo\Custom\Classes\Identity\MassUpdateGuard;
use Espo\Modules\Crm\Classes\MassAction\Opportunity\MassUpdate as EnquiryMassUpdate;

/**
 * CRM-ACC-001B (item 2): the mass update of firms, contacts and enquiries (recordDefs
 * massActions.update). It refuses a protected identity attribute, then runs the platform's own action
 * (for an enquiry, the Crm module's, which sets the probability from the stage). The request route
 * (PostMassAction) refuses first, so that a request queued for later is refused at once too; this
 * guard stays because a queued request or code can reach the action by another way.
 */
class MassUpdate implements MassAction
{
    public function __construct(
        private MassUpdateGuard $guard,
        private PlatformMassUpdate $platform,
        private EnquiryMassUpdate $enquiry,
    ) {}

    public function process(Params $params, Data $data): Result
    {
        $entityType = $params->getEntityType();

        $this->guard->refuse($entityType, $data->getRaw());

        return $entityType === 'Opportunity'
            ? $this->enquiry->process($params, $data)
            : $this->platform->process($params, $data);
    }
}
