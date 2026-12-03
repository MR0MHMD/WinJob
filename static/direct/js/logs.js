/* WinDirect Unified Logs — Rich Event-Delegated Detail Modal (AJAX-safe) */
(function () {
    "use strict";

    document.addEventListener("click", function (evt) {
        var btn = evt.target.closest("[data-wd-log-detail]");
        if (!btn) return;

        var modalEl = document.getElementById("wdLogDetailModal");
        if (!modalEl || !window.bootstrap) return;

        var setText = function (id, val) {
            var el = document.getElementById(id);
            if (el) el.textContent = val || "—";
        };

        setText("wdLogModalRule", btn.dataset.rule);
        setText("wdLogModalTrigger", btn.dataset.trigger);
        setText("wdLogModalPage", "@" + (btn.dataset.page || "—"));
        setText("wdLogModalTime", btn.dataset.time);
        setText("wdLogModalCustomer", btn.dataset.customer);
        setText("wdLogModalStatus", btn.dataset.status);
        setText("wdLogModalIncoming", btn.dataset.incoming);
        setText("wdLogModalReply", btn.dataset.reply);
        setText("wdLogModalJson", btn.dataset.json);

        window.bootstrap.Modal.getOrCreateInstance(modalEl).show();
    });
})();
