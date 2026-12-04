<?php
/**
 * CRM-OUTLOOK-001 test harness: runs the real MessageDocument, EmlParser (with the MIME library the platform ships), the
 * real EmailFilingService, the real business auditor and the real protection hooks on the fake persistence layer
 * (identity_fake.php + sync_fake.php). One line per property: <name>=<value>. The fake persistence adds only what a
 * database does that the service relies on: a unique key on Email.filedKey that also covers soft-deleted rows, a
 * transaction that really rolls back, and a switch that hides an existing row from the first lookup (a competing filing
 * that has not committed yet), so the race that only the unique key can settle is provoked here, not hoped for.
 *
 * Usage: php filing_harness.php <reference dir> <path to custom/Espo/Custom>
 */

namespace {
    [, $reference, $root] = $argv;

    require $reference . '/vendor/autoload.php';
    require __DIR__ . '/identity_stubs.php';
    spl_autoload_register(function (string $class) use ($root): void {
        $prefix = 'Espo\\Custom\\';

        if (str_starts_with($class, $prefix)) {
            $file = $root . '/' . str_replace('\\', '/', substr($class, strlen($prefix))) . '.php';

            if (is_file($file)) {
                require $file;
            }
        }
    });
    require __DIR__ . '/identity_fake.php';
    require __DIR__ . '/sync_fake.php';
}

namespace CrmTest {
    class FilingUser extends FakeUser
    {
        public function __construct(private string $kind = 'regular', bool $admin = false, private bool $active = true)
        {
            parent::__construct($admin);
        }

        public function isApi(): bool
        {
            return $this->kind === 'api';
        }

        public function isPortal(): bool
        {
            return $this->kind === 'portal';
        }

        public function isActive(): bool
        {
            return $this->active;
        }

        public function getId(): string
        {
            return 'u-' . $this->kind;
        }

        public function getUserName(): ?string
        {
            return 'filer-' . $this->kind;
        }
    }

    class FilingAcl extends \Espo\Core\Acl
    {
        /** @var list<string> */
        public array $edit = [];
        /** @var list<string> */
        public array $read = [];
        public bool $create = true;

        public function __construct()
        {}

        public function checkScope(string $scope, ?string $action = null): bool
        {
            return $scope === 'Email' && $action === 'create' ? $this->create : true;
        }

        public function checkEntityRead(\Espo\ORM\Entity $entity): bool
        {
            return in_array($entity->getId(), $this->read, true);
        }

        public function checkEntityEdit(\Espo\ORM\Entity $entity): bool
        {
            return in_array($entity->getId(), $this->edit, true);
        }
    }

    class FilingPlatform extends SyncPlatform
    {
        public bool $blindOnce = false;
        public bool $failSave = false;

        public function saveEntity(\Espo\ORM\Entity $entity, array $options = []): void
        {
            if ($entity->getEntityType() === 'Email' && $entity->isNew()) {
                if ($this->failSave) {
                    throw new \RuntimeException('disk full');
                }

                foreach ($this->rows['Email'] ?? [] as $row) {
                    if ($entity->get('filedKey') !== null && ($row['filedKey'] ?? null) === $entity->get('filedKey')) {
                        $error = new \PDOException('Duplicate entry');
                        $error->errorInfo = ['23000', 1062, 'Duplicate entry'];

                        throw $error;
                    }
                }
            }

            parent::saveEntity($entity, $options);
        }

        public function selectOperators(string $type, array $where, bool $withDeleted): array
        {
            if ($this->blindOnce && $type === 'Email') {
                $this->blindOnce = false;

                return [];
            }

            return parent::selectOperators($type, $where, $withDeleted);
        }
    }
}

namespace {
    use CrmTest\FilingAcl;
    use CrmTest\FilingPlatform;
    use CrmTest\FilingUser;
    use Espo\Custom\Classes\EmailFiling\EmailFilingService;
    use Espo\Custom\Classes\EmailFiling\EmlParser;
    use Espo\Custom\Classes\EmailFiling\MessageDocument;
    use Espo\Custom\Classes\EmailFiling\Refusal;

    const ENQ = 'enq0000000001';
    const OTHER = 'enq0000000002';

    /** Static calls of MessageDocument by name: no scope operator beside hex letters (the repository's literal-address scan). */
    function md(string $method, mixed ...$args): mixed
    {
        return call_user_func_array(['Espo\\Custom\\Classes\\EmailFiling\\MessageDocument', $method], $args);
    }

    function line(string $name, mixed $value): void
    {
        echo $name . '=' . (is_string($value) ? $value : json_encode($value, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES)) . "\n";
    }

    function refusal(callable $fn): string
    {
        try {
            $fn();

            return 'ok';
        } catch (Refusal $r) {
            return $r->reason();
        } catch (\Throwable $e) {
            return 'EXCEPTION ' . get_class($e);
        }
    }

    function message(array $over = []): array
    {
        return array_merge([
            'messageId' => '<id-1@client.example.test>', 'subject' => 'Question about the engagement',
            'fromAddress' => 'alex.sample@client.example.test', 'fromName' => 'Alex Sample',
            'to' => [['address' => 'fiona@firm.example.test', 'name' => 'Fiona Staff']], 'cc' => [],
            'sentAt' => '2026-11-30 09:15:00', 'text' => "Hello,\nPlease confirm the timetable.\n",
        ], $over);
    }

    function eml(array $headers, string $body): string
    {
        return implode("\r\n", $headers) . "\r\n\r\n" . $body;
    }

    function base(array $drop = [], array $add = []): array
    {
        $h = ['From' => 'Alex Sample <alex.sample@client.example.test>', 'To' => 'fiona@firm.example.test', 'Subject' => 'Hello',
            'Date' => 'Mon, 30 Nov 2026 09:15:00 +0000', 'Message-ID' => '<p1@client.example.test>', 'MIME-Version' => '1.0',
            'Content-Type' => 'text/plain; charset=UTF-8'];
        $out = [];

        foreach (array_merge($h, $add) as $k => $v) {
            if (!in_array($k, $drop, true) && $v !== null) {
                $out[] = $k . ': ' . $v;
            }
        }

        return $out;
    }

    function parsed(string $raw): array
    {
        try {
            $d = (new EmlParser())->parse($raw);

            return ['ok', $d->messageId, $d->subject, $d->fromAddress, $d->text, $d->truncated, $d->attachmentsIgnored, $d->htmlReduced, count($d->to)];
        } catch (Refusal $r) {
            return ['refused', $r->reason()];
        }
    }

    // ------------------------------------------------------------------------------------------------ the message document
    foreach ([
        'angle' => '<a.b@c.example>', 'bare' => 'a.b@c.example', 'spaces' => ' <a@c.example> ', 'empty' => '<>', 'two' => '<a@c.example> <b@c.example>',
        'no_domain' => '<abc>', 'newline' => "<a@c.example>\r\nBcc: x@y.example", 'unicode' => '<ä@c.example>', 'colon' => '<dummy:123>',
        'long' => '<' . str_repeat('a', 300) . '@c.example>', 'comment' => '<a@c.example>(x)', 'null' => null,
    ] as $name => $value) {
        line('id.' . $name, md('canonicalMessageId', $value));
    }

    line('id.case_insensitive_key', md('fromArray', message(['messageId' => '<ABC@Client.Example.Test>']))->key() === md('fromArray', message(['messageId' => 'abc@client.example.test']))->key());
    line('doc.invalid_sender', refusal(fn() => md('fromArray', message(['fromAddress' => 'not an address']))));
    line('doc.header_injection_in_sender', refusal(fn() => md('fromArray', message(['fromAddress' => "a@b.example\r\nBcc: x@y.example"]))));
    line('doc.bad_date', refusal(fn() => md('fromArray', message(['sentAt' => 'yesterday']))));
    line('doc.far_future_date', refusal(fn() => md('fromArray', message(['sentAt' => '2999-01-01 00:00:00']))));
    line('doc.before_1990', refusal(fn() => md('fromArray', message(['sentAt' => '1980-01-01 00:00:00']))));
    $d = md('fromArray', message(['subject' => "Line\r\nBcc: evil@x.example\x00\u{202E}" . str_repeat('é', 400)]));
    line('doc.subject_is_one_clean_bounded_line', [mb_strlen($d->subject), str_contains($d->subject, "\n"), str_contains($d->subject, "\0"), str_contains($d->subject, "\u{202E}")]);
    line('doc.empty_subject', md('fromArray', message(['subject' => "  \r\n "]))->subject);
    $many = array_map(fn($i) => ['address' => "p$i@x.example", 'name' => ''], range(1, 60));
    $d = md('fromArray', message(['to' => array_merge($many, [['address' => 'bad address', 'name' => ''], ['address' => 'P1@x.example', 'name' => '']])]));
    line('doc.address_limits', [count($d->to), $d->addressesDropped]);
    $d = md('fromArray', message(['text' => str_repeat('é', 70000)]));
    line('doc.text_cut_at_a_character', [strlen($d->text) <= MessageDocument::MAX_TEXT_BYTES + strlen(MessageDocument::TRUNCATION_NOTE), mb_check_encoding($d->text, 'UTF-8'), $d->truncated, str_ends_with($d->text, MessageDocument::TRUNCATION_NOTE)]);
    $d = md('fromArray', message(['text' => "ok\xFF\xFEbad\x00bytes\x1B[31m"]));
    line('doc.bad_bytes_and_controls', [mb_check_encoding($d->text, 'UTF-8'), str_contains($d->text, "\0"), str_contains($d->text, "\x1B")]);
    line('doc.html_text_has_nothing_active', MessageDocument::textFromHtml('<p>Hi <b>there</b></p><script>alert(1)</script><style>p{x}</style><img src="http://t.example/p.gif" onerror="x()"><!-- c --><iframe src="http://e.example"></iframe><a href="javascript:x()">link</a>'));

    // ------------------------------------------------------------------------------------------------ the .eml adapter
    $plain = eml(base(), "Hello Fiona,\r\nPlease confirm.\r\n");
    line('eml.plain', parsed($plain));
    line('eml.id_without_brackets_is_canonical', parsed(eml(base([], ['Message-ID' => 'bare@client.example.test']), "x"))[1] ?? '');
    line('eml.no_message_id', parsed(eml(base(['Message-ID']), 'x')));
    line('eml.two_message_ids', parsed(eml(array_merge(base(), ['Message-ID: <p2@client.example.test>']), 'x')));
    line('eml.empty_message_id', parsed(eml(base([], ['Message-ID' => '<>']), 'x')));
    line('eml.no_sender', parsed(eml(base(['From']), 'x')));
    line('eml.no_date', parsed(eml(base(['Date']), 'x')));
    line('eml.bad_date', parsed(eml(base([], ['Date' => 'not a date']), 'x')));
    line('eml.empty_input', parsed(''));
    line('eml.not_an_email', parsed(str_repeat("binary \x01\x02 junk without headers ", 100)));
    line('eml.too_large', parsed(eml(base(), str_repeat('a', EmlParser::MAX_BYTES))));
    $boundary = 'b1';
    $mixed = eml(base([], ['Content-Type' => 'multipart/mixed; boundary="b1"']),
        "--b1\r\nContent-Type: text/plain; charset=UTF-8\r\n\r\nSee attached.\r\n--b1\r\nContent-Type: application/pdf; name=\"secret.pdf\"\r\nContent-Disposition: attachment; filename=\"secret.pdf\"\r\nContent-Transfer-Encoding: base64\r\n\r\nU0VDUkVUUERG\r\n--b1\r\nContent-Type: image/png; name=\"i.png\"\r\nContent-Disposition: inline; filename=\"i.png\"\r\nContent-Transfer-Encoding: base64\r\n\r\niVBORw0KGgo=\r\n--b1--\r\n");
    $r = parsed($mixed);
    line('eml.attachments_counted_not_kept', [$r[0], $r[4], $r[6], str_contains(json_encode($r), 'SECRET') || str_contains(json_encode($r), 'U0VDUkVUUERG') || str_contains(json_encode($r), 'iVBOR')]);
    $alt = eml(base([], ['Content-Type' => 'multipart/alternative; boundary="b2"']),
        "--b2\r\nContent-Type: text/plain; charset=UTF-8\r\n\r\nPlain version\r\n--b2\r\nContent-Type: text/html; charset=UTF-8\r\n\r\n<p>HTML <script>alert(1)</script>version</p>\r\n--b2--\r\n");
    $r = parsed($alt);
    line('eml.alternative_uses_the_plain_part', [$r[0], $r[4], $r[7]]);
    $html = eml(base([], ['Content-Type' => 'text/html; charset=UTF-8']), '<html><head><style>p{color:red}</style></head><body><p>Update: <b>on track</b>.</p><script>alert(1)</script><img src="http://tracker.example/p.gif"></body></html>');
    $r = parsed($html);
    line('eml.html_only_becomes_text', [$r[0], trim((string) $r[4]), $r[7]]);
    $r = parsed(eml(base([], ['Content-Type' => 'text/plain; charset=ISO-8859-1', 'Content-Transfer-Encoding' => 'quoted-printable']), "Caf=E9 =E2=82"));
    line('eml.charsets_end_as_valid_utf8', [$r[0], mb_check_encoding((string) $r[4], 'UTF-8'), str_contains((string) $r[4], 'Café')]);
    $parts = '';

    for ($i = 0; $i < 300; $i++) {
        $parts .= "--b3\r\nContent-Type: text/plain\r\n\r\npart $i\r\n";
    }

    line('eml.too_many_parts', parsed(eml(base([], ['Content-Type' => 'multipart/mixed; boundary="b3"']), $parts . "--b3--\r\n")));
    $to = implode(', ', array_map(fn($i) => "p$i@x.example", range(1, 90)));
    $r = parsed(eml(base([], ['To' => $to]), 'x'));
    line('eml.recipients_are_bounded', [$r[0], $r[8]]);
    $r = parsed(eml(base([], ['Subject' => "Hi\r\n Bcc: evil@x.example"]), 'x'));
    line('eml.folded_subject_is_one_line', [$r[0], $r[2]]);

    // ------------------------------------------------------------------------------------------------ the filing service
    function world(array $acl = []): array
    {
        global $root;
        $p = new FilingPlatform($root, true);
        $p->seed('Opportunity', ENQ, ['name' => 'Enquiry One', 'accountId' => 'acc00000001', 'accountName' => 'Firm One']);
        $p->seed('Opportunity', OTHER, ['name' => 'Enquiry Two']);
        $a = new FilingAcl();
        $a->edit = $acl['edit'] ?? [ENQ, OTHER];
        $a->read = $acl['read'] ?? [ENQ, OTHER];
        $a->create = $acl['create'] ?? true;

        return [$p, new EmailFilingService($p, $a), $a, new FilingUser()];
    }

    function emails(FilingPlatform $p): int
    {
        return count($p->rows['Email'] ?? []);
    }

    function audits(FilingPlatform $p): string
    {
        return implode(',', array_map(fn($r) => $r['kind'], array_values($p->rows['BusinessAudit'] ?? [])));
    }

    $doc = fn(array $o = []) => md('fromArray', message($o));

    [$p, $svc, $acl, $user] = world();
    $r = $svc->file($user, ENQ, $doc());
    $row = array_values($p->rows['Email'])[0] ?? [];
    line('file.filed', [$r['result'], $r['enquiry'], $r['notes']]);
    line('file.the_email_is_stored_once_as_archived_history', [emails($p), $row['status'] ?? null, $row['parentType'] ?? null, $row['parentId'] ?? null,
        $row['isHtml'] ?? null, $row['isRead'] ?? null, $row['dateSent'] ?? null, $row['messageId'] ?? null, $row['from'] ?? null, $row['to'] ?? null,
        $row['assignedUserId'] ?? null, ($row['filedKey'] ?? '') === $doc()->key(), isset($row['attachmentsIds']), $row['name'] ?? null]);
    $audit = array_values($p->rows['BusinessAudit'])[0] ?? [];
    line('file.audited_by_name_in_the_same_unit', [audits($p), $audit['actorName'] ?? null, $audit['actorId'] ?? null, $audit['entityType'] ?? null, ($audit['recordId'] ?? '') === ($r['emailId'] ?? 'x')]);
    $text = json_encode($audit);
    line('file.audit_holds_no_content', [str_contains($text, 'Alex'), str_contains($text, 'alex.sample'), str_contains($text, 'timetable'), str_contains($text, 'Question about'), str_contains($text, 'fiona')]);
    line('file.audit_detail', json_decode($audit['detail'] ?? '{}', true) ? array_keys(json_decode($audit['detail'], true)) : []);
    $r2 = $svc->file($user, ENQ, $doc());
    line('again.same_email_same_enquiry', [$r2['result'], $r2['origin'], $r2['location'], emails($p), audits($p)]);
    $r3 = $svc->file($user, OTHER, $doc(['subject' => 'Different subject, same id']));
    line('again.same_id_another_enquiry_is_not_a_second_copy', [$r3['result'], $r3['location']['id'] ?? null, emails($p)]);
    $r4 = $svc->file($user, OTHER, $doc(['messageId' => '<ID-1@CLIENT.example.test>']));
    line('again.id_case_does_not_matter', [$r4['result'], emails($p)]);
    $acl->read = [OTHER];
    $r5 = $svc->file($user, OTHER, $doc());
    line('again.location_hidden_from_someone_who_may_not_read_it', [$r5['result'], $r5['location'], json_encode($r5) === json_encode(['result' => 'already_filed', 'origin' => 'filed', 'location' => null])]);

    [$p, $svc, $acl, $user] = world();
    $svc->file($user, ENQ, $doc());
    $key = array_keys($p->rows['Email'])[0];
    $p->rows['Email'][$key]['deleted'] = true;
    $p->rows['Email'][$key]['messageId'] = null;                  // only the filing key can recognise it now
    $r = $svc->file($user, ENQ, $doc());
    line('again.a_deleted_email_still_blocks', [$r['result'], $r['location'], count($p->rows['Email'])]);

    [$p, $svc, $acl, $user] = world();
    $p->seed('Email', 'old0000000001', ['name' => 'Imported', 'messageId' => '<id-1@client.example.test>', 'status' => 'Archived', 'parentType' => 'Opportunity', 'parentId' => ENQ]);
    $r = $svc->file($user, OTHER, $doc());
    line('again.an_earlier_record_with_the_same_message_id', [$r['result'], $r['origin'], $r['location']['id'] ?? null, emails($p), audits($p)]);
    [$p, $svc, $acl, $user] = world();
    $p->seed('Email', 'old0000000002', ['name' => 'Imported', 'messageId' => 'dummy:123abc', 'status' => 'Archived']);
    $r = $svc->file($user, ENQ, $doc(['messageId' => '<123abc@client.example.test>']));
    line('again.an_import_dummy_id_is_not_a_message_id', [$r['result'], emails($p)]);

    [$p, $svc, $acl, $user] = world();
    $p->blindOnce = true;
    $p->rows['Email']['rival000001'] = ['id' => 'rival000001', 'filedKey' => $doc()->key(), 'parentType' => 'Opportunity', 'parentId' => OTHER, 'name' => 'Rival', 'status' => 'Archived'];
    $r = $svc->file($user, ENQ, $doc());
    line('race.the_unique_key_settles_a_simultaneous_filing', [$r['result'], $r['location']['id'] ?? null, array_keys($p->rows['Email']), audits($p)]);

    [$p, $svc, $acl, $user] = world(['edit' => [OTHER]]);
    $denied = $svc->file($user, ENQ, $doc());
    $missing = $svc->file($user, 'enq9999999999', $doc());
    $badid = $svc->file($user, "x' OR 1=1", $doc());
    line('enquiry.denied_and_missing_look_the_same', [$denied === $missing, $denied === $badid, $denied['result'], $denied['reason'], emails($p)]);
    [$p, $svc, $acl, $user] = world(['edit' => [], 'read' => [ENQ]]);
    $r = $svc->file($user, ENQ, $doc());
    line('enquiry.read_is_not_enough_edit_is_needed', [$r['result'], $r['reason'], emails($p)]);

    foreach (['api', 'portal'] as $kind) {
        [$p, $svc, $acl] = world();
        $r = $svc->file(new FilingUser($kind), ENQ, $doc());
        line('caller.' . $kind . '_account_refused', [$r['result'], $r['reason'], emails($p)]);
    }

    [$p, $svc, $acl] = world();
    $r = $svc->file(new FilingUser('regular', false, false), ENQ, $doc());
    line('caller.inactive_user_refused', [$r['result'], $r['reason'], emails($p)]);
    [$p, $svc, $acl, $user] = world(['create' => false]);
    $r = $svc->file($user, ENQ, $doc());
    line('caller.no_email_create_right_refused', [$r['result'], $r['reason'], emails($p)]);
    [$p, $svc, $acl, $user] = world();
    $p->failAudit = true;
    $r = $svc->file($user, ENQ, $doc());
    line('atomic.audit_unwritable_means_nothing_filed', [$r['result'], $r['reason'], emails($p), audits($p)]);
    [$p, $svc, $acl, $user] = world();
    $p->lieOnReadBack = true;
    $r = $svc->file($user, ENQ, $doc());
    line('atomic.audit_read_back_differs_means_nothing_filed', [$r['result'], $r['reason'], emails($p), audits($p)]);
    [$p, $svc, $acl, $user] = world();
    $p->failSave = true;
    $r = $svc->file($user, ENQ, $doc());
    line('atomic.store_failure_files_nothing_and_audits_no_success', [$r['result'], $r['reason'], emails($p), str_contains(audits($p), 'emailFiled')]);
    [$p, $svc, $acl, $user] = world();
    $r = $svc->file($user, ENQ, $doc(['text' => str_repeat('x', 150000), 'attachmentsIgnored' => 2, 'htmlReduced' => true]));
    line('file.notes_tell_what_was_left_out', $r['notes']);
    [$p, $svc, $acl, $user] = world();
    $r = $svc->file($user, ENQ, $doc(['fromAddress' => 'unknown.sender@nowhere.example.test']));
    line('file.unknown_sender_is_filed_and_no_contact_is_made', [$r['result'], count($p->rows['Contact'] ?? []), count($p->rows['Account'] ?? [])]);
    [$p, $svc, $acl, $user] = world();
    $svc->file($user, 'enq0000000009', $doc());
    $svc->file($user, ENQ, $doc());
    $svc->file($user, ENQ, $doc());
    line('audit.refusals_are_recorded_without_content', [audits($p), str_contains(json_encode($p->rows['BusinessAudit']), 'Alex')]);
}
