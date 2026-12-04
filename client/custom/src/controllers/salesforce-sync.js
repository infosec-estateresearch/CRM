define('custom:controllers/salesforce-sync', ['controller'], function (Dep) {

    // CRM-SYNC-001: the administrator-only "Salesforce Sync" page under Admin. The server checks the caller again on
    // every request (SyncRoute); this check only keeps everyone else from being shown a page that would not work.
    // The platform asks checkAccessGlobal before any action of a controller (checkAccess only on request).

    function administrator(user) {
        return !!(user && user.isAdmin() && !user.isPortal());
    }

    return Dep.extend({

        checkAccessGlobal: function () {
            return administrator(this.getUser());
        },

        checkAccess: function () {
            return administrator(this.getUser());
        },

        actionIndex: function () {
            this.main('custom:views/salesforce-sync/index', {});
        }
    });
});
