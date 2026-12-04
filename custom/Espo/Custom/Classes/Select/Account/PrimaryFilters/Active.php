<?php

namespace Espo\Custom\Classes\Select\Account\PrimaryFilters;

use Espo\Core\Select\Primary\Filter;
use Espo\ORM\Query\Part\Condition as Cond;
use Espo\ORM\Query\SelectBuilder;

/**
 * CRM-UX-001: the firms a new contact may be placed at. A retired or superseded firm is not offered by the contact's
 * firm search or its Select window (the identity rules do not stop such a link on their own).
 */
class Active implements Filter
{
    public function apply(SelectBuilder $queryBuilder): void
    {
        $queryBuilder->where(Cond::or(
            Cond::equal(Cond::column('identityStatus'), 'active'),
            Cond::equal(Cond::column('identityStatus'), null)
        ));
    }
}
