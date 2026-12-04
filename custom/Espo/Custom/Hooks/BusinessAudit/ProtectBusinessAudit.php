<?php

namespace Espo\Custom\Hooks\BusinessAudit;

use Espo\Core\Exceptions\Forbidden;
use Espo\Core\Hook\Hook\BeforeRemove;
use Espo\Core\Hook\Hook\BeforeSave;
use Espo\Custom\Classes\Audit\BusinessAuditor;
use Espo\ORM\Entity;
use Espo\ORM\Repository\Option\RemoveOptions;
use Espo\ORM\Repository\Option\SaveOptions;

/**
 * CRM-AUDIT: business audit records are written only by the server (BusinessAuditor sets a save option no API
 * request can carry) and are never edited or deleted through the application. Administrators bypass role ACL, not
 * hooks, so this binds them as well.
 */
class ProtectBusinessAudit implements BeforeSave, BeforeRemove
{
    public function beforeSave(Entity $entity, SaveOptions $options): void
    {
        if (!$entity->isNew()) {
            throw new Forbidden('Business audit records cannot be changed.');
        }

        if ($options->get(BusinessAuditor::WRITE_OPTION) !== true) {
            throw new Forbidden('Business audit records are written by ERm only.');
        }
    }

    public function beforeRemove(Entity $entity, RemoveOptions $options): void
    {
        throw new Forbidden('Business audit records cannot be deleted.');
    }
}
