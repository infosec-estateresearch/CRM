<?php

namespace Espo\Custom\Classes\FirmGroup\RecordHooks;

use Espo\Core\Record\Hook\LinkHook;
use Espo\Core\Record\Hook\UnlinkHook;
use Espo\Custom\Classes\FirmGroup\FirmGroupGuard;
use Espo\ORM\Entity;

/** CRM-FG-001: a group's members are changed only by moving a firm, never by a link or unlink from the group. */
class BeforeLink implements LinkHook, UnlinkHook
{
    public function __construct(private FirmGroupGuard $guard)
    {}

    public function process(Entity $entity, string $link, Entity $foreignEntity): void
    {
        throw $this->guard->relationRefusal();
    }
}
