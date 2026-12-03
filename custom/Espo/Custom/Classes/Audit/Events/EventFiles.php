<?php

namespace Espo\Custom\Classes\Audit\Events;

use RuntimeException;

/**
 * CRM-AUDIT (structured event files): the files themselves. One file a day (erm-events-YYYY-MM-DD.jsonl), one JSON
 * event a line, appended under an exclusive lock, readable by the application's user and group only, and at most
 * RETAIN_FILES kept (the oldest are removed after a write). The cursor that says which rows have been written is a
 * small JSON file beside them. Plain files only: no network, nothing leaves the host (Graylog forwarding is post-MVP).
 */
class EventFiles
{
    public const RETAIN_FILES = 90;
    public const CURSOR_FILE = '.cursor.json';
    public const NAME_PATTERN = '/^erm-events-\d{4}-\d{2}-\d{2}\.jsonl$/';

    public function __construct(private string $directory)
    {}

    public function directory(): string
    {
        return $this->directory;
    }

    private function ensureDirectory(): void
    {
        if (!is_dir($this->directory) && !@mkdir($this->directory, 0750, true) && !is_dir($this->directory)) {
            throw new RuntimeException('The event directory could not be created.');
        }
    }

    /** @param array<string, string> $linesByFile file name => the lines to append (each already ends in a newline) */
    public function append(array $linesByFile): void
    {
        $this->ensureDirectory();

        foreach ($linesByFile as $name => $lines) {
            if (!preg_match(self::NAME_PATTERN, $name)) {
                throw new RuntimeException('Not an event file name.');
            }

            $path = $this->directory . '/' . $name;
            $isNew = !file_exists($path);

            if (@file_put_contents($path, $lines, FILE_APPEND | LOCK_EX) === false) {
                throw new RuntimeException('An event file could not be written.');
            }

            if ($isNew) {
                @chmod($path, 0640);
            }
        }
    }

    /** Removes the oldest files beyond RETAIN_FILES (by the date in the name). Returns the number removed. */
    public function prune(): int
    {
        $names = $this->files();
        $removed = 0;

        foreach (array_slice($names, 0, max(0, count($names) - self::RETAIN_FILES)) as $name) {
            if (@unlink($this->directory . '/' . $name)) {
                $removed++;
            }
        }

        return $removed;
    }

    /** @return string[] event file names, oldest first */
    public function files(): array
    {
        $names = [];

        foreach (@scandir($this->directory) ?: [] as $name) {
            if (preg_match(self::NAME_PATTERN, $name)) {
                $names[] = $name;
            }
        }

        sort($names);

        return $names;
    }

    /** @return array<string, array{at: string, ids: string[]}> */
    public function cursor(): array
    {
        $raw = @file_get_contents($this->directory . '/' . self::CURSOR_FILE);
        $data = $raw === false ? null : json_decode($raw, true);

        return is_array($data) ? $data : [];
    }

    /** @param array<string, array{at: string, ids: string[]}> $cursor */
    public function saveCursor(array $cursor): void
    {
        $this->ensureDirectory();
        $path = $this->directory . '/' . self::CURSOR_FILE;
        $temporary = $path . '.tmp';

        if (@file_put_contents($temporary, json_encode($cursor), LOCK_EX) === false || !@rename($temporary, $path)) {
            throw new RuntimeException('The event cursor could not be saved.');
        }

        @chmod($path, 0640);
    }
}
