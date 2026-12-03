define('custom:views/firm-group/panels/members', ['views/record/panels/relationship'], function (Dep) {

    // CRM-UX-001: the Members panel of a group. "Add firms" picks any number of firms and puts each one into this
    // group by the one guarded move (POST Account/action/moveToGroup), one request per firm, each naming the group the
    // firm is expected to be in now. Each move is checked, locked and recorded on its own, so a firm that was moved by
    // someone else meanwhile is refused (409) without stopping the others, and the result is shown firm by firm.
    // A firm that is in another group is moved only after one confirmation that names those firms and their groups.

    var ID_PATTERN = /^[A-Za-z0-9]+$/;

    return Dep.extend({

        setup: function () {
            Dep.prototype.setup.call(this);

            if (this.canAdd()) {
                this.buttonList.unshift({
                    title: 'Add firms',
                    action: 'addFirms',
                    html: '<span class="fas fa-plus"></span> Add firms'
                });
            }
        },

        canAdd: function () {
            return this.getAcl().checkScope('FirmGroup', 'edit') &&
                this.getAcl().checkModel(this.model, 'edit') &&
                this.model.get('identityStatus') === 'active';
        },

        actionAddFirms: function () {
            var self = this;

            this.createView('addFirms', 'views/modals/select-records', {
                scope: 'Account',
                multiple: true,
                createButton: false
            }, function (view) {
                view.render();

                self.listenToOnce(view, 'select', function (selected) {
                    if (!Array.isArray(selected)) {
                        Espo.Ui.warning('Select the firms from the list; "select all" is not available here.');

                        return;
                    }

                    var ids = [];

                    selected.forEach(function (model) {
                        if (model && ID_PATTERN.test(model.id || '') && ids.indexOf(model.id) < 0) {
                            ids.push(model.id);
                        }
                    });

                    if (ids.length) {
                        self.review(ids);
                    }
                });
            });
        },

        // The firms' groups as they are now (not as the picker saw them).
        review: function (ids) {
            var self = this;

            Espo.Ajax.getRequest('Account', {
                select: 'name,firmGroupId,firmGroupName',
                maxSize: ids.length,
                where: [{type: 'in', attribute: 'id', value: ids}]
            }).then(function (response) {
                var firms = (response.list || []).filter(function (firm) {
                    return ID_PATTERN.test(firm.id || '');
                });
                var already = firms.filter(function (firm) {
                    return firm.firmGroupId === self.model.id;
                });
                var todo = firms.filter(function (firm) {
                    return firm.firmGroupId !== self.model.id;
                });
                var elsewhere = todo.filter(function (firm) {
                    return !!firm.firmGroupId;
                });

                if (!todo.length) {
                    Espo.Ui.warning(already.length === 1 ? 'That firm is already in this group.' :
                        'Those firms are already in this group.');

                    return;
                }

                var message = 'Add ' + todo.length + (todo.length === 1 ? ' firm' : ' firms') + ' to ' +
                    (self.model.get('name') || 'this group') + '? Each change is recorded.';

                if (elsewhere.length) {
                    message += ' ' + elsewhere.length + (elsewhere.length === 1 ? ' firm is' : ' firms are') +
                        ' in another group and will be moved: ' + elsewhere.map(function (firm) {
                            return (firm.name || firm.id) + ' (now in ' + (firm.firmGroupName || 'another group') + ')';
                        }).join(', ') + '.';
                }

                Espo.Ui.confirm(message, {
                    confirmText: elsewhere.length ? 'Add and move' : 'Add',
                    cancelText: 'Cancel',
                    confirmStyle: 'primary',
                    backdrop: true
                }, function () {
                    self.moveOneByOne(todo, already);
                });
            }).catch(function (xhr) {
                if (xhr) {
                    xhr.errorIsHandled = true;
                }

                Espo.Ui.warning('The firms could not be read. Nothing was changed.');
            });
        },

        moveOneByOne: function (firms, already) {
            var self = this;
            var results = already.map(function (firm) {
                return {name: firm.name, text: 'already in this group'};
            });

            var next = function (index) {
                if (index >= firms.length) {
                    self.showResults(results);

                    return;
                }

                var firm = firms[index];

                Espo.Ajax.postRequest('Account/action/moveToGroup', {
                    id: firm.id,
                    expectedGroupId: firm.firmGroupId || null,
                    groupId: self.model.id
                }).then(function () {
                    results.push({name: firm.name, ok: true, text: firm.firmGroupId ? 'moved here' : 'added'});
                }).catch(function (xhr) {
                    if (xhr) {
                        xhr.errorIsHandled = true;
                    }

                    var status = xhr && xhr.status;

                    results.push({
                        name: firm.name,
                        text: status === 409 ? 'not moved: its group was changed by someone else' :
                            status === 400 ? 'not moved: this group takes no new members' :
                                'not moved: the change was refused'
                    });
                }).then(function () {
                    next(index + 1);
                });
            };

            next(0);
        },

        showResults: function (results) {
            var self = this;
            var $list = $('<ul>');

            results.forEach(function (result) {
                $list.append($('<li>').text((result.name || 'A firm') + ': ' + result.text));
            });

            var done = results.filter(function (result) {
                return result.ok;
            }).length;

            var dialog = Espo.Ui.dialog({
                className: 'dialog-firm-group-results',
                header: done + ' of ' + results.length + (results.length === 1 ? ' firm' : ' firms') + ' added',
                body: $('<div>').append($list).html(),
                backdrop: true,
                buttonList: [{
                    name: 'close',
                    text: 'Close',
                    onClick: function () {
                        dialog.close();
                    }
                }]
            });

            dialog.show();
            this.model.fetch();

            if (typeof self.actionRefresh === 'function') {
                self.actionRefresh();
            }
        }
    });
});
