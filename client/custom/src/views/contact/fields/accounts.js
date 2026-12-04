define('custom:views/contact/fields/accounts', ['modules/crm/views/contact/fields/accounts'], function (Dep) {

    // CRM-UX-001: the Firms field of a contact (the one the New Contact screen uses). On top of the platform field it
    //  - shows, for every firm the search offers, the postcode, the head office it is a branch of and its group, so
    //    similarly named firms can be told apart;
    //  - offers the + button that creates a missing firm in a modal on top of the contact form (the contact's data is
    //    not touched; the typed text becomes the new firm's name; the new firm is selected on return);
    //  - asks before a contact's primary firm is replaced: by Set Primary, or by removing the primary firm while
    //    others remain (the platform then makes the next firm primary).
    // The firm is always chosen from the list or created in the modal: no identifier is typed.

    return Dep.extend({

        mandatorySelectAttributeList: ['billingAddressPostalCode', 'parentName', 'firmGroupName'],

        afterRender: function () {
            Dep.prototype.afterRender.call(this);

            if (!this.isEditMode() || !this.$element) {
                return;
            }

            // The platform clears the search box when it loses focus (which pressing + does), so what was typed is
            // kept here: it becomes the name of a firm created from the + button.
            this.typed = '';
            this.$element.on('input.firmTyped', function () {
                this.typed = String(this.$element.val() || '').trim();
            }.bind(this));

            try {
                this.$element.autocomplete('setOptions', {formatResult: this.formatFirm.bind(this)});
            } catch (e) {
                // The plain name list still works.
            }
        },

        formatFirm: function (suggestion) {
            var firm = suggestion.attributes || {};
            var name = firm.name || suggestion.value || '';
            var postcode = firm.billingAddressPostalCode ? firm.billingAddressPostalCode : 'no postcode';
            var branch = firm.parentName ? 'Branch of ' + firm.parentName : 'Not a branch';
            var group = firm.firmGroupName ? 'Group: ' + firm.firmGroupName : 'No group';

            var $option = $('<div>').addClass('firm-option');

            $option.append($('<div>').addClass('firm-option-name').css('font-weight', 'bold').text(name));
            $option.append($('<div>').addClass('firm-option-detail text-muted small')
                .text([postcode, branch, group].join(' · ')));

            return $option.html();
        },

        // The text typed in the search box becomes the name of the firm to create.
        getCreateAttributes: function () {
            var attributes = Dep.prototype.getCreateAttributes.call(this) || {};
            var typed = this.typed || '';

            if (typed) {
                attributes = Object.assign({}, attributes, {name: typed});
            }

            return attributes;
        },

        select: function (models) {
            Dep.prototype.select.call(this, models);

            this.typed = '';

            if (this.$element) {
                this.$element.val('');
            }
        },

        confirmReplace: function (message, confirmText, go, cancelled) {
            Espo.Ui.confirm(message, {
                confirmText: confirmText,
                cancelText: 'Cancel',
                confirmStyle: 'primary',
                backdrop: true,
                cancelCallback: cancelled || function () {}
            }, go);
        },

        // Set Primary (both ways the platform field offers it): ask before one firm replaces another.
        setPrimaryId: function (id) {
            var old = this.primaryId;

            if (!old || !id || old === id || this.replaceConfirmed) {
                return Dep.prototype.setPrimaryId.call(this, id);
            }

            this.confirmReplace(
                'Make ' + (this.nameHash[id] || 'this firm') + ' the primary firm instead of ' +
                    (this.nameHash[old] || 'the current primary firm') + '?',
                'Replace primary firm',
                function () {
                    this.replaceConfirmed = true;
                    Dep.prototype.setPrimaryId.call(this, id);
                    this.replaceConfirmed = false;
                    this.reRender();
                }.bind(this),
                function () {
                    this.reRender();
                }.bind(this)
            );
        },

        // Removing the primary firm while others remain makes the next one primary: say so, and ask.
        actionDeleteLink: function (id) {
            if (id !== this.primaryId || this.ids.length < 2) {
                return Dep.prototype.actionDeleteLink.call(this, id);
            }

            var next = this.ids.filter(function (other) {
                return other !== id;
            })[0];

            this.confirmReplace(
                (this.nameHash[id] || 'This firm') + ' is the primary firm. Removing it makes ' +
                    (this.nameHash[next] || 'the next firm') + ' the primary firm.',
                'Remove and replace',
                function () {
                    Dep.prototype.actionDeleteLink.call(this, id);
                }.bind(this)
            );
        }
    });
});
