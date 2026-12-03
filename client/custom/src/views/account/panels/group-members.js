define('custom:views/account/panels/group-members', ['views/record/panels/bottom'], function (Dep) {

    // CRM-FG-001: the "Group Members" panel of a firm. It shows the firm's group, the other firms in it, and (for a
    // user who may manage groups) the controls to add the firm to a group, move it, or take it out. Every change is
    // the one guarded move (POST Account/action/moveToGroup), which states the group the firm is expected to be in
    // now: if someone moved the firm meanwhile the server refuses (409) and nothing is changed here.

    var PAGE = 10;
    var ID_PATTERN = /^[A-Za-z0-9]+$/;

    return Dep.extend({

        templateContent: '<div class="fg-panel" data-name="groupMembers"></div>',

        setup: function () {
            Dep.prototype.setup.call(this);

            this.peers = [];
            this.peerTotal = 0;
            this.state = 'loading';

            this.listenTo(this.model, 'sync', function () {
                this.load(false);
            });
        },

        afterRender: function () {
            this.load(false);
        },

        canManage: function () {
            return this.getAcl().checkScope('FirmGroup', 'edit') && this.getAcl().checkModel(this.model, 'edit');
        },

        groupId: function () {
            var id = this.model.get('firmGroupId');

            return id && ID_PATTERN.test(id) ? id : null;
        },

        load: function (more) {
            var self = this;
            var groupId = this.groupId();
            var offset = more ? this.peers.length : 0;

            if (!groupId) {
                this.peers = [];
                this.peerTotal = 0;
                this.state = 'ready';
                this.paint();

                return;
            }

            Espo.Ajax.getRequest('Account', {
                select: 'name,billingAddressPostalCode,type,phoneNumber',
                where: [
                    {type: 'equals', attribute: 'firmGroupId', value: groupId},
                    {type: 'notEquals', attribute: 'id', value: this.model.id}
                ],
                orderBy: 'name',
                order: 'asc',
                maxSize: PAGE,
                offset: offset
            }).then(function (response) {
                if (groupId !== self.groupId()) {
                    return;
                }

                self.peers = (more ? self.peers : []).concat(response.list || []);
                self.peerTotal = response.total || 0;
                self.state = 'ready';
                self.paint();
            }).catch(function (xhr) {
                if (xhr) {
                    xhr.errorIsHandled = true;
                }

                self.state = 'failed';
                self.paint();
            });
        },

        button: function (label, action, style) {
            return $('<button type="button" class="btn btn-' + (style || 'default') + ' btn-sm"></button>')
                .attr('data-action', action)
                .css('margin-right', '6px')
                .text(label);
        },

        paint: function () {
            var self = this;
            var $root = this.$el.find('.fg-panel').empty();
            var groupId = this.groupId();
            var $head = $('<div class="fg-head" style="margin-bottom: 10px;"></div>');

            if (this.state === 'loading') {
                $root.append($('<p class="text-muted fg-state"></p>').text('Loading...'));

                return;
            }

            if (this.state === 'failed') {
                $root.append($('<p class="text-danger fg-state"></p>').text('The group could not be read.'));

                return;
            }

            if (!groupId) {
                $head.append($('<span class="fg-none"></span>').text('Not part of a group. '));

                if (this.canManage()) {
                    $head.append(this.button('Add to group', 'fgAdd'));
                }

                $root.append($head);
            } else {
                var name = this.model.get('firmGroupName') || groupId;

                $head.append($('<span class="fg-group"></span>').append(
                    document.createTextNode('Group: '),
                    $('<a class="fg-group-link"></a>').attr('href', '#FirmGroup/view/' + groupId).text(name)
                ));
                $head.append($('<span class="text-muted fg-count"></span>').css('margin', '0 12px').text(
                    this.peerTotal === 1 ? '1 other firm' : this.peerTotal + ' other firms'
                ));

                if (this.canManage()) {
                    $head.append(this.button('Change group', 'fgChange'));
                    $head.append(this.button('Remove from group', 'fgRemove'));
                }

                $root.append($head);

                if (!this.peers.length) {
                    $root.append($('<p class="text-muted fg-empty"></p>').text('No other firms in this group.'));
                } else {
                    var $table = $('<table class="table table-hover table-condensed fg-peers"></table>');

                    $table.append($('<thead></thead>').append($('<tr></tr>').append(
                        ['Name', 'Postcode', 'Tier', 'Phone'].map(function (label) {
                            return $('<th></th>').text(label);
                        })
                    )));

                    var $body = $('<tbody></tbody>');

                    this.peers.forEach(function (peer) {
                        if (!ID_PATTERN.test(peer.id || '')) {
                            return;
                        }

                        $body.append($('<tr class="fg-peer"></tr>').attr('data-id', peer.id).append(
                            $('<td></td>').append($('<a></a>').attr('href', '#Account/view/' + peer.id).text(peer.name || '')),
                            $('<td></td>').text(peer.billingAddressPostalCode || ''),
                            $('<td></td>').text(peer.type || ''),
                            $('<td></td>').text(peer.phoneNumber || '')
                        ));
                    });

                    $table.append($body);
                    $root.append($table);

                    if (this.peers.length < this.peerTotal) {
                        $root.append(this.button('Show more', 'fgMore'));
                    }
                }
            }

            $root.find('[data-action="fgAdd"], [data-action="fgChange"]').on('click', function () {
                self.chooseGroup();
            });
            $root.find('[data-action="fgRemove"]').on('click', function () {
                self.confirmMove(null, 'Remove this firm from its group? The change is recorded.', 'Remove');
            });
            $root.find('[data-action="fgMore"]').on('click', function () {
                self.load(true);
            });
        },

        chooseGroup: function () {
            var self = this;

            this.createView('selectGroup', 'views/modals/select-records', {
                scope: 'FirmGroup',
                multiple: false,
                createButton: false,
                primaryFilterName: 'active'
            }, function (view) {
                view.render();

                self.listenToOnce(view, 'select', function (selected) {
                    var group = Array.isArray(selected) ? selected[0] : selected;

                    if (!group || !ID_PATTERN.test(group.id || '')) {
                        return;
                    }

                    if (group.id === self.groupId()) {
                        Espo.Ui.warning('The firm is already in that group.');

                        return;
                    }

                    self.confirmMove(
                        group.id,
                        (self.groupId() ? 'Move this firm to ' : 'Add this firm to ') + (group.get ? group.get('name') : group.name) +
                            '? The change is recorded.',
                        self.groupId() ? 'Move' : 'Add'
                    );
                });
            });
        },

        confirmMove: function (target, message, confirmText) {
            var self = this;

            Espo.Ui.confirm(message, {confirmText: confirmText, cancelText: 'Cancel'}, function () {
                self.move(target);
            });
        },

        move: function (target) {
            var self = this;

            Espo.Ajax.postRequest('Account/action/moveToGroup', {
                id: this.model.id,
                expectedGroupId: this.groupId(),
                groupId: target
            }).then(function () {
                Espo.Ui.success(target ? 'The firm was moved.' : 'The firm was taken out of its group.');
                self.model.fetch();
            }).catch(function (xhr) {
                if (xhr) {
                    xhr.errorIsHandled = true;
                }

                var status = xhr && xhr.status;

                Espo.Ui.warning(status === 409
                    ? 'The firm\'s group was changed by someone else. It has been reloaded and nothing was changed.'
                    : status === 400
                        ? 'That group takes no new members. Nothing was changed.'
                        : 'The firm could not be moved. Nothing was changed.');

                self.model.fetch();
            });
        }
    });
});
