<?php

namespace Espo\Custom\Hooks\Contact;

use Espo\Core\Exceptions\Forbidden;
use Espo\Core\Hook\Hook\BeforeSave;
use Espo\Custom\Classes\Sync\SyncService;
use Espo\ORM\Entity;
use Espo\ORM\Repository\Option\SaveOptions;

/**
 * CRM-SYNC-001: the sync baseline (sfSyncBase, what was last imported from Salesforce) is written only by the Salesforce
 * Sync service, in the same save as the data it describes. Nobody, an administrator included, sets or changes it through
 * the application: it decides what a later sync treats as a local edit.
 */
class ProtectSyncBase implements BeforeSave
{
    public function beforeSave(Entity $entity, SaveOptions $options): void
    {
        if ($options->get(SyncService::WRITE_OPTION) === true) {
            return;
        }

        if ($entity->isNew() ? $entity->get('sfSyncBase') !== null : $entity->isAttributeChanged('sfSyncBase')) {
            throw new Forbidden('The Salesforce sync baseline is written by the sync only.');
        }
    }
}
