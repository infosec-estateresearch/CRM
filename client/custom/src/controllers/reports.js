define('custom:controllers/reports', ['controller'], function (Dep) {

    // CRM-RPT-001: the Reports page for signed-in staff. The server checks the caller again on every request
    // (ReportsRoute); this only keeps API and portal users from a page that would not work.

    function staff(user) {
        return !!(user && !user.isPortal() && user.get('type') !== 'api');
    }

    return Dep.extend({

        checkAccessGlobal: function () {
            return staff(this.getUser());
        },

        checkAccess: function () {
            return staff(this.getUser());
        },

        actionIndex: function () {
            this.main('custom:views/reports/index', {});
        }
    });
});
