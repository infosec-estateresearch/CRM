<?php

namespace Espo\Custom\Hooks\FirmGroup;

use Espo\Core\Hook\Hook\BeforeRemove;
use Espo\Custom\Classes\FirmGroup\FirmGroupGuard;
use Espo\ORM\Entity;
use Espo\ORM\Repository\Option\RemoveOptions;

class FirmGroupBeforeRemove implements BeforeRemove
{
    public function __construct(private FirmGroupGuard $guard)
    {}

    public function beforeRemove(Entity $entity, RemoveOptions $options): void
    {
        throw $this->guard->removalRefusal();
    }
}
