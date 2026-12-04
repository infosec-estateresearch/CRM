<?php

namespace Espo\Custom\Hooks\SyncRun;

use Espo\Core\Exceptions\Forbidden;
use Espo\Core\Hook\Hook\BeforeRemove;
use Espo\Core\Hook\Hook\BeforeSave;
use Espo\Custom\Classes\Sync\SyncService;
use Espo\ORM\Entity;
use Espo\ORM\Repository\Option\RemoveOptions;
use Espo\ORM\Repository\Option\SaveOptions;

/**
 * CRM-SYNC-001: sync run records are written only by the sync service (a save option no API request can carry), are
 * never edited once they have ended, and are never deleted. Administrators bypass role ACL, not hooks, so this
 * binds them as well; so is the sync processor, which can only move a run through the service's own rules.
 */
class ProtectSyncRun implements BeforeSave, BeforeRemove
{
    public function beforeSave(Entity $entity, SaveOptions $options): void
    {
        if ($options->get(SyncService::WRITE_OPTION) !== true) {
            throw new Forbidden('Sync runs are written by ERm only.');
        }

        if (!$entity->isNew() && in_array((string) $entity->getFetched('status'), SyncService::TERMINAL, true)) {
            throw new Forbidden('A sync run that has ended cannot be changed.');
        }
    }

    public function beforeRemove(Entity $entity, RemoveOptions $options): void
    {
        throw new Forbidden('Sync runs cannot be deleted.');
    }
}
