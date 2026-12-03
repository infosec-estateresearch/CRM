<?php

namespace Espo\Custom\Hooks\Export;

use Espo\Core\Exceptions\Forbidden;
use Espo\Core\Hook\Hook\BeforeSave;
use Espo\Custom\Classes\Audit\Export\AuditedProcessor;
use Espo\Entities\User;
use Espo\ORM\Entity;
use Espo\ORM\Repository\Option\SaveOptions;
use Espo\Tools\Export\Params;

/**
 * CRM-AUDIT: a scheduled export runs later as the system user. When the platform stores the request (in the one
 * request that schedules it, run by the person who asked) this hook writes that person into the stored parameters, over
 * anything the client sent, so that the export's audit record names who asked for it.
 */
class BindRequester implements BeforeSave
{
    public function __construct(private User $user)
    {
    }

    public function beforeSave(Entity $entity, SaveOptions $options): void
    {
        if (!$entity->isNew()) {
            return;
        }

        $raw = $entity->get('params');
        $params = is_string($raw) ? unserialize(base64_decode($raw)) : null;

        if (!$params instanceof Params) {
            throw new Forbidden('The export request could not be read, so it was refused.');
        }

        $entity->set(
            'params',
            base64_encode(serialize($params->withParam(AuditedProcessor::REQUESTER_PARAM, (string) $this->user->getId())))
        );
    }
}
