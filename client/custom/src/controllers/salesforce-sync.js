define('custom:controllers/salesforce-sync', ['controller'], function (Dep) {

    // CRM-SYNC-001: the administrator-only "Salesforce Sync" page under Admin. The server checks the caller again on
    // every request (SyncRoute); this check only keeps everyone else from being shown a page that would not work.

    return Dep.extend({

        checkAccess: function () {
            var user = this.getUser();

            return !!(user && user.isAdmin() && !user.isPortal());
        },

        actionIndex: function () {
            this.main('custom:views/salesforce-sync/index', {});
        }
    });
});
