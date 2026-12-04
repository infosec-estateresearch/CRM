define('custom:views/salesforce-sync/index', ['view'], function (Dep) {

    // CRM-SYNC-001: Admin > Salesforce Sync. The administrator starts a manual preview from a sealed source, reviews
    // what it would add, update or hold back (counts and reasons only: no record content is shown or sent here),
    // confirms it, sees the result, and reads the history. Confirming is bound to the preview's digest: if anything
    // changed since, the server refuses and a new preview is needed. Nothing is deleted, grouped, or sent to Salesforce.
    // A record that changed in both places is held unless the administrator chooses, for that record, to keep the CRM's
    // values or to take Salesforce's. The choice is sent with the confirmation and checked again by the server.

    var ACTIVE = ['requested', 'running', 'confirmed', 'applying'];
    var CANCELLABLE = ['requested', 'previewed', 'confirmed'];
    var POLL_MS = 5000;

    var STATUS = {
        requested: 'Waiting for the processor', running: 'Preview being prepared', previewed: 'Preview ready',
        used: 'Preview applied', stale: 'Superseded or out of date', confirmed: 'Confirmed, waiting to start',
        applying: 'Applying', completed: 'Completed', partial: 'Partly applied', failed: 'Failed',
        cancelled: 'Cancelled', interrupted: 'Interrupted'
    };

    var ERROR = {
        processor_silent: 'The processor stopped reporting.', items_missing: 'Fewer changes were applied than planned.',
        items_not_applied: 'Some planned changes were not applied.', items_unplanned: 'More changes arrived than were planned.',
        snapshot_changed: 'The source changed after the preview.', failed: 'The run failed.'
    };

    function words(key) {
        var text = String(key || '').replace(/_/g, ' ');

        return text.charAt(0).toUpperCase() + text.slice(1);
    }

    var CHOICES = [['hold', 'Hold (decide later)'], ['keep', 'Keep the CRM\'s values'], ['use', 'Use Salesforce\'s values']];

    function when(value) {
        return value ? String(value).replace('T', ' ').slice(0, 19) + ' UTC' : '';
    }

    return Dep.extend({

        templateContent: '<div class="salesforce-sync page-header"><h3>Salesforce Sync</h3></div>' +
            '<div class="salesforce-sync" data-name="salesforceSync"></div>',

        setup: function () {
            this.state = null;
            this.busy = false;
            this.timer = null;
            this.loadState();
        },

        onRemove: function () {
            if (this.timer) {
                clearTimeout(this.timer);
                this.timer = null;
            }
        },

        failure: function (xhr) {
            var reason = xhr && xhr.getResponseHeader ? xhr.getResponseHeader('X-Status-Reason') : '';

            Espo.Ui.error(reason ? String(reason) : 'That did not work. Nothing was changed. Refresh and check the history below.');

            if (xhr) {
                xhr.errorIsHandled = true;
            }
        },

        loadState: function () {
            var self = this;

            if (this.timer) {
                clearTimeout(this.timer);
                this.timer = null;
            }

            Espo.Ajax.getRequest('SalesforceSync/state').then(function (state) {
                self.state = state;
                self.busy = false;

                if (self.isRendered()) {
                    self.draw();
                } else {
                    self.once('after:render', function () {
                        self.draw();
                    });
                }

                var active = (state.runs || []).some(function (run) {
                    return ACTIVE.indexOf(run.status) >= 0;
                });

                if (active) {
                    self.timer = setTimeout(function () {
                        self.loadState();
                    }, POLL_MS);
                }
            }).catch(function (xhr) {
                self.busy = false;
                self.failure(xhr);
            });
        },

        afterRender: function () {
            if (this.state) {
                this.draw();
            }
        },

        text: function (tag, value, cls) {
            var el = $('<' + tag + '>').text(value === null || value === undefined ? '' : String(value));

            if (cls) {
                el.addClass(cls);
            }

            return el;
        },

        table: function (rows) {
            var table = $('<table class="table table-condensed table-bordered salesforce-sync-table">');
            var body = $('<tbody>').appendTo(table);

            rows.forEach(function (row) {
                var tr = $('<tr>').appendTo(body);

                $('<th style="width:40%">').text(row[0]).appendTo(tr);
                $('<td>').text(row[1]).appendTo(tr);
            });

            return table;
        },

        countRows: function (counts) {
            return Object.keys(counts || {}).filter(function (key) {
                return key !== 'mode_incremental';
            }).sort().map(function (key) {
                return [words(key), counts[key]];
            });
        },

        draw: function () {
            var root = this.$el.find('[data-name="salesforceSync"]');
            var state = this.state;
            var self = this;

            root.empty();

            if (!state) {
                return;
            }

            root.append(this.text('p', 'A manual sync from a sealed Salesforce extract. You start a preview, review it, then confirm it. ' +
                'Salesforce is never contacted. Nothing is deleted, grouped or removed, firm and group identifiers and staff changes are kept, ' +
                'and a record edited here since the last sync is never overwritten.', 'text-muted'));

            if (!state.processorAlive) {
                root.append($('<div class="alert alert-warning" data-name="processorNotice">').text(
                    'The sync worker has not checked in recently. A run you request waits until it is running again; ask the person who looks after the server.'));
            }

            var active = (state.runs || []).filter(function (run) {
                return ACTIVE.indexOf(run.status) >= 0;
            })[0];
            var pending = (state.runs || []).filter(function (run) {
                return run.kind === 'preview' && run.status === 'previewed';
            })[0];

            root.append(this.startPanel(active));

            var current = active || pending || (state.runs || [])[0];

            if (current) {
                root.append(this.runPanel(current, active ? 'Current run' : (pending ? 'Preview ready for review' : 'Latest run')));
            }

            root.append(this.historyPanel());
        },

        startPanel: function (active) {
            var self = this;
            var state = this.state;
            var panel = $('<div class="panel panel-default" data-name="startPanel"><div class="panel-body"></div></div>');
            var body = panel.find('.panel-body');
            var eligible = (state.sources || []).filter(function (source) {
                return source.eligible;
            });

            body.append($('<h4>').text('Start a preview'));
            if (!eligible.length) {
                body.append(this.text('p', 'No synthetic source is available. The processor lists the sources it can read when it runs.', 'text-warning'));
            }

            var source = $('<select class="form-control" data-name="source">');
            var mode = $('<select class="form-control" data-name="mode">');
            var about = $('<div class="text-muted" data-name="sourceNote">');

            eligible.forEach(function (item) {
                $('<option>').val(item.name).text(item.name).appendTo(source);
            });

            (state.modes || ['incremental', 'full']).forEach(function (item) {
                $('<option>').val(item).text(item === 'full' ? 'Full comparison' : 'Incremental (since the checkpoint)').appendTo(mode);
            });

            var describe = function () {
                var item = eligible.filter(function (one) {
                    return one.name === source.val();
                })[0];

                if (!item) {
                    about.text('');

                    return;
                }

                mode.find('option[value="incremental"]').prop('disabled', !item.identified);

                if (!item.identified && mode.val() === 'incremental') {
                    mode.val('full');
                }

                about.text((item.identified ? 'Source identity: ' + item.sourceId : 'This source does not declare its identity, so only a full comparison is possible and no checkpoint is kept.') +
                    (item.snapshotAt ? ' Extract taken: ' + when(item.snapshotAt) + '.' : '') +
                    (item.identified ? ' Checkpoint for this source: ' + (item.checkpoint ? when(item.checkpoint) : 'none yet (the first run compares everything).') : ''));
            };

            source.on('change', describe);
            describe();

            var button = $('<button class="btn btn-primary" data-action="startPreview">').text('Start preview');

            if (active || !eligible.length || this.busy) {
                button.prop('disabled', true);
            }

            button.on('click', function () {
                if (self.busy) {
                    return;
                }

                self.busy = true;
                button.prop('disabled', true);

                Espo.Ajax.postRequest('SalesforceSync/preview', {source: source.val(), mode: mode.val()}).then(function () {
                    Espo.Ui.success('Preview requested.');
                    self.loadState();
                }).catch(function (xhr) {
                    self.busy = false;
                    self.failure(xhr);
                    self.loadState();
                });
            });

            body.append($('<div class="form-group">').append($('<label>').text('Source'), source, about));
            body.append($('<div class="form-group">').append($('<label>').text('Comparison'), mode));
            body.append(button);

            if (active) {
                body.append(this.text('p', 'A run is in progress; another cannot start until it finishes.', 'text-muted'));
            }

            return panel;
        },

        runPanel: function (run, title) {
            var self = this;
            var panel = $('<div class="panel panel-default" data-name="runPanel"><div class="panel-body"></div></div>');
            var body = panel.find('.panel-body');

            body.append($('<h4>').text(title));
            body.append(this.table([
                ['Kind', run.kind === 'apply' ? 'Apply' : 'Preview'],
                ['Status', STATUS[run.status] || run.status],
                ['Source', run.sourceName || ''],
                ['Comparison', run.mode === 'full' ? 'Full' : 'Incremental'],
                ['Requested', (run.requestedByName || '') + ' ' + when(run.requestedAt)],
                ['Confirmed', run.confirmedByName ? run.confirmedByName + ' ' + when(run.confirmedAt) : ''],
                ['Finished', when(run.finishedAt)],
                ['Result note', run.errorCode ? (ERROR[run.errorCode] || words(run.errorCode)) : '']
            ].filter(function (row) {
                return row[1] !== '' && row[1] !== ' ';
            })));

            var counts = this.countRows(run.counts);

            if (counts.length) {
                body.append($('<h5>').text('Proposed changes'));
                body.append(this.table(counts));
            }

            var reasons = this.countRows(run.reasons);

            if (reasons.length) {
                body.append($('<h5>').text('Held back or noted (not changed)'));
                body.append(this.table(reasons));
            }

            var choices = {};

            if (run.kind === 'preview' && run.status === 'previewed' && (run.conflicts || []).length) {
                body.append(this.conflictPanel(run, choices));
            }

            var tally = this.countRows(run.tally);

            if (tally.length) {
                body.append($('<h5>').text('Result'));
                body.append(this.table(tally));
            }

            var buttons = $('<div class="btn-group">').appendTo(body);

            if (run.kind === 'preview' && run.status === 'previewed') {
                var apply = $('<button class="btn btn-danger" data-action="confirmApply">').text('Confirm and apply this preview');

                apply.prop('disabled', this.busy);
                apply.on('click', function () {
                    self.confirmApply(run, choices);
                });
                buttons.append(apply);
            }

            if (CANCELLABLE.indexOf(run.status) >= 0) {
                var cancel = $('<button class="btn btn-default" data-action="cancelRun">').text('Cancel');

                cancel.on('click', function () {
                    self.cancelRun(run);
                });
                buttons.append(cancel);
            }

            return panel;
        },

        conflictPanel: function (run, choices) {
            var box = $('<div data-name="conflictPanel">');
            var list = run.conflicts || [];

            box.append($('<h5>').text('Records changed in both places (' + list.length + ')'));
            box.append(this.text('p', 'Nothing is written to these unless you choose. Keep leaves the CRM\'s values as they are and treats Salesforce\'s ' +
                'as seen; Use replaces the listed fields with Salesforce\'s. Each record is chosen on its own; the choice is checked again when it is applied.', 'text-muted'));

            var table = $('<table class="table table-condensed table-bordered" data-name="conflictTable">').appendTo(box);
            var head = $('<tr>').appendTo($('<thead>').appendTo(table));

            ['Record', 'Fields that differ', 'Decision'].forEach(function (label) {
                $('<th>').text(label).appendTo(head);
            });

            var body = $('<tbody>').appendTo(table);

            list.forEach(function (item) {
                var tr = $('<tr>').attr('data-key', item.key).appendTo(body);
                var link = $('<a>').attr('href', '#' + item.entity + '/view/' + item.recordId).attr('target', '_blank')
                    .text(item.entity === 'Account' ? 'Open the firm' : 'Open the contact');
                var select = $('<select class="form-control input-sm" data-name="choice">');

                CHOICES.forEach(function (choice) {
                    $('<option>').val(choice[0]).text(choice[1]).appendTo(select);
                });

                choices[item.key] = 'hold';
                select.on('change', function () {
                    choices[item.key] = select.val();
                });

                $('<td>').append(link).appendTo(tr);
                $('<td>').text((item.fields || []).map(words).join(', ')).appendTo(tr);
                $('<td>').append(select).appendTo(tr);
            });

            if (run.counts && run.counts.conflict_resolvable !== undefined && run.counts.conflict_resolvable > list.length) {
                box.append(this.text('p', 'Only the first ' + list.length + ' are listed; the rest stay held.', 'text-muted'));
            }

            return box;
        },

        confirmApply: function (run, choices) {
            var self = this;
            var planned = (run.counts && run.counts.planned) || 0;
            var resolutions = {};
            var keep = 0;
            var use = 0;

            Object.keys(choices || {}).forEach(function (key) {
                if (choices[key] === 'keep' || choices[key] === 'use') {
                    resolutions[key] = choices[key];
                    keep += choices[key] === 'keep' ? 1 : 0;
                    use += choices[key] === 'use' ? 1 : 0;
                }
            });

            this.confirm({
                message: 'Apply this preview (' + (planned + keep + use) + ' planned changes) from ' + run.sourceName + '? ' +
                    (keep + use ? 'You chose to keep the CRM\'s values for ' + keep + ' record(s) and to use Salesforce\'s for ' + use + '. ' : '') +
                    'Only what the preview shows is applied. If anything changed since, nothing is applied and you will need a new preview. ' +
                    'This cannot be undone from here.',
                confirmText: 'Apply'
            }, function () {
                if (self.busy) {
                    return;
                }

                self.busy = true;
                self.draw();

                Espo.Ajax.postRequest('SalesforceSync/confirm', {previewId: run.id, previewDigest: run.previewDigest, resolutions: resolutions}).then(function () {
                    Espo.Ui.success('Confirmed. The processor will carry it out.');
                    self.loadState();
                }).catch(function (xhr) {
                    self.busy = false;
                    self.failure(xhr);
                    self.loadState();
                });
            });
        },

        cancelRun: function (run) {
            var self = this;

            Espo.Ajax.postRequest('SalesforceSync/cancel', {runId: run.id}).then(function () {
                Espo.Ui.success('Cancelled.');
                self.loadState();
            }).catch(function (xhr) {
                self.failure(xhr);
                self.loadState();
            });
        },

        historyPanel: function () {
            var panel = $('<div class="panel panel-default" data-name="historyPanel"><div class="panel-body"></div></div>');
            var body = panel.find('.panel-body');
            var runs = this.state.runs || [];

            body.append($('<h4>').text('History'));

            if (!runs.length) {
                body.append(this.text('p', 'No sync has been run yet.', 'text-muted'));

                return panel;
            }

            var table = $('<table class="table table-condensed table-striped" data-name="historyTable">');
            var head = $('<tr>').appendTo($('<thead>').appendTo(table));

            ['When', 'Kind', 'Status', 'By', 'Planned', 'Applied', 'Source'].forEach(function (label) {
                $('<th>').text(label).appendTo(head);
            });

            var tbody = $('<tbody>').appendTo(table);

            runs.forEach(function (run) {
                var tally = run.tally || {};
                var applied = (tally.created || 0) + (tally.updated || 0) + (tally.rebased || 0);
                var tr = $('<tr>').attr('data-run', run.id).appendTo(tbody);

                [when(run.requestedAt), run.kind === 'apply' ? 'Apply' : 'Preview', STATUS[run.status] || run.status,
                    (run.confirmedByName || run.requestedByName || ''), (run.counts && run.counts.planned) || 0,
                    run.kind === 'apply' ? applied : '', run.sourceName || ''].forEach(function (cell) {
                    $('<td>').text(cell).appendTo(tr);
                });
            });

            body.append($('<div class="table-responsive">').append(table));
            body.append(this.text('p', 'Each preview, confirmation and result is also recorded in the audit log.', 'text-muted'));

            return panel;
        }
    });
});
