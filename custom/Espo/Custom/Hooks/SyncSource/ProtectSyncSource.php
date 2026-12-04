<?php

namespace Espo\Custom\Hooks\SyncSource;

use Espo\Core\Exceptions\Forbidden;
use Espo\Core\Hook\Hook\BeforeRemove;
use Espo\Core\Hook\Hook\BeforeSave;
use Espo\Custom\Classes\Sync\SyncService;
use Espo\ORM\Entity;
use Espo\ORM\Repository\Option\RemoveOptions;
use Espo\ORM\Repository\Option\SaveOptions;

/** CRM-SYNC-001: the list of sources the processor offers is written only by the sync service and never deleted. */
class ProtectSyncSource implements BeforeSave, BeforeRemove
{
    public function beforeSave(Entity $entity, SaveOptions $options): void
    {
        if ($options->get(SyncService::WRITE_OPTION) !== true) {
            throw new Forbidden('Sync sources are written by ERm only.');
        }
    }

    public function beforeRemove(Entity $entity, RemoveOptions $options): void
    {
        throw new Forbidden('Sync sources cannot be deleted.');
    }
}
