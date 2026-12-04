<?php

namespace Espo\Custom\Classes\Audit;

use Espo\Core\Exceptions\Forbidden;
use Espo\Entities\User;
use Espo\ORM\Entity;
use Espo\ORM\EntityManager;
use Throwable;

/**
 * CRM-AUDIT (A1, A3, A11): writes one BusinessAudit record for an export, an enquiry deletion or an enquiry
 * restoration: actor, UTC time, record type, record, row count and a short detail. The record is read back; if it
 * cannot be stored the caller is refused, so the action does not succeed without its record. Nothing secret is ever
 * passed in: callers give identifiers, names, counts and the filter the user typed. A scheduled export runs as the
 * system user; its record names the account that asked for it ($onBehalfOf).
 */
class BusinessAuditor
{
    public const ENTITY = 'BusinessAudit';
    public const WRITE_OPTION = 'businessAuditWrite';

    public const KIND_EXPORT = 'exportCompleted';
    public const KIND_ENQUIRY_DELETED = 'enquiryDeleted';
    public const KIND_ENQUIRY_RESTORED = 'enquiryRestored';

    private const DETAIL_LIMIT = 3900;

    public function __construct(
        private EntityManager $entityManager,
        private User $actor,
    ) {}

    public function record(
        string $kind,
        string $entityType,
        string $recordId,
        string $recordName,
        ?int $rowCount,
        string $detail = '',
        ?Entity $onBehalfOf = null
    ): void {
        $actorId = (string) ($onBehalfOf ? $onBehalfOf->getId() : $this->actor->getId());
        $actorName = (string) ($onBehalfOf ? $onBehalfOf->get('userName') : $this->actor->getUserName());

        try {
            if (strlen($detail) > self::DETAIL_LIMIT) {
                $detail = substr($detail, 0, self::DETAIL_LIMIT) . '...';
            }

            $audit = $this->entityManager->getNewEntity(self::ENTITY);

            $audit->set([
                'name' => $kind . ' ' . $entityType . ' ' . $recordId,
                'occurredAt' => gmdate('Y-m-d H:i:s'),
                'kind' => $kind,
                'actorId' => $actorId,
                'actorName' => $actorName,
                'entityType' => $entityType,
                'recordId' => $recordId,
                'recordName' => $recordName,
                'rowCount' => $rowCount,
                'detail' => $detail,
            ]);

            $this->entityManager->saveEntity($audit, [self::WRITE_OPTION => true]);

            $stored = $this->entityManager->getEntityById(self::ENTITY, $audit->getId());

            if (
                !$stored ||
                $stored->get('kind') !== $kind ||
                $stored->get('recordId') !== $recordId ||
                $stored->get('actorId') !== $actorId ||
                $stored->get('rowCount') !== $rowCount
            ) {
                throw new \RuntimeException('read-back differs');
            }
        } catch (Throwable) {
            throw new Forbidden('The business audit record could not be stored, so the action was refused.');
        }
    }
}
