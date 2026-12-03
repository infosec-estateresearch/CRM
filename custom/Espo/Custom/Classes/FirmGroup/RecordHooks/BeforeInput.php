<?php

namespace Espo\Custom\Classes\FirmGroup\RecordHooks;

use Espo\Core\Record\CreateParams;
use Espo\Core\Record\Hook\CreateHook;
use Espo\Core\Record\Hook\UpdateHook;
use Espo\Core\Record\UpdateParams;
use Espo\Custom\Classes\FirmGroup\FirmGroupGuard;
use Espo\ORM\Entity;

/** CRM-FG-001: membership is not part of a group's record input. */
class BeforeInput implements CreateHook, UpdateHook
{
    public function __construct(private FirmGroupGuard $guard)
    {}

    public function process(Entity $entity, CreateParams|UpdateParams $params): void
    {
        foreach (['membersIds', 'membersColumns', 'predecessorsIds'] as $attribute) {
            if ($entity->has($attribute)) {
                throw $this->guard->relationRefusal();
            }
        }
    }
}
