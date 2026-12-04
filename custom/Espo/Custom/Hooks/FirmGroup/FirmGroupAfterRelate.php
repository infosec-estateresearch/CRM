<?php

namespace Espo\Custom\Hooks\FirmGroup;

use Espo\Core\Hook\Hook\AfterRelate;
use Espo\Custom\Classes\FirmGroup\FirmGroupGuard;
use Espo\ORM\Entity;
use Espo\ORM\Repository\Option\RelateOptions;

/** The backstop for code that relates through the ORM: the relation runs in a transaction, so this leaves nothing. */
class FirmGroupAfterRelate implements AfterRelate
{
    public static int $order = 1;

    public function __construct(private FirmGroupGuard $guard)
    {}

    public function afterRelate(
        Entity $entity,
        string $relationName,
        Entity $relatedEntity,
        array $columnData,
        RelateOptions $options
    ): void {
        throw $this->guard->relationRefusal();
    }
}
