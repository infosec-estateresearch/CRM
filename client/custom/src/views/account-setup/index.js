define('custom:views/account-setup/index', ['view'], function (Dep) {

    // First sign-in with a temporary password. The platform's own Change Password dialog (views/modals/change-password, the
    // one the profile menu opens) opens at once, and ends the session when the password is changed, exactly as it does
    // from the profile. No password field, request or rule is written here; the server enforces them.

    return Dep.extend({

        templateContent:
            '<div class="page-header"><h3>Choose your own password</h3></div>' +
            '<div class="record"><div class="panel panel-default"><div class="panel-body">' +
            '<p>You signed in with a temporary password. Choose a password of your own (at least 14 characters, with a ' +
            'letter, a number, and both upper and lower case). You will then be signed out; sign in again with the new password.</p>' +
            '<p><button class="btn btn-primary" data-action="changePassword">Change password</button> ' +
            '<button class="btn btn-default" data-action="logout">Sign out</button></p>' +
            '</div></div></div>',

        setup: function () {
            this.addActionHandler('changePassword', function () {
                this.openDialog();
            }.bind(this));

            this.addActionHandler('logout', function () {
                this.getRouter().logout();
            }.bind(this));
        },

        afterRender: function () {
            if (!this.opened) {
                this.opened = true;
                this.openDialog();
            }
        },

        openDialog: function () {
            this.createView('changePassword', 'views/modals/change-password', {
                userId: this.getUser().id
            }, function (view) {
                view.render();

                this.listenToOnce(view, 'changed', function () {
                    setTimeout(function () {
                        this.getBaseController().logout();
                    }.bind(this), 2000);
                }.bind(this));
            }.bind(this));
        }
    });
});
