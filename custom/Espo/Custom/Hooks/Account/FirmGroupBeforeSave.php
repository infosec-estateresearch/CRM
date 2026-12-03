<?php

namespace Espo\Custom\Hooks\Account;

use Espo\Core\Hook\Hook\BeforeSave;
use Espo\Custom\Classes\FirmGroup\FirmGroupGuard;
use Espo\ORM\Entity;
use Espo\ORM\Repository\Option\SaveOptions;

/** CRM-FG-001: before the identity audit (order 99), so a refused change leaves no audit record. */
class FirmGroupBeforeSave implements BeforeSave
{
    public static int $order = 98;

    public function __construct(private FirmGroupGuard $guard)
    {}

    public function beforeSave(Entity $entity, SaveOptions $options): void
    {
        $this->guard->checkFirmSave($entity, $options);
    }
}
