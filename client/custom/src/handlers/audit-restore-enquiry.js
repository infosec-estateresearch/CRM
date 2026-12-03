define([], function () {

    // "Restore enquiry" on a business audit record of kind "enquiryDeleted". A deleted enquiry cannot be opened
    // by a standard user (the platform shows deleted records to administrators only), so the restore starts here,
    // from the audit record that names it. The button calls the one guarded restore route
    // (POST Opportunity/action/restoreDeleted), which writes the restoration's audit record in the same
    // transaction and refuses when that record cannot be stored. Nothing is restored from the browser alone.

    var ID_PATTERN = /^[A-Za-z0-9]+$/;

    var Handler = function (view) {
        this.view = view;
    };

    Handler.prototype.isAvailable = function () {
        var model = this.view.model;

        return !!model &&
            model.get('kind') === 'enquiryDeleted' &&
            model.get('entityType') === 'Opportunity' &&
            ID_PATTERN.test(model.get('recordId') || '');
    };

    Handler.prototype.restoreEnquiry = function () {
        var view = this.view;
        var id = view.model.get('recordId');

        if (!this.isAvailable()) {
            return;
        }

        Espo.Ui.confirm('Restore this enquiry? The restoration is recorded.', {
            confirmText: 'Restore',
            cancelText: 'Cancel',
        }, function () {
            Espo.Ajax.postRequest('Opportunity/action/restoreDeleted', {id: id})
                .then(function () {
                    Espo.Ui.success('The enquiry was restored.');
                    view.model.fetch();
                })
                .catch(function (xhr) {
                    var status = xhr && xhr.status;

                    // The platform's own error text is kept; a 409 means it is not deleted now.
                    Espo.Ui.warning(status === 409
                        ? 'This enquiry is not deleted now, so there is nothing to restore.'
                        : 'The enquiry could not be restored. Nothing was changed.');
                });
        });
    };

    return Handler;
});
