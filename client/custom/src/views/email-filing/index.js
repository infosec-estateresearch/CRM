define('custom:views/email-filing/index', ['view'], function (Dep) {

    // CRM-OUTLOOK-001: File email (development walkthrough). A signed-in person picks a message (a synthetic sample or an
    // .eml file from their own computer), searches for an enquiry they may edit, and files the message against it. The
    // result is always one of: filed, already filed, or refused, in plain words. Nothing here reaches Microsoft 365 or any
    // mailbox: the Outlook add-in is a later piece that will send the same request from the person's own Outlook session.
    // The message text is sent to the CRM only; it is never written to the page except as the person's own file name.

    var MAX_BYTES = 1048576;

    var REFUSAL = {
        too_large: 'That message is larger than the 1 MB the CRM will read. It was not filed.',
        parse_failed: 'That file could not be read as an email. It was not filed.',
        too_complex: 'That message has too many parts to read safely. It was not filed.',
        message_id_invalid: 'That message has no single, valid Message-ID, so it cannot be filed without risking a duplicate.',
        sender_invalid: 'That message has no valid sender address. It was not filed.',
        date_invalid: 'That message has no valid sent date. It was not filed.',
        request_invalid: 'The request was not complete. Nothing was filed.',
        enquiry_unavailable: 'That enquiry is not available to you for filing. Choose another enquiry.',
        caller_not_permitted: 'Your account cannot file emails.',
        store_failed: 'The email could not be stored, so nothing was filed. Try again.',
        audit_unavailable: 'The filing could not be recorded, so nothing was filed. Try again.',
        busy: 'The CRM is busy. Try again in a moment.',
        already_filed: 'That email is already filed.'
    };

    function token() {
        return Math.random().toString(36).slice(2, 10) + Date.now().toString(36);
    }

    function eml(headers, body) {
        return headers.join('\r\n') + '\r\n\r\n' + body;
    }

    var SAMPLES = [
        {
            name: 'Client asks about an engagement (from a known contact)',
            build: function (id) {
                return eml(['From: Alex Sample <alex.sample@client-one.example.test>', 'To: Fiona Staff <fiona@firm.example.test>',
                    'Subject: Question about next quarter\'s engagement', 'Date: Mon, 30 Nov 2026 09:15:00 +0000',
                    'Message-ID: <' + id + '@client-one.example.test>', 'MIME-Version: 1.0', 'Content-Type: text/plain; charset=UTF-8'],
                'Hello,\r\n\r\nCould you confirm the timetable for the next quarter?\r\n\r\nThanks,\r\nAlex\r\n');
            }
        },
        {
            name: 'Message from someone not in the CRM (no contact is created)',
            build: function (id) {
                return eml(['From: Sam Stranger <sam@unknown-company.example.test>', 'To: fiona@firm.example.test',
                    'Cc: Alex Sample <alex.sample@client-one.example.test>', 'Subject: Introduction', 'Date: Tue, 01 Dec 2026 14:02:00 +0000',
                    'Message-ID: <' + id + '@unknown-company.example.test>', 'MIME-Version: 1.0', 'Content-Type: text/plain; charset=UTF-8'],
                'Hi, we were introduced by a mutual friend. Could we talk this week?\r\n');
            }
        },
        {
            name: 'HTML-only message (filed as plain text; nothing active is kept)',
            build: function (id) {
                return eml(['From: Alex Sample <alex.sample@client-one.example.test>', 'To: fiona@firm.example.test',
                    'Subject: Formatted update', 'Date: Wed, 02 Dec 2026 10:30:00 +0000', 'Message-ID: <' + id + '@client-one.example.test>',
                    'MIME-Version: 1.0', 'Content-Type: text/html; charset=UTF-8'],
                '<html><head><style>p{color:red}</style></head><body><p>Update: all <b>on track</b>.</p>' +
                '<script>alert(1)</script><img src="http://tracker.example.test/p.gif"></body></html>');
            }
        },
        {
            name: 'Message with an attachment (the attachment is not filed)',
            build: function (id) {
                var b = '=_boundary_' + id;

                return eml(['From: Alex Sample <alex.sample@client-one.example.test>', 'To: fiona@firm.example.test',
                    'Subject: Signed copy attached', 'Date: Thu, 03 Dec 2026 16:45:00 +0000', 'Message-ID: <' + id + '@client-one.example.test>',
                    'MIME-Version: 1.0', 'Content-Type: multipart/mixed; boundary="' + b + '"'],
                '--' + b + '\r\nContent-Type: text/plain; charset=UTF-8\r\n\r\nPlease find the signed copy attached.\r\n' +
                '--' + b + '\r\nContent-Type: application/pdf; name="signed.pdf"\r\nContent-Disposition: attachment; filename="signed.pdf"\r\n' +
                'Content-Transfer-Encoding: base64\r\n\r\nU3ludGhldGljIHBkZiBib2R5\r\n--' + b + '--\r\n');
            }
        },
        {
            name: 'Message with no Message-ID (refused: it could not be protected from duplicates)',
            build: function () {
                return eml(['From: Alex Sample <alex.sample@client-one.example.test>', 'To: fiona@firm.example.test', 'Subject: No id',
                    'Date: Thu, 03 Dec 2026 17:00:00 +0000', 'MIME-Version: 1.0', 'Content-Type: text/plain; charset=UTF-8'], 'No identifier here.\r\n');
            }
        }
    ];

    return Dep.extend({

        templateContent: '<div class="page-header"><h3>File email</h3></div><div class="email-filing" data-name="emailFiling"></div>',

        setup: function () {
            this.raw = null;
            this.label = '';
            this.enquiry = null;
            this.found = [];
            this.outcome = null;
            this.busy = false;
            this.sample = 0;
            this.searched = false;
        },

        afterRender: function () {
            this.draw();
        },

        text: function (tag, value, cls) {
            var el = $('<' + tag + '>').text(value === null || value === undefined ? '' : String(value));

            if (cls) {
                el.addClass(cls);
            }

            return el;
        },

        failure: function (xhr) {
            var reason = xhr && xhr.getResponseHeader ? xhr.getResponseHeader('X-Status-Reason') : '';

            Espo.Ui.error(reason ? String(reason) : 'That did not work. Nothing was filed.');

            if (xhr) {
                xhr.errorIsHandled = true;
            }
        },

        draw: function () {
            var self = this;
            var root = this.$el.find('[data-name="emailFiling"]').empty();

            root.append(this.text('p', 'File an email against an enquiry. It is stored once as read-only history on that enquiry; ' +
                'it then shows on the enquiry, its firm and any contact whose address is on the message. Attachments are not filed, ' +
                'no contact is created, and the same email cannot be filed twice. This development page uses synthetic samples or a ' +
                '.eml file you choose; it does not connect to Outlook or any mailbox.', 'text-muted'));

            // 1. the message
            var one = $('<div class="panel panel-default"><div class="panel-heading"><b>1. Choose the email</b></div><div class="panel-body"></div></div>').appendTo(root);
            var body = one.find('.panel-body');
            var select = $('<select class="form-control" data-name="sample">').appendTo(body);

            SAMPLES.forEach(function (sample, i) {
                $('<option>').val(i).text(sample.name).appendTo(select);
            });

            select.val(this.sample).on('change', function () {
                self.sample = parseInt($(this).val(), 10);
            });
            $('<label class="checkbox-inline" style="margin-top:6px"><input type="checkbox" data-name="again"> Use the same Message-ID as last time (to see "already filed")</label>').appendTo(body);
            $('<div style="margin-top:8px">').append(
                $('<button class="btn btn-default" data-name="useSample">').text('Use this sample').on('click', function () {
                    var again = body.find('[data-name="again"]').is(':checked');
                    var sample = SAMPLES[self.sample];

                    self.lastToken = again && self.lastToken ? self.lastToken : token();
                    self.raw = sample.build(self.lastToken);
                    self.label = 'Sample: ' + sample.name;
                    self.outcome = null;
                    self.draw();
                })
            ).appendTo(body);
            $('<p style="margin-top:10px">Or choose a .eml file from your computer (up to 1 MB):</p>').appendTo(body);
            $('<input type="file" accept=".eml,message/rfc822" data-name="fileInput">').on('change', function () {
                var file = this.files && this.files[0];

                if (!file) {
                    return;
                }

                if (file.size > MAX_BYTES) {
                    Espo.Ui.error(REFUSAL.too_large);

                    return;
                }

                var reader = new FileReader();

                reader.onload = function () {
                    self.raw = String(reader.result || '');
                    self.label = 'File: ' + file.name + ' (' + Math.ceil(file.size / 1024) + ' KB)';
                    self.outcome = null;
                    self.draw();
                };
                reader.readAsText(file);
            }).appendTo(body);
            body.append(this.text('p', this.raw ? 'Selected: ' + this.label : 'Nothing selected yet.', 'text-info').css('margin-top', '8px'));

            // 2. the enquiry
            var two = $('<div class="panel panel-default"><div class="panel-heading"><b>2. Choose the enquiry</b></div><div class="panel-body"></div></div>').appendTo(root);
            var enquiryBody = two.find('.panel-body');
            var search = $('<input type="text" class="form-control" data-name="search" placeholder="Part of the enquiry name (at least 2 letters)">').appendTo(enquiryBody);
            var results = $('<div data-name="results" style="margin-top:8px">').appendTo(enquiryBody);

            $('<button class="btn btn-default" data-name="find" style="margin-top:8px">').text('Find enquiries').on('click', function () {
                Espo.Ajax.getRequest('EmailFiling/enquiries', {q: search.val()}).then(function (data) {
                    self.found = data.enquiries || [];
                    self.searched = true;
                    self.drawFound(results);
                }).catch(function (xhr) {
                    self.failure(xhr);
                });
            }).appendTo(enquiryBody);
            this.drawFound(results);
            enquiryBody.append(this.text('p', this.enquiry ? 'Chosen: ' + this.enquiry.name + (this.enquiry.firm ? ' (' + this.enquiry.firm + ')' : '') : 'No enquiry chosen yet.', 'text-info').css('margin-top', '8px'));

            // 3. file it
            var three = $('<div class="panel panel-default"><div class="panel-heading"><b>3. File it</b></div><div class="panel-body"></div></div>').appendTo(root);
            var go = $('<button class="btn btn-primary" data-name="file">').text('File this email').prop('disabled', this.busy || !this.raw || !this.enquiry).on('click', function () {
                self.busy = true;
                self.draw();
                Espo.Ajax.postRequest('EmailFiling/file', {enquiryId: self.enquiry.id, eml: self.raw}).then(function (answer) {
                    self.busy = false;
                    self.outcome = answer;
                    self.draw();
                }).catch(function (xhr) {
                    self.busy = false;
                    self.draw();
                    self.failure(xhr);
                });
            }).appendTo(three.find('.panel-body'));

            go.attr('title', 'Needs an email and an enquiry');
            this.drawOutcome(three.find('.panel-body'));
        },

        drawFound: function (target) {
            var self = this;

            target.empty();
            this.found.forEach(function (enquiry) {
                var row = $('<div class="radio">').appendTo(target);
                var label = $('<label>').appendTo(row);

                $('<input type="radio" name="enquiry">').prop('checked', !!(self.enquiry && self.enquiry.id === enquiry.id)).on('change', function () {
                    self.enquiry = enquiry;
                    self.outcome = null;
                    self.draw();
                }).appendTo(label);
                label.append(document.createTextNode(' ' + enquiry.name + (enquiry.firm ? ' (' + enquiry.firm + ')' : '')));
            });

            if (!this.found.length && this.searched) {
                target.append(this.text('p', 'No enquiry you can file against matches that name.', 'text-muted'));
            }
        },

        drawOutcome: function (target) {
            var out = this.outcome;

            if (!out) {
                return;
            }

            var box = $('<div data-name="outcome" style="margin-top:12px">').appendTo(target);

            if (out.result === 'filed') {
                box.addClass('alert alert-success').append(this.text('b', 'Filed.'));
                box.append(document.createTextNode(' The email is stored once, as read-only history, on '));
                box.append($('<a>').attr('href', '#Opportunity/view/' + encodeURIComponent(out.enquiry.id)).text(out.enquiry.name));
                box.append(document.createTextNode('.'));

                var notes = out.notes || {};
                var list = [];

                if (notes.attachmentsIgnored) {
                    list.push(notes.attachmentsIgnored + ' attachment(s) were not filed.');
                }

                if (notes.truncated) {
                    list.push('The text was longer than the CRM stores; the rest was not filed.');
                }

                if (notes.htmlReduced) {
                    list.push('The message had no plain text; its formatting was removed and only the text was filed.');
                }

                if (notes.addressesDropped) {
                    list.push(notes.addressesDropped + ' address(es) were invalid or over the limit and were left out.');
                }

                list.forEach(function (line) {
                    box.append($('<div>').text(line));
                });
            } else if (out.result === 'already_filed') {
                box.addClass('alert alert-info').append(this.text('b', 'Already filed.'));
                box.append(document.createTextNode(' Nothing was changed and no copy was made.'));

                if (out.location) {
                    box.append(document.createTextNode(' It is on '));
                    box.append($('<a>').attr('href', '#Opportunity/view/' + encodeURIComponent(out.location.id)).text(out.location.name));
                    box.append(document.createTextNode('.'));
                } else if (out.origin === 'earlier_record') {
                    box.append(document.createTextNode(' It is held as an earlier record.'));
                } else {
                    box.append(document.createTextNode(' It is filed somewhere you cannot see.'));
                }
            } else {
                box.addClass('alert alert-warning').append(this.text('b', 'Not filed.'));
                box.append(document.createTextNode(' ' + (REFUSAL[out.reason] || 'It could not be filed. Nothing was changed.')));
            }
        }
    });
});
