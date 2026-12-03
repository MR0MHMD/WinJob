/* WinDirect Core UI — Luxury Confirm Modal, Global Toast Bridge & Contextual Guides */
(function () {
    "use strict";

    /* ------------------------------------------------------------------
       1. Global Toast Helper (Routes directly to parent/base.html ToastManager)
       ------------------------------------------------------------------ */
    window.wdToast = function (message, type) {
        const text = String(message || "").trim();
        if (!text) return;
        const level = type || "warning";
        try {
            if (typeof toastManager !== "undefined" && toastManager && typeof toastManager.show === "function") {
                toastManager.show(text, level);
                return;
            }
        } catch (_) { /* fallback below */ }
        if (typeof window.showNotificationModal === "function") {
            window.showNotificationModal("اطلاعیه", text, level);
        }
    };

    /* ------------------------------------------------------------------
       2. Luxury Global Confirm Modal (Zero native window.confirm)
       ------------------------------------------------------------------ */
    let activeConfirmResolve = null;

    window.wdConfirm = function (options) {
        const opts = typeof options === "string" ? { message: options } : (options || {});
        const modalEl = document.getElementById("wdGlobalConfirmModal");
        if (!modalEl || !window.bootstrap) {
            return Promise.resolve(true);
        }

        const titleEl = document.getElementById("wdConfirmModalTitle");
        const bodyEl = document.getElementById("wdConfirmModalBody");
        const submitBtn = document.getElementById("wdConfirmModalSubmit");
        const submitTextEl = document.getElementById("wdConfirmModalSubmitText");
        const iconWrap = document.getElementById("wdConfirmModalIconWrap");
        const iconEl = document.getElementById("wdConfirmModalIcon");

        if (titleEl) titleEl.textContent = opts.title || "تایید عملیات";
        if (bodyEl) bodyEl.textContent = opts.message || "آیا از انجام این عملیات اطمینان دارید؟";
        if (submitTextEl) submitTextEl.textContent = opts.confirmText || "تایید و انجام";

        const isWarning = opts.tone === "warning";
        if (iconWrap) iconWrap.classList.toggle("is-warning", isWarning);
        if (iconEl) {
            iconEl.className = isWarning ? "bi bi-question-circle-fill" : "bi bi-exclamation-triangle-fill";
        }
        if (submitBtn) {
            submitBtn.className = isWarning ? "btn btn-wd-primary" : "btn btn-wd-danger";
        }

        return new Promise(function (resolve) {
            activeConfirmResolve = resolve;
            const modal = window.bootstrap.Modal.getOrCreateInstance(modalEl);

            const onSubmit = function () {
                const res = activeConfirmResolve;
                activeConfirmResolve = null;
                cleanup();
                modal.hide();
                if (res) res(true);
            };

            const onHidden = function () {
                const res = activeConfirmResolve;
                activeConfirmResolve = null;
                cleanup();
                if (res) res(false);
            };

            function cleanup() {
                if (submitBtn) submitBtn.removeEventListener("click", onSubmit);
                modalEl.removeEventListener("hidden.bs.modal", onHidden);
            }

            if (submitBtn) submitBtn.addEventListener("click", onSubmit);
            modalEl.addEventListener("hidden.bs.modal", onHidden);
            modal.show();
        });
    };

    /* Global delegated interceptor for all form[data-wd-confirm] */
    document.addEventListener(
        "submit",
        function (e) {
            const form = e.target && e.target.closest ? e.target.closest("form[data-wd-confirm]") : null;
            if (!form) return;
            if (form.dataset.wdConfirmed === "1") {
                delete form.dataset.wdConfirmed;
                return;
            }
            const msg = (form.getAttribute("data-wd-confirm") || "").trim();
            if (!msg) return;
            e.preventDefault();
            e.stopImmediatePropagation();

            const title = form.getAttribute("data-wd-confirm-title") || "تایید حذف / انجام عملیات";
            const confirmText = form.getAttribute("data-wd-confirm-btn") || "بله، انجام شود";

            window.wdConfirm({ title: title, message: msg, confirmText: confirmText }).then(function (ok) {
                if (!ok) return;
                form.dataset.wdConfirmed = "1";
                if (typeof form.requestSubmit === "function") {
                    form.requestSubmit();
                } else {
                    form.submit();
                }
            });
        },
        true
    );

    /* ------------------------------------------------------------------
       3. Collapsible Contextual Page Guides
       ------------------------------------------------------------------ */
    function initGuides() {
        document.querySelectorAll("[data-wd-guide]").forEach(function (box) {
            const key = box.getAttribute("data-wd-guide") || "default";
            const storageKey = "wd_guide_open_" + key;
            const toggleBtn = box.querySelector("[data-wd-guide-toggle]");
            const bodyEl = box.querySelector("[data-wd-guide-body]");
            if (!toggleBtn || !bodyEl) return;

            function setOpen(open) {
                box.classList.toggle("is-open", open);
                bodyEl.classList.toggle("d-none", !open);
                toggleBtn.setAttribute("aria-expanded", open ? "true" : "false");
                try {
                    window.localStorage.setItem(storageKey, open ? "1" : "0");
                } catch (_) { /* noop */ }
            }

            let saved = null;
            try {
                saved = window.localStorage.getItem(storageKey);
            } catch (_) { saved = null; }
            if (saved === "1") {
                setOpen(true);
            }

            toggleBtn.addEventListener("click", function () {
                setOpen(!box.classList.contains("is-open"));
            });
        });
    }


    /* ------------------------------------------------------------------
       4. Sync / Action Button Lock + Loading Spinner
       ------------------------------------------------------------------ */
    document.addEventListener("submit", function (e) {
        const form = e.target && e.target.closest ? e.target.closest("form[data-wd-loading-form]") : null;
        if (!form || e.defaultPrevented) return;
        const btn = form.querySelector('button[type="submit"]');
        if (!btn) return;
        if (btn.disabled) {
            e.preventDefault();
            return;
        }
        btn.disabled = true;
        btn.classList.add("disabled");
        const loadingText = form.getAttribute("data-wd-loading-text") || "";
        const iconOnly = !btn.textContent.trim();
        if (iconOnly) {
            btn.innerHTML = '<i class="bi bi-arrow-repeat wd-spin"></i>';
        } else {
            btn.innerHTML = '<i class="bi bi-arrow-repeat wd-spin me-1"></i>' + (loadingText || "لطفاً صبر کنید...");
        }
    });

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", initGuides);
    } else {
        initGuides();
    }
})();
