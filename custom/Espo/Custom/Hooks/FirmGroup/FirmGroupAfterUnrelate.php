<?php

namespace Espo\Custom\Hooks\FirmGroup;

use Espo\Core\Hook\Hook\AfterUnrelate;
use Espo\Custom\Classes\FirmGroup\FirmGroupGuard;
use Espo\ORM\Entity;
use Espo\ORM\Repository\Option\UnrelateOptions;

class FirmGroupAfterUnrelate implements AfterUnrelate
{
    public static int $order = 1;

    public function __construct(private FirmGroupGuard $guard)
    {}

    public function afterUnrelate(
        Entity $entity,
        string $relationName,
        Entity $relatedEntity,
        UnrelateOptions $options
    ): void {
        throw $this->guard->relationRefusal();
    }
}
