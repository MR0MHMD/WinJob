/* ==========================================================================
   سوییچ زنده کارت/جدول + فیلتر و جستجوی AJAX بدون ریلود + مودال تایید اختصاصی
   ========================================================================== */

(function () {
    "use strict";

    function applyContainerView(container, mode, persist) {
        var storageKey = container.getAttribute("data-storage-key") || "wd_view_mode";
        var defaultMode = container.getAttribute("data-default-view") || "grid";
        if (mode !== "table" && mode !== "grid") {
            mode = defaultMode;
        }
        var tablePane = container.querySelector("[data-wd-pane='table']");
        var gridPane = container.querySelector("[data-wd-pane='grid']");
        var buttons = container.querySelectorAll("[data-wd-view-btn]");
        var hiddenInputs = container.querySelectorAll("input[name='view']");

        if (tablePane) tablePane.classList.toggle("d-none", mode !== "table");
        if (gridPane) gridPane.classList.toggle("d-none", mode !== "grid");
        buttons.forEach(function (btn) {
            btn.classList.toggle("is-active", btn.getAttribute("data-wd-view-btn") === mode);
        });
        hiddenInputs.forEach(function (inp) {
            inp.value = mode;
        });

        if (persist) {
            try {
                localStorage.setItem(storageKey, mode);
            } catch (e) {}
            var url = new URL(window.location.href);
            url.searchParams.set("view", mode);
            window.history.replaceState({}, "", url.toString());
        }
    }

    function getCurrentViewMode(container) {
        var storageKey = container.getAttribute("data-storage-key") || "wd_view_mode";
        var defaultMode = container.getAttribute("data-default-view") || "grid";
        var urlMode = new URLSearchParams(window.location.search).get("view");
        var savedMode = null;
        try {
            savedMode = localStorage.getItem(storageKey);
        } catch (e) {}
        return urlMode || savedMode || defaultMode;
    }

    function initViewSwitchers() {
        document.querySelectorAll("[data-wd-view-container]").forEach(function (container) {
            applyContainerView(container, getCurrentViewMode(container), false);

            container.addEventListener("click", function (event) {
                var btn = event.target.closest("[data-wd-view-btn]");
                if (!btn || !container.contains(btn)) return;
                applyContainerView(container, btn.getAttribute("data-wd-view-btn"), true);
            });
        });
    }

    function initAjaxFilters() {
        document.querySelectorAll("[data-wd-ajax-container]").forEach(function (container) {
            var regionSelector = container.getAttribute("data-wd-ajax-region") || "[data-wd-ajax-region]";
            var debounceTimer = null;
            var activeController = null;

            function loadUrl(targetUrl) {
                var region = container.querySelector(regionSelector);
                if (!region) {
                    window.location.href = targetUrl;
                    return;
                }

                if (activeController) {
                    activeController.abort();
                }
                activeController = typeof AbortController !== "undefined" ? new AbortController() : null;

                var urlObj = new URL(targetUrl, window.location.origin);
                var currentMode = getCurrentViewMode(container);
                if (!urlObj.searchParams.get("view") && currentMode) {
                    urlObj.searchParams.set("view", currentMode);
                }

                region.classList.add("is-loading");

                fetch(urlObj.toString(), {
                    headers: { "X-Requested-With": "XMLHttpRequest" },
                    signal: activeController ? activeController.signal : undefined,
                })
                    .then(function (resp) {
                        if (!resp.ok) throw new Error("HTTP " + resp.status);
                        return resp.text();
                    })
                    .then(function (html) {
                        var doc = new DOMParser().parseFromString(html, "text/html");
                        var nextRegion = doc.querySelector(regionSelector);
                        if (nextRegion) {
                            region.innerHTML = nextRegion.innerHTML;
                        }
                        var nextPills = doc.querySelector("[data-wd-filter-pills]");
                        var curPills = container.querySelector("[data-wd-filter-pills]");
                        if (nextPills && curPills) {
                            curPills.innerHTML = nextPills.innerHTML;
                        }
                        var nextChips = doc.querySelector("[data-wd-active-filters]");
                        var curChips = container.querySelector("[data-wd-active-filters]");
                        if (nextChips && curChips) {
                            curChips.innerHTML = nextChips.innerHTML;
                        }
                        window.history.replaceState({}, "", urlObj.toString());
                        applyContainerView(container, getCurrentViewMode(container), false);
                    })
                    .catch(function (err) {
                        if (err && err.name === "AbortError") return;
                    })
                    .finally(function () {
                        region.classList.remove("is-loading");
                    });
            }

            function submitFilterForm(form) {
                var params = new URLSearchParams(new FormData(form));
                params.set("view", getCurrentViewMode(container));
                var action = form.getAttribute("action") || window.location.pathname;
                loadUrl(action + "?" + params.toString());
            }

            container.addEventListener("click", function (event) {
                var link = event.target.closest("a[data-wd-ajax-link]");
                if (!link || !container.contains(link)) return;
                event.preventDefault();
                loadUrl(link.href);
            });

            container.addEventListener("submit", function (event) {
                var form = event.target.closest("form[data-wd-ajax-form]");
                if (!form || !container.contains(form)) return;
                event.preventDefault();
                submitFilterForm(form);
            });

            container.addEventListener("change", function (event) {
                var select = event.target.closest("form[data-wd-ajax-form] select");
                if (!select || !container.contains(select)) return;
                submitFilterForm(select.form);
            });

            container.addEventListener("input", function (event) {
                var input = event.target.closest("form[data-wd-ajax-form] input[name='q']");
                if (!input || !container.contains(input)) return;
                clearTimeout(debounceTimer);
                debounceTimer = setTimeout(function () {
                    submitFilterForm(input.form);
                }, 320);
            });
        });
    }

    function initConfirmModal() {
        var modalEl = document.getElementById("wdGlobalConfirmModal");
        if (!modalEl || typeof bootstrap === "undefined") return;

        var modal = new bootstrap.Modal(modalEl);
        var titleEl = document.getElementById("wdConfirmModalTitle");
        var bodyEl = document.getElementById("wdConfirmModalBody");
        var submitBtn = document.getElementById("wdConfirmModalSubmit");
        var pendingForm = null;

        document.addEventListener("submit", function (event) {
            var form = event.target;
            if (!form || !form.hasAttribute("data-wd-confirm")) return;
            if (form.dataset.wdConfirmed === "1") return;

            event.preventDefault();
            pendingForm = form;
            if (titleEl) {
                titleEl.textContent = form.getAttribute("data-wd-confirm-title") || "تایید عملیات";
            }
            if (bodyEl) {
                bodyEl.textContent =
                    form.getAttribute("data-wd-confirm") || "آیا از انجام این عملیات اطمینان دارید؟";
            }
            modal.show();
        });

        if (submitBtn) {
            submitBtn.addEventListener("click", function () {
                if (!pendingForm) return;
                pendingForm.dataset.wdConfirmed = "1";
                modal.hide();
                pendingForm.submit();
            });
        }
    }

    document.addEventListener("DOMContentLoaded", function () {
        initViewSwitchers();
        initAjaxFilters();
        initConfirmModal();
    });
})();
