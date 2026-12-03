<?php

namespace Espo\Custom\Hooks\Opportunity;

use Espo\Core\Hook\Hook\BeforeRemove;
use Espo\Custom\Classes\Audit\BusinessAuditor;
use Espo\ORM\Entity;
use Espo\ORM\Repository\Option\RemoveOptions;

/**
 * CRM-AUDIT (A11): an enquiry is deleted (soft: the row stays, flagged deleted, and cleanup never removes it) only
 * with its audit record stored first. If the record cannot be stored the auditor refuses and nothing is deleted.
 * Who may delete is the role's delete level; this hook adds the record for everyone, administrators included
 * (they bypass role ACL, not hooks). Replaces CRM-ACC-001A's blanket refusal.
 */
class AuditDelete implements BeforeRemove
{
    public function __construct(private BusinessAuditor $auditor)
    {
    }

    public function beforeRemove(Entity $entity, RemoveOptions $options): void
    {
        $this->auditor->record(
            BusinessAuditor::KIND_ENQUIRY_DELETED,
            'Opportunity',
            (string) $entity->getId(),
            (string) $entity->get('name'),
            null
        );
    }
}
