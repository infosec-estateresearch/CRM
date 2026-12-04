define('custom:controllers/home', ['controllers/home'], function (Dep) {

    // The Home page is where a signed-in person lands. While the account still has a temporary password the server lets
    // it do almost nothing (AccountGate), and a native Home page would be a wall of refused requests. Instead this page
    // shows the one thing to do: the platform's own Change Password dialog. Everything else is the platform's Home.

    return Dep.extend({

        actionIndex: function () {
            if (this.getHelper().getAppParam('passwordChangeRequired')) {
                this.main('custom:views/account-setup/index', {});

                return;
            }

            Dep.prototype.actionIndex.call(this);
        }
    });
});
