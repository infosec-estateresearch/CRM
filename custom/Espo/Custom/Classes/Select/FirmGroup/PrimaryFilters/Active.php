<?php

namespace Espo\Custom\Classes\Select\FirmGroup\PrimaryFilters;

use Espo\Core\Select\Primary\Filter;
use Espo\ORM\Query\Part\Condition as Cond;
use Espo\ORM\Query\SelectBuilder;

/** CRM-FG-001: the groups that take new members (the picker offers only these). */
class Active implements Filter
{
    public function apply(SelectBuilder $queryBuilder): void
    {
        $queryBuilder->where(Cond::equal(Cond::column('identityStatus'), 'active'));
    }
}
