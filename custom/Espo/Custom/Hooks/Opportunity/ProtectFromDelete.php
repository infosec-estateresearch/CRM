<?php

namespace Espo\Custom\Hooks\Opportunity;

use Espo\Core\Exceptions\Forbidden;
use Espo\Core\Hook\Hook\BeforeRemove;
use Espo\ORM\Entity;
use Espo\ORM\Repository\Option\RemoveOptions;

/**
 * CRM-ACC-001A item 2: no enquiry is deleted through the product by either user type until
 * CRM-AUDIT-001. Native administrators bypass role ACL, not hooks, so this refusal binds them too.
 */
class ProtectFromDelete implements BeforeRemove
{
    public function beforeRemove(Entity $entity, RemoveOptions $options): void
    {
        throw new Forbidden('Enquiries cannot be deleted.');
    }
}
