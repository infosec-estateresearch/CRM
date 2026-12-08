define('custom:views/reports/index', ['view'], function (Dep) {

    // CRM-RPT-001: Reports. Eight named business reports over the activity and enquiry records, read-only. Each report has a
    // plain form, a totals table whose counts open the records behind them, and a CSV export that is audited like every other
    // export. All text from the server is written with .text(), never as HTML.

    var REFUSAL = {
        report_unknown: 'That report does not exist.',
        range_incomplete: 'Enter both a start date and an end date, or leave both empty.',
        range_reversed: 'The start date is after the end date.',
        range_too_long: 'That range is longer than ten years. Choose a shorter one.',
        date_invalid: 'A date was not valid. Use the date picker.',
        user_required: 'Choose the person this report is about.',
        kind_required: 'Tick at least one kind of activity.',
        postcode_invalid: 'A postcode area or district looks like PE, NG or PE1, separated by commas.',
        id_invalid: 'The request was not valid.',
        too_many_rows: 'That is more than the report can show at once. Narrow the dates or add a filter.',
        caller_not_permitted: 'Your account cannot run reports.'
    };

    var ENQUIRY_GROUPS = [['group', 'Firm group'], ['headOffice', 'Head office'], ['firm', 'Firm'], ['serviceType', 'Service type'],
        ['month', 'Month'], ['postcodeArea', 'Postcode area'], ['stage', 'Stage'], ['none', 'No grouping (list)']];
    var ACTIVITY_GROUPS = [['weekTeam', 'Week and team'], ['team', 'Team'], ['user', 'Person'], ['week', 'Week'], ['kind', 'Kind'],
        ['status', 'Status'], ['postcodeArea', 'Postcode area'], ['none', 'No grouping (list)']];

    function day(offset, base) {
        var d = base ? new Date(base + 'T00:00:00') : new Date();

        d.setDate(d.getDate() + offset);

        return d.getFullYear() + '-' + ('0' + (d.getMonth() + 1)).slice(-2) + '-' + ('0' + d.getDate()).slice(-2);
    }

    function opt(select, value, label) {
        select.append($('<option>').attr('value', value).text(label));
    }

    return Dep.extend({

        templateContent: '<div class="page-header"><h3>Reports</h3></div><div class="reports" data-name="reports"></div>',

        setup: function () {
            this.options = null;
            this.current = null;
        },

        afterRender: function () {
            var self = this;
            var el = this.$el.find('[data-name=reports]').empty();

            this.$msg = $('<div class="alert alert-info" data-name="reportsMessage">').text('Loading the reports…').appendTo(el);

            Espo.Ajax.getRequest('Reports/options').then(function (o) {
                if (o.refused) {
                    self.$msg.removeClass('alert-info').addClass('alert-danger').text(REFUSAL[o.refused] || 'Reports are not available.');

                    return;
                }

                self.options = o;
                self.$msg.remove();
                self.build(el);
            }, function () {
                self.$msg.removeClass('alert-info').addClass('alert-danger').text('The reports could not be loaded.');
            });
        },

        build: function (el) {
            var self = this;
            var o = this.options;
            var wrap = $('<div class="row">').appendTo(el);
            var left = $('<div class="col-md-3">').appendTo(wrap);
            var right = $('<div class="col-md-9">').appendTo(wrap);
            var list = $('<div class="list-group" data-name="reportList">').appendTo(left);

            o.reports.forEach(function (r) {
                $('<a href="javascript:" class="list-group-item" data-report="' + r.id + '">').text(r.title).appendTo(list)
                    .on('click', function () { self.choose(r.id); });
            });

            this.$form = $('<div class="panel panel-default"><div class="panel-body" data-name="reportForm"></div></div>').appendTo(right).find('.panel-body');
            this.$out = $('<div data-name="reportResult">').appendTo(right);
            this.choose(o.reports[0].id);
        },

        field: function (label, input, name) {
            return $('<div class="form-group" style="display:inline-block;margin-right:16px;vertical-align:top">')
                .append($('<label class="control-label" style="display:block">').text(label)).append(input.attr('data-name', name));
        },

        choose: function (id) {
            var self = this;
            var o = this.options;
            var r = o.reports.filter(function (x) { return x.id === id; })[0];
            var p = r.preset;
            var f = this.$form.empty();
            var activity = r.engine === 'activity';

            this.current = r;
            this.$out.empty();
            this.$el.find('[data-report]').removeClass('active').filter('[data-report="' + id + '"]').addClass('active');
            f.append($('<h4>').text(r.title)).append($('<p class="text-muted">').text(r.about));

            if (!p.noDates) {
                f.append(this.field('From', $('<input type="date" class="form-control">').val(day(-27, o.today)), 'from'));
                f.append(this.field('To', $('<input type="date" class="form-control">').val(o.today), 'to'));
            }

            if (activity) {
                var basis = $('<select class="form-control">');

                opt(basis, 'event', 'the day it takes place (or is due)');
                opt(basis, 'booked', 'the day it was booked (created)');
                basis.val(p.basis);

                if (!p.noDates) {
                    f.append(this.field('Date is', basis, 'basis'));
                }

                var person = $('<select class="form-control">');

                opt(person, '', p.needUser ? 'Choose a person…' : 'Everyone');
                o.users.forEach(function (u) { opt(person, u.id, u.name); });
                f.append(this.field('Person', person, 'userId'));

                var team = $('<select class="form-control">');

                opt(team, '', 'All teams');
                o.teams.forEach(function (t) { opt(team, t.id, t.name); });
                opt(team, 'none', '(No team)');
                f.append(this.field('Team', team, 'teamId'));

                var kinds = $('<div data-name="kinds">');

                Object.keys(o.kinds).forEach(function (k) {
                    kinds.append($('<label style="margin-right:10px;font-weight:normal">').append(
                        $('<input type="checkbox">').attr('value', k).prop('checked', p.kinds.indexOf(k) >= 0), ' ' + o.kinds[k]));
                });
                f.append(this.field('Kinds', kinds, 'kindsBox'));

                if (p.statuses) {
                    f.append(this.field('Deferred tasks', $('<label style="font-weight:normal">').append($('<input type="checkbox" data-name="includeDeferred">'), ' include Deferred'), 'deferredBox'));
                }
            } else {
                var db = $('<select class="form-control">');

                opt(db, 'created', 'the day it was created');
                opt(db, 'close', 'its close date');
                db.val(p.dateBasis);
                f.append(this.field('Date is', db, 'dateBasis'));

                var st = $('<select class="form-control">');

                opt(st, '', 'All service types');
                o.serviceTypes.forEach(function (t) { opt(st, t.id, t.name); });
                f.append(this.field('Service type', st, 'serviceTypeId'));
                f.append(this.field('Firm name contains', $('<input type="text" class="form-control" maxlength="100">'), 'firmName'));
                f.append(this.field('Group name contains', $('<input type="text" class="form-control" maxlength="100">'), 'groupName'));

                var stages = $('<div data-name="stages">');

                o.stages.forEach(function (s) {
                    stages.append($('<label style="margin-right:10px;font-weight:normal">').append($('<input type="checkbox">').attr('value', s), ' ' + s));
                });
                f.append(this.field('Stage (none ticked = all)', stages, 'stagesBox'));

                var ps = $('<select class="form-control">');

                opt(ps, 'firm', 'the firm\'s address');
                opt(ps, 'enquiry', 'the enquiry\'s own postcode');
                f.append(this.field('Postcode is taken from', ps, 'postcodeSource'));
            }

            f.append(this.field('Postcode area or district', $('<input type="text" class="form-control" placeholder="PE, NG, PE1" maxlength="60">'), 'postcode'));

            var gb = $('<select class="form-control">');

            (activity ? ACTIVITY_GROUPS : ENQUIRY_GROUPS).forEach(function (g) { opt(gb, g[0], g[1]); });
            gb.val(p.groupBy);
            f.append(this.field('Group by', gb, 'groupBy'));

            f.append($('<div>').append(
                $('<button type="button" class="btn btn-primary" data-name="run">').text('Run report').on('click', function () { self.run(); }), ' ',
                $('<button type="button" class="btn btn-default" data-name="export">').text('Download CSV').on('click', function () { self.download(); })));
        },

        params: function (extra) {
            var f = this.$form;
            var q = {report: this.current.id};

            f.find('[data-name]').each(function () {
                var n = $(this).attr('data-name');
                var v = $(this).is('input[type=checkbox]') ? null : $(this).val();

                if (['run', 'export', 'kinds', 'stages', 'kindsBox', 'stagesBox', 'deferredBox', 'reportForm'].indexOf(n) < 0 && v !== null && v !== undefined && v !== '') {
                    q[n] = v;
                }
            });

            var kinds = f.find('[data-name=kinds] input:checked').map(function () { return this.value; }).get();

            if (this.current.engine === 'activity') {
                q.kinds = kinds;
            }

            var stages = f.find('[data-name=stages] input:checked').map(function () { return this.value; }).get();

            if (stages.length) {
                q.stages = stages;
            }

            if (f.find('[data-name=includeDeferred]').prop('checked')) {
                q.includeDeferred = 1;
            }

            return $.extend(q, extra || {});
        },

        run: function (extra, drillTitle) {
            var self = this;
            var q = this.params(extra);

            this.$out.empty().append($('<p class="text-muted">').text('Running…'));
            Espo.Ajax.getRequest('Reports/' + (extra ? 'detail' : 'run'), q).then(function (res) {
                self.$out.empty();

                if (res.refused) {
                    self.$out.append($('<div class="alert alert-warning" data-name="reportRefused">').text(REFUSAL[res.refused] || 'That report could not be run.'));

                    return;
                }

                self.show(res, extra, drillTitle);
            }, function () {
                self.$out.empty().append($('<div class="alert alert-danger">').text('The report could not be run.'));
            });
        },

        show: function (res, drilled, drillTitle) {
            var self = this;
            var out = this.$out;
            var range = res.from ? res.from + ' to ' + res.to + ' (' + res.timeZone + ')' : 'no date limit';

            out.append($('<p class="text-muted" data-name="reportSummary">').text(res.title + ' · ' + range + ' · ' +
                (res.basis ? (res.basis === 'booked' ? 'by booking date' : 'by event date') : (res.dateBasis === 'close' ? 'by close date' : 'by creation date'))));

            if (!drilled) {
                this.table(out, res.columns, res.rows, true, res);
                out.append($('<p data-name="reportTotal">').append($('<strong>').text(res.totalLabel + ': ' + res.total +
                    (res.totalFees !== undefined ? ' · quoted fees £' + Number(res.totalFees).toLocaleString('en-GB', {minimumFractionDigits: 2}) : '') +
                    (res.overdue !== undefined ? ' · overdue ' + res.overdue : ''))));
            } else {
                out.append($('<h5>').text(drillTitle || 'Records behind this count'));
                out.append($('<p>').append($('<a href="javascript:" data-name="back">').text('← back to the totals').on('click', function () { self.run(); })));
            }

            if (res.detail) {
                this.detailTable(out, res);

                if (res.detailTruncated) {
                    out.append($('<p class="text-warning">').text('Only the first rows are shown. Download the CSV for all of them.'));
                }
            }
        },

        table: function (out, columns, rows, drillable, res) {
            var self = this;
            var t = $('<table class="table table-striped" data-name="reportTable">');
            var head = $('<tr>').appendTo($('<thead>').appendTo(t));

            columns.forEach(function (c) { head.append($('<th>').text(c.label)); });

            var body = $('<tbody>').appendTo(t);

            rows.forEach(function (r) {
                var tr = $('<tr>').appendTo(body);

                columns.forEach(function (c) {
                    var td = $('<td>').appendTo(tr);
                    var v = r[c.key];

                    if (c.count && drillable && r.drill) {
                        td.append($('<a href="javascript:" data-name="drill">').text(v).on('click', function () {
                            var extra = $.extend({}, r.drill);

                            if (c.key.indexOf('k_') === 0) {
                                extra.kinds = [c.key.slice(2)];
                            } else if (c.key === 'overdue' || c.key === 'noDue') {
                                extra.groupBy = 'none';
                            }

                            self.run($.extend({groupBy: 'none'}, extra), c.label + ' · ' + (r.label || r.person || r.team || r.week || r.kind || r.status || r.area || ''));
                        }));
                    } else if (c.money) {
                        td.text(Number(v).toLocaleString('en-GB', {minimumFractionDigits: 2}));
                    } else {
                        td.text(v === null || v === undefined ? '' : v);
                    }
                });
            });

            if (!rows.length) {
                body.append($('<tr>').append($('<td>').attr('colspan', columns.length).text('Nothing matches.')));
            }

            out.append($('<div class="table-responsive">').append(t));
        },

        detailTable: function (out, res) {
            var t = $('<table class="table table-striped table-condensed" data-name="detailTable">');
            var head = $('<tr>').appendTo($('<thead>').appendTo(t));

            res.detailColumns.forEach(function (c) { head.append($('<th>').text(c.label)); });

            var body = $('<tbody>').appendTo(t);

            res.detail.forEach(function (r) {
                var tr = $('<tr>').appendTo(body);

                res.detailColumns.forEach(function (c, i) {
                    var td = $('<td>').appendTo(tr);
                    var v = r[c.key];

                    if (i === (res.engine === 'activity' ? 1 : 0)) {
                        td.append($('<a>').attr('href', '#' + (r.entity || 'Opportunity') + '/view/' + encodeURIComponent(r.id)).text(v));
                    } else {
                        td.text(v === null || v === undefined ? '' : v);
                    }
                });
            });

            if (!res.detail.length) {
                body.append($('<tr>').append($('<td>').attr('colspan', res.detailColumns.length).text('Nothing matches.')));
            }

            out.append($('<div class="table-responsive">').append(t));
        },

        download: function () {
            var self = this;

            Espo.Ajax.getRequest('Reports/export', this.params({})).then(function (res) {
                if (res.refused) {
                    self.$out.empty().append($('<div class="alert alert-warning" data-name="reportRefused">').text(REFUSAL[res.refused] || 'That report could not be exported.'));

                    return;
                }

                var blob = new Blob([res.csv], {type: 'text/csv;charset=utf-8'});
                var a = document.createElement('a');

                a.href = URL.createObjectURL(blob);
                a.download = res.filename;
                document.body.appendChild(a);
                a.click();
                document.body.removeChild(a);
                self.$out.prepend($('<div class="alert alert-success" data-name="exported">').text('Downloaded ' + res.rows + ' rows. The export is recorded in the audit log.'));
            }, function () {
                self.$out.empty().append($('<div class="alert alert-danger">').text('The CSV could not be made.'));
            });
        }
    });
});
