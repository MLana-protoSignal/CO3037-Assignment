var settings;

self.onInit = function() {

    var scope = self.ctx.$scope;

    var utils = scope.$injector.get(
        self.ctx.servicesMap.get('utils')
    );

    settings = utils.deepClone(self.ctx.settings) || {};

    // Input configuration
    var initialValue = Number(settings.defaultSeconds);

    if (!Number.isInteger(initialValue) ||
        initialValue < 0 ||
        initialValue > 100000) {
        initialValue = 0;
    }

    scope.secondsControl = scope.fb.control(initialValue);

    scope.executing = false;
    scope.statusText = "Ready";
    scope.statusClass = "status-idle";
    scope.responseText = "";

    // =================================
    // SEND TWO-WAY RPC
    // =================================

    scope.sendRPC = function() {

        if (scope.executing) return;

        var rawValue = scope.secondsControl.value;

        if (
            rawValue === null ||
            rawValue === undefined ||
            rawValue === ""
        ) {
            showError("Please enter a value!");
            return;
        }

        var seconds = Number(rawValue);

        if (
            !Number.isInteger(seconds) ||
            seconds < 0 ||
            seconds > 100000
        ) {
            showError(
                "Value must be an integer from 0 to 100000!"
            );
            return;
        }

        var method = settings.rpcMethod || "setPumpTime";
        var timeout = Number(settings.rpcTimeout) || 60000;

        var params = {
            seconds: seconds
        };

        scope.executing = true;
        scope.statusText = "Sending RPC...";
        scope.statusClass = "status-executing";
        scope.responseText = "";

        self.ctx.detectChanges();

        // Control API automatically uses Target Device
        self.ctx.controlApi.sendTwoWayCommand(
            method,
            params,
            timeout
        ).subscribe(

            function(response) {

                scope.executing = false;
                scope.statusText = "RPC SUCCESS";
                scope.statusClass = "status-success";

                scope.responseText =
                    typeof response === "string"
                        ? response
                        : JSON.stringify(response);

                self.ctx.controlApi.completedCommand();

                self.ctx.detectChanges();
            },

            function(error) {

                scope.executing = false;
                scope.statusText = "RPC FAILED";
                scope.statusClass = "status-error";

                scope.responseText =
                    error && error.error && error.error.message
                        ? error.error.message
                        : (error && error.message
                            ? error.message
                            : "Request failed or timed out");

                self.ctx.detectChanges();
            }
        );
    };

    function showError(message) {
        scope.statusText = message;
        scope.statusClass = "status-error";
        self.ctx.detectChanges();
    }

};

self.typeParameters = function() {
    return {
        singleEntity: true,
        dataKeysOptional: true
    };
};