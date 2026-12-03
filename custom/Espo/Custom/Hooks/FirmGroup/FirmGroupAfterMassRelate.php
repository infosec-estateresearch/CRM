<?php

namespace Espo\Custom\Hooks\FirmGroup;

use Espo\Core\Hook\Hook\AfterMassRelate;
use Espo\Custom\Classes\FirmGroup\FirmGroupGuard;
use Espo\ORM\Entity;
use Espo\ORM\Query\Select;
use Espo\ORM\Repository\Option\MassRelateOptions;

class FirmGroupAfterMassRelate implements AfterMassRelate
{
    public static int $order = 1;

    public function __construct(private FirmGroupGuard $guard)
    {}

    public function afterMassRelate(
        Entity $entity,
        string $relationName,
        Select $query,
        array $columnData,
        MassRelateOptions $options
    ): void {
        throw $this->guard->relationRefusal();
    }
}
