<?php

namespace Espo\Custom\Classes\Audit\Export;

use Espo\Tools\Export\Collection;
use Traversable;

/**
 * Hands the processor the platform's own export collection and counts the rows it yields. It does not call the
 * parent constructor: every method that reads the parent's state is overridden here (the processors only iterate).
 */
class CountingCollection extends Collection
{
    public int $count = 0;

    public function __construct(private Collection $inner)
    {
    }

    public function getIterator(): Traversable
    {
        foreach ($this->inner->getIterator() as $key => $entity) {
            $this->count++;

            yield $key => $entity;
        }
    }
}
