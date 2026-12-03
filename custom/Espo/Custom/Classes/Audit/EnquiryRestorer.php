<?php

namespace Espo\Custom\Classes\Audit;

use Espo\Core\Exceptions\Conflict;
use Espo\Core\Exceptions\NotFound;
use Espo\Core\Record\Deleted\DefaultRestorer;
use Espo\Core\Record\Deleted\Restorer;
use Espo\ORM\Entity;
use Espo\ORM\EntityManager;

/**
 * CRM-AUDIT (A11): restores a soft-deleted enquiry and stores its audit record in the same transaction, so that a
 * record that cannot be stored undoes the restoration. Used by the platform's own restore for administrators (record
 * definition `deletedRestorerClassName`) and by the guarded restore route of Controllers/Opportunity.php.
 *
 * @implements Restorer<Entity>
 */
class EnquiryRestorer implements Restorer
{
    public function __construct(
        private DefaultRestorer $defaultRestorer,
        private BusinessAuditor $auditor,
        private EntityManager $entityManager,
    ) {}

    public function restore(Entity $entity): void
    {
        $this->entityManager->getTransactionManager()->run(function () use ($entity): void {
            $this->defaultRestorer->restore($entity);

            $this->auditor->record(
                BusinessAuditor::KIND_ENQUIRY_RESTORED,
                'Opportunity',
                (string) $entity->getId(),
                (string) $entity->get('name'),
                null
            );
        });
    }

    /** @throws NotFound @throws Conflict */
    public function restoreById(string $id): void
    {
        $query = $this->entityManager->getQueryBuilder()->select()->from('Opportunity')
            ->where(['id' => $id])->withDeleted()->build();

        $entity = $this->entityManager->getRDBRepository('Opportunity')->clone($query)->findOne();

        if (!$entity) {
            throw new NotFound();
        }

        if ($entity->get('deleted') !== true) {
            throw new Conflict('The enquiry is not deleted.');
        }

        $this->restore($entity);
    }
}
