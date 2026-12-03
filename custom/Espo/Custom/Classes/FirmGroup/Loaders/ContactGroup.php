<?php

namespace Espo\Custom\Classes\FirmGroup\Loaders;

use Espo\Core\FieldProcessing\Loader;
use Espo\Core\FieldProcessing\Loader\Params;
use Espo\ORM\Entity;
use Espo\ORM\EntityManager;

/**
 * CRM-FG-001: a contact's GroupID is its primary firm's group, read when the contact is read and never stored (the
 * fields are notStorable). A contact with no primary firm, or whose firm is independent, has none.
 *
 * @implements Loader<Entity>
 */
class ContactGroup implements Loader
{
    /** @var array<string, array{0: ?string, 1: ?string}> */
    private array $cache = [];

    public function __construct(private EntityManager $entityManager)
    {}

    public function process(Entity $entity, Params $params): void
    {
        $firmId = $entity->get('accountId');
        $groupId = null;
        $groupName = null;

        if (is_string($firmId) && $firmId !== '') {
            if (!isset($this->cache[$firmId])) {
                $firm = $this->entityManager->getEntityById('Account', $firmId);
                $id = $firm ? $firm->get('firmGroupId') : null;
                $group = is_string($id) && $id !== '' ? $this->entityManager->getEntityById('FirmGroup', $id) : null;
                $this->cache[$firmId] = $group ? [(string) $group->getId(), (string) $group->get('name')] : [null, null];
            }

            [$groupId, $groupName] = $this->cache[$firmId];
        }

        $entity->set(['groupId' => $groupId, 'groupName' => $groupName]);
    }
}
