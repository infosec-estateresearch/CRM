<?php

namespace Espo\Custom\Classes\FirmGroup\RecordHooks;

use Espo\Core\Record\DeleteParams;
use Espo\Core\Record\Hook\DeleteHook;
use Espo\Custom\Classes\FirmGroup\FirmGroupGuard;
use Espo\ORM\Entity;

class BeforeDelete implements DeleteHook
{
    public function __construct(private FirmGroupGuard $guard)
    {}

    public function process(Entity $entity, DeleteParams $params): void
    {
        throw $this->guard->removalRefusal();
    }
}
