<?php

namespace Espo\Custom\Classes\Identity;

use Espo\Core\Exceptions\Forbidden;
use stdClass;

/**
 * CRM-ACC-001B (item 2): refuses a mass update that carries an identity relationship or the identity
 * status of a firm, contact or enquiry. The platform's own field exclusion ignores such a field and
 * answers success; this answers 403 and changes nothing. All rules are in IdentityPolicy. It runs
 * for every caller: there is no administrator or service-account exemption.
 */
class MassUpdateGuard
{
    /**
     * @param ?stdClass $data the `data` of a mass action request: {values, actions}, or the older flat values
     * @throws Forbidden
     */
    public function refuse(string $entityType, ?stdClass $data): void
    {
        $attributes = [];

        if ($data !== null) {
            $values = $data->values ?? null;

            if ($values instanceof stdClass) {
                $attributes = array_keys(get_object_vars($values));
                $actions = $data->actions ?? null;

                if ($actions instanceof stdClass) {
                    $attributes = array_merge($attributes, array_keys(get_object_vars($actions)));
                }
            } else {
                $attributes = array_keys(get_object_vars($data));
            }
        }

        $protected = IdentityPolicy::massUpdateProtected($entityType, array_values(array_unique(
            array_map('strval', $attributes)
        )));

        if ($protected !== []) {
            throw new Forbidden(
                'Mass update cannot change identity relationships or the identity status: '
                . implode(', ', $protected) . '. Change them on one record at a time.'
            );
        }
    }
}
