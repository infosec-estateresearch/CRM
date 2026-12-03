<?php

namespace Espo\Custom\Classes\Audit\Export;

use Espo\Core\Exceptions\Forbidden;
use Espo\Core\InjectableFactory;
use Espo\Custom\Classes\Audit\BusinessAuditor;
use Espo\Entities\User;
use Espo\ORM\EntityManager;
use Espo\Tools\Export\Collection;
use Espo\Tools\Export\Processor;
use Espo\Tools\Export\Processor\Params;
use Psr\Http\Message\StreamInterface;

/**
 * CRM-AUDIT (A3): every export, whatever its route (a direct request, a scheduled one, any format), reaches the
 * platform's processor for its format through this class. It lets the platform's own processor build the file and
 * counts its rows, then stores the audit record BEFORE the file is returned: the platform saves the attachment only
 * after the processor returns, so if the record cannot be stored no file exists and the export fails. Exactly one
 * record is written for each export that delivered a file.
 */
abstract class AuditedProcessor implements Processor
{
    public const FILTER_PARAM = 'erAuditFilter';
    public const REQUESTER_PARAM = 'erRequestedById';

    public function __construct(
        private InjectableFactory $injectableFactory,
        private BusinessAuditor $auditor,
        private User $user,
        private EntityManager $entityManager,
    ) {}

    /** @return class-string<Processor> */
    abstract protected function platformProcessorClassName(): string;

    abstract protected function formatName(): string;

    public function process(Params $params, Collection $collection): StreamInterface
    {
        $requester = $this->requester($params);

        $counting = new CountingCollection($collection);

        $stream = $this->injectableFactory
            ->create($this->platformProcessorClassName())
            ->process($params, $counting);

        $filter = $params->getParam(self::FILTER_PARAM);

        $detail = json_encode([
            'format' => $this->formatName(),
            'fields' => count($params->getAttributeList()),
            'filter' => is_string($filter) ? json_decode($filter, true) : null,
        ]);

        $this->auditor->record(
            BusinessAuditor::KIND_EXPORT,
            $params->getEntityType(),
            '',
            (string) $params->getFileName(),
            $counting->count,
            $detail === false ? '' : $detail,
            $requester
        );

        return $stream;
    }

    /**
     * A direct export runs as the person who asked. A scheduled one runs as the system user, so its requester is the
     * one Hooks/Export/BindRequester.php wrote into the request when it was scheduled (a client cannot set it: that
     * hook overwrites it, and a direct export ignores it). An export that cannot be attributed is refused before any
     * file is built.
     */
    private function requester(Params $params): ?\Espo\ORM\Entity
    {
        if (!$this->user->isSystem()) {
            return null;
        }

        $id = $params->getParam(self::REQUESTER_PARAM);
        $requester = is_string($id) && $id !== '' ? $this->entityManager->getEntityById('User', $id) : null;

        if (!$requester) {
            throw new Forbidden('The scheduled export has no requester, so it was refused.');
        }

        return $requester;
    }
}
