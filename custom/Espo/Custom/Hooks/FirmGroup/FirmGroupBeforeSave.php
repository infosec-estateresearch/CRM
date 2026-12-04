<?php

namespace Espo\Custom\Hooks\FirmGroup;

use Espo\Core\Hook\Hook\BeforeSave;
use Espo\Custom\Classes\FirmGroup\FirmGroupGuard;
use Espo\ORM\Entity;
use Espo\ORM\Repository\Option\SaveOptions;

class FirmGroupBeforeSave implements BeforeSave
{
    public static int $order = 98;

    public function __construct(private FirmGroupGuard $guard)
    {}

    public function beforeSave(Entity $entity, SaveOptions $options): void
    {
        $this->guard->checkGroupSave($entity);
    }
}
