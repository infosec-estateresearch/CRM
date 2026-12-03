<?php

namespace Espo\Custom\Hooks\SecurityEvent;

use Espo\Core\Exceptions\Forbidden;
use Espo\Core\Hook\Hook\BeforeRemove;
use Espo\Core\Hook\Hook\BeforeSave;
use Espo\Custom\Classes\Security\SecurityAuditor;
use Espo\ORM\Entity;
use Espo\ORM\Repository\Option\RemoveOptions;
use Espo\ORM\Repository\Option\SaveOptions;

/**
 * CRM-ACC-001C (A17): security audit records are written only by the server (SecurityAuditor sets a save option no
 * API request can carry) and are never edited or deleted through the application. Administrators bypass role ACL,
 * not hooks, so this binds them as well.
 */
class ProtectSecurityEvent implements BeforeSave, BeforeRemove
{
    public function beforeSave(Entity $entity, SaveOptions $options): void
    {
        if (!$entity->isNew()) {
            throw new Forbidden('Security audit records cannot be changed.');
        }

        if ($options->get(SecurityAuditor::WRITE_OPTION) !== true) {
            throw new Forbidden('Security audit records are written by ERm only.');
        }
    }

    public function beforeRemove(Entity $entity, RemoveOptions $options): void
    {
        throw new Forbidden('Security audit records cannot be deleted.');
    }
}
