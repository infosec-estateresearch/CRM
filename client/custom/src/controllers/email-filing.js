define('custom:controllers/email-filing', ['controller'], function (Dep) {

    // CRM-OUTLOOK-001: the "File email" page for signed-in staff (development walkthrough of the filing service). The server
    // checks the caller again on every request (EmailFilingRoute); this only keeps API and portal users from a page that
    // would not work. The platform asks checkAccessGlobal before any action of a controller.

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
            this.main('custom:views/email-filing/index', {});
        }
    });
});
