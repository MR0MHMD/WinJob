/* WinDirect — Smart Forms List, Studio & Submissions Database Controller */
(function () {
    "use strict";

    const KIND_LABELS = {
        text: "متن آزاد",
        phone: "شماره تماس",
        email: "ایمیل",
        number: "عدد",
        choice: "انتخابی (چندگزینه‌ای)",
    };


    function bindPointerReorder(containerEl, rowSelector, getList, onReorder) {
        if (!containerEl) return;
        let dragFromIdx = -1;
        let dragOverIdx = -1;

        containerEl.addEventListener("pointerdown", function (e) {
            const handle = e.target.closest(".wd-drag-handle");
            if (!handle) return;
            const row = handle.closest(rowSelector);
            if (!row) return;
            e.preventDefault();
            dragFromIdx = parseInt(row.getAttribute("data-idx") || row.getAttribute("data-midx") || "-1", 10);
            if (dragFromIdx < 0) return;
            dragOverIdx = dragFromIdx;
            row.classList.add("is-dragging");
            try { handle.setPointerCapture(e.pointerId); } catch (_) {}

            function onMove(ev) {
                const rows = Array.prototype.slice.call(containerEl.querySelectorAll(rowSelector));
                let targetIdx = dragOverIdx;
                rows.forEach(function (r, idx) {
                    r.classList.remove("is-drag-over");
                    const rect = r.getBoundingClientRect();
                    if (ev.clientY >= rect.top && ev.clientY <= rect.bottom) {
                        targetIdx = idx;
                    }
                });
                dragOverIdx = targetIdx;
                if (rows[targetIdx] && targetIdx !== dragFromIdx) {
                    rows[targetIdx].classList.add("is-drag-over");
                }
            }

            function onUp() {
                window.removeEventListener("pointermove", onMove);
                window.removeEventListener("pointerup", onUp);
                window.removeEventListener("pointercancel", onUp);
                containerEl.querySelectorAll(rowSelector).forEach(function (r) {
                    r.classList.remove("is-dragging", "is-drag-over");
                });
                if (dragFromIdx >= 0 && dragOverIdx >= 0 && dragFromIdx !== dragOverIdx) {
                    const arr = getList();
                    const moved = arr.splice(dragFromIdx, 1)[0];
                    arr.splice(dragOverIdx, 0, moved);
                    onReorder();
                }
                dragFromIdx = -1;
                dragOverIdx = -1;
            }

            window.addEventListener("pointermove", onMove);
            window.addEventListener("pointerup", onUp);
            window.addEventListener("pointercancel", onUp);
        });
    }

    function escapeHtml(str) {
        return String(str || "")
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#39;");
    }

    /* ------------------------------------------------------------------
       1. Shared View Switcher (Grid / Table) & Delete Confirmation
       ------------------------------------------------------------------ */
    function initViewSwitcherAndConfirms() {
        const toggleBtns = document.querySelectorAll("[data-wd-view]");
        const viewInput = document.getElementById("wdFmViewInput");
        const panes = document.querySelectorAll("[data-wd-view-pane]");

        toggleBtns.forEach(function (btn) {
            btn.addEventListener("click", function () {
                const mode = btn.getAttribute("data-wd-view");
                toggleBtns.forEach(function (b) {
                    b.classList.toggle("is-active", b === btn);
                });
                panes.forEach(function (pane) {
                    pane.classList.toggle("d-none", pane.getAttribute("data-wd-view-pane") !== mode);
                });
                if (viewInput) viewInput.value = mode;
                try {
                    const url = new URL(window.location.href);
                    url.searchParams.set("view", mode);
                    window.history.replaceState({}, "", url.toString());
                } catch (_) { /* noop */ }
            });
        });

        
    }

    /* ------------------------------------------------------------------
       2. Submissions Detail Modal & Database Table Controller
       ------------------------------------------------------------------ */
    function initSubmissionsModal() {
        const modalEl = document.getElementById("wdSubDetailModal");
        if (!modalEl) return;

        const senderEl = document.getElementById("wdSubModalSender");
        const statusEl = document.getElementById("wdSubModalStatus");
        const dateEl = document.getElementById("wdSubModalDate");
        const qaListEl = document.getElementById("wdSubModalQaList");

        document.querySelectorAll("[data-wd-sub-open]").forEach(function (btn) {
            btn.addEventListener("click", function () {
                const sender = btn.getAttribute("data-sender") || "—";
                const statusText = btn.getAttribute("data-status") || "—";
                const statusCode = btn.getAttribute("data-status-code") || "";
                const dateText = btn.getAttribute("data-date") || "—";
                let qaItems = [];
                try {
                    qaItems = JSON.parse(btn.getAttribute("data-qa") || "[]") || [];
                } catch (_) { qaItems = []; }

                if (senderEl) senderEl.textContent = sender;
                if (dateEl) dateEl.textContent = dateText;
                if (statusEl) {
                    statusEl.textContent = statusText;
                    statusEl.className = "wd-badge " + (
                        statusCode === "completed" ? "is-connected" :
                        statusCode === "active" ? "is-warning" : "is-danger"
                    );
                }

                if (qaListEl) {
                    if (!qaItems.length) {
                        qaListEl.innerHTML = '<div class="text-muted text-center py-3">پاسخی برای نمایش ثبت نشده است.</div>';
                    } else {
                        qaListEl.innerHTML = qaItems.map(function (item) {
                            return (
                                '<div class="wd-sub-qa-item">' +
                                    '<div class="wd-sub-qa-q">سؤال ' + item.index + ': ' + escapeHtml(item.prompt) + '</div>' +
                                    '<div class="wd-sub-qa-a">' + escapeHtml(item.answer || "بدون پاسخ") + '</div>' +
                                '</div>'
                            );
                        }).join("");
                    }
                }

                if (window.bootstrap) {
                    window.bootstrap.Modal.getOrCreateInstance(modalEl).show();
                }
            });
        });
    }

    function initSubmissionsDatabase() {
        const filterForm = document.getElementById("wdDbFilterForm");
        const sortSel = document.getElementById("wdDbSortSelect");
        const perPageSel = document.getElementById("wdDbPerPageSelect");

        [sortSel, perPageSel].forEach(function (sel) {
            if (sel && filterForm) {
                sel.addEventListener("change", function () {
                    filterForm.submit();
                });
            }
        });

        /* Column Visibility Persistence */
        const colMenu = document.getElementById("wdDbColMenu");
        const colResetBtn = document.getElementById("wdDbColResetBtn");
        const tableEl = document.getElementById("wdDbTable");

        if (colMenu && tableEl) {
            const formId = colMenu.getAttribute("data-form-id") || "0";
            const storageKey = "wd_form_hidden_cols_" + formId;
            const toggles = Array.prototype.slice.call(colMenu.querySelectorAll("[data-col-toggle]"));

            function loadHiddenCols() {
                try {
                    const parsed = JSON.parse(window.localStorage.getItem(storageKey) || "[]");
                    return Array.isArray(parsed) ? parsed : [];
                } catch (_) {
                    return [];
                }
            }

            function saveHiddenCols(hiddenList) {
                try {
                    window.localStorage.setItem(storageKey, JSON.stringify(hiddenList));
                } catch (_) { /* noop */ }
            }

            function applyColumnVisibility() {
                const hidden = [];
                toggles.forEach(function (cb) {
                    const key = cb.getAttribute("data-col-toggle");
                    const visible = !!cb.checked;
                    if (!visible) hidden.push(key);
                    tableEl.querySelectorAll('[data-col-key="' + key + '"]').forEach(function (cell) {
                        cell.classList.toggle("d-none", !visible);
                    });
                });
                saveHiddenCols(hidden);
            }

            const initialHidden = loadHiddenCols();
            toggles.forEach(function (cb) {
                const key = cb.getAttribute("data-col-toggle");
                if (initialHidden.indexOf(key) >= 0) {
                    cb.checked = false;
                }
                cb.addEventListener("change", applyColumnVisibility);
            });
            applyColumnVisibility();

            if (colResetBtn) {
                colResetBtn.addEventListener("click", function () {
                    toggles.forEach(function (cb) { cb.checked = true; });
                    applyColumnVisibility();
                });
            }
        }

        /* Quick Copy Button (Phone / Email) */
        document.querySelectorAll("[data-wd-copy]").forEach(function (btn) {
            btn.addEventListener("click", function () {
                const text = btn.getAttribute("data-wd-copy") || "";
                if (!text) return;
                const markCopied = function () {
                    btn.classList.add("is-copied");
                    const ico = btn.querySelector("i");
                    if (ico) ico.className = "bi bi-check2";
                    window.setTimeout(function () {
                        btn.classList.remove("is-copied");
                        if (ico) ico.className = "bi bi-copy";
                    }, 1500);
                };
                if (navigator.clipboard && navigator.clipboard.writeText) {
                    navigator.clipboard.writeText(text).then(markCopied).catch(markCopied);
                } else {
                    const ta = document.createElement("textarea");
                    ta.value = text;
                    document.body.appendChild(ta);
                    ta.select();
                    try { document.execCommand("copy"); } catch (_) {}
                    document.body.removeChild(ta);
                    markCopied();
                }
            });
        });

        /* Bulk Selection & Delete Bar */
        const selectAll = document.getElementById("wdDbSelectAll");
        const rowChecks = Array.prototype.slice.call(document.querySelectorAll(".wd-db-row-check"));
        const bulkForm = document.getElementById("wdDbBulkForm");
        const selCountEl = document.getElementById("wdDbSelectedCount");
        const clearSelBtn = document.getElementById("wdDbClearSelBtn");

        if (bulkForm && rowChecks.length) {
            function syncBulkBar() {
                const checked = rowChecks.filter(function (c) { return c.checked; });
                rowChecks.forEach(function (c) {
                    const tr = c.closest("tr");
                    if (tr) tr.classList.toggle("is-selected", c.checked);
                });
                if (selectAll) {
                    selectAll.checked = checked.length === rowChecks.length;
                    selectAll.indeterminate = checked.length > 0 && checked.length < rowChecks.length;
                }
                if (selCountEl) selCountEl.textContent = String(checked.length);
                bulkForm.classList.toggle("d-none", checked.length === 0);

                bulkForm.querySelectorAll('input[name="selected_ids"]').forEach(function (el) {
                    el.remove();
                });
                checked.forEach(function (c) {
                    const inp = document.createElement("input");
                    inp.type = "hidden";
                    inp.name = "selected_ids";
                    inp.value = c.value;
                    bulkForm.appendChild(inp);
                });
            }

            if (selectAll) {
                selectAll.addEventListener("change", function () {
                    rowChecks.forEach(function (c) { c.checked = selectAll.checked; });
                    syncBulkBar();
                });
            }
            rowChecks.forEach(function (c) {
                c.addEventListener("change", syncBulkBar);
            });
            if (clearSelBtn) {
                clearSelBtn.addEventListener("click", function () {
                    rowChecks.forEach(function (c) { c.checked = false; });
                    syncBulkBar();
                });
            }
        }
    }

    /* ------------------------------------------------------------------
       3. Form Studio Builder
       ------------------------------------------------------------------ */
    function initFormStudio() {
        const form = document.getElementById("wdFormBuilder");
        if (!form) return;

        const maxQuestions = parseInt(form.getAttribute("data-max-questions") || "20", 10);
        const questionsJsonInput = document.getElementById("wdFmQuestionsJson");
        const connInput = document.getElementById("wdFmConnection");
        const nameInput = document.getElementById("wdFmName");
        const cancelInput = document.getElementById("wdFmCancel");
        const completionInput = document.getElementById("wdFmCompletion");

        /* Interactive Record Settings Controls */
        const saveIncCheckbox = document.getElementById("wdFmSaveIncomplete");
        const saveIncCard = document.getElementById("wdFmSaveIncompleteCard");
        const storageBadge = document.getElementById("wdFmStorageBadge");
        const storageBadgeText = document.getElementById("wdFmStorageBadgeText");
        const policyRadios = form.querySelectorAll('input[name="duplicate_policy"]');
        const timeoutRadios = form.querySelectorAll('input[name="session_timeout_minutes"]');
        const alreadySubmittedWrap = document.getElementById("wdFmAlreadySubmittedWrap");

        function syncSaveIncompleteUI() {
            if (!saveIncCheckbox) return;
            const checked = !!saveIncCheckbox.checked;
            if (saveIncCard) saveIncCard.classList.toggle("is-checked", checked);
            if (storageBadge) {
                storageBadge.classList.toggle("is-live", checked);
                storageBadge.classList.toggle("is-clean", !checked);
                const ico = storageBadge.querySelector("i");
                if (ico) {
                    ico.className = checked ? "bi bi-lightning-charge-fill" : "bi bi-check-circle-fill";
                }
            }
            if (storageBadgeText) {
                storageBadgeText.textContent = checked
                    ? "ذخیره لحظه‌ای (شامل ناقص‌ها)"
                    : "فقط پاسخ‌های تکمیل‌شده";
            }
        }

        function syncDuplicatePolicyUI() {
            let selectedVal = "new_record";
            policyRadios.forEach(function (radio) {
                const card = radio.closest(".wd-fm-policy-card");
                if (card) card.classList.toggle("is-active", radio.checked);
                if (radio.checked) selectedVal = radio.value;
            });
            if (alreadySubmittedWrap) {
                alreadySubmittedWrap.classList.toggle("d-none", selectedVal !== "block");
            }
        }

        function syncTimeoutPillsUI() {
            timeoutRadios.forEach(function (radio) {
                const pill = radio.closest(".wd-fm-timeout-pill");
                if (pill) pill.classList.toggle("is-active", radio.checked);
            });
        }

        if (saveIncCheckbox) {
            saveIncCheckbox.addEventListener("change", syncSaveIncompleteUI);
            syncSaveIncompleteUI();
        }
        policyRadios.forEach(function (radio) {
            radio.addEventListener("change", syncDuplicatePolicyUI);
        });
        syncDuplicatePolicyUI();
        timeoutRadios.forEach(function (radio) {
            radio.addEventListener("change", syncTimeoutPillsUI);
        });
        syncTimeoutPillsUI();

        const listEl = document.getElementById("wdFmQuestionsList");
        const emptyEl = document.getElementById("wdFmEmptyQuestions");
        const countBadgeEl = document.getElementById("wdFmCountBadge");
        const addBtn = document.getElementById("wdFmAddBtn");
        const addFirstBtn = document.getElementById("wdFmAddFirstBtn");
        const previewBodyEl = document.getElementById("wdFmPreviewBody");
        const previewUsernameEl = document.getElementById("wdFmPreviewUsername");
        const previewAvatarEl = document.getElementById("wdFmPreviewAvatar");

        let questions = [];
        let connectionsMeta = {};
        try {
            const rawQ = document.getElementById("wdFmExistingQuestions");
            if (rawQ) questions = JSON.parse(rawQ.textContent || "[]") || [];
        } catch (_) { questions = []; }
        try {
            const rawM = document.getElementById("wdFmConnectionsMeta");
            if (rawM) connectionsMeta = JSON.parse(rawM.textContent || "{}") || {};
        } catch (_) { connectionsMeta = {}; }

        /* Smart Page Picker */
        const pickedBox = document.getElementById("wdFmPickedBox");
        const pickPageBtn = document.getElementById("wdFmPickPageBtn");
        const pickedName = document.getElementById("wdFmPickedName");
        const pickedAvatar = document.getElementById("wdFmPickedAvatar");
        const pagePickerModalEl = document.getElementById("wdFmPagePickerModal");

        function syncSelectedPageUI() {
            const cid = connInput ? String(connInput.value || "").trim() : "";
            const meta = connectionsMeta[cid];

            if (meta) {
                if (previewUsernameEl) previewUsernameEl.textContent = meta.username;
                if (previewAvatarEl) {
                    previewAvatarEl.innerHTML = meta.avatar_url
                        ? '<img src="' + escapeHtml(meta.avatar_url) + '" alt="">'
                        : '<i class="bi bi-instagram"></i>';
                }
                if (pickedBox && pickPageBtn) {
                    pickedBox.classList.remove("d-none");
                    pickPageBtn.classList.add("d-none");
                    if (pickedName) pickedName.textContent = "@" + meta.username;
                    if (pickedAvatar) {
                        pickedAvatar.innerHTML = meta.avatar_url
                            ? '<img src="' + escapeHtml(meta.avatar_url) + '" alt="">'
                            : '<i class="bi bi-instagram"></i>';
                    }
                }
            } else if (pickedBox && pickPageBtn) {
                pickedBox.classList.add("d-none");
                pickPageBtn.classList.remove("d-none");
            }

            document.querySelectorAll("[data-pick-conn]").forEach(function (cardBtn) {
                cardBtn.classList.toggle("is-selected", cardBtn.getAttribute("data-pick-conn") === cid);
            });
        }

        document.querySelectorAll("[data-pick-conn]").forEach(function (cardBtn) {
            cardBtn.addEventListener("click", function () {
                const cid = cardBtn.getAttribute("data-pick-conn");
                if (connInput) connInput.value = cid;
                syncSelectedPageUI();
                if (pagePickerModalEl && window.bootstrap) {
                    const inst = window.bootstrap.Modal.getInstance(pagePickerModalEl);
                    if (inst) inst.hide();
                }
            });
        });

        /* Render List & Live Chat Preview */
        function renderPreview() {
            if (!previewBodyEl) return;
            const formTitle = (nameInput ? nameInput.value : "").trim() || "فرم هوشمند";
            const cancelWord = (cancelInput ? cancelInput.value : "").trim() || "لغو";
            const completionMsg = (completionInput ? completionInput.value : "").trim() || "پاسخ‌های شما ثبت شد.";

            const introBubble =
                '<div class="wd-chat-bubble is-bot">' +
                    '📋 <strong>' + escapeHtml(formTitle) + '</strong>\n' +
                    'لطفاً فقط به سؤالاتی که پرسیده می‌شود پاسخ دهید.\n' +
                    'هر زمان خواستید از فرم خارج شوید، روی دکمه زیر بزنید یا «' + escapeHtml(cancelWord) + '» بفرستید:' +
                    '<div class="wd-chat-cancel-btn">انصراف از فرم ❌</div>' +
                '</div>';

            if (!questions.length) {
                previewBodyEl.innerHTML =
                    introBubble +
                    '<div class="wd-chat-bubble is-bot text-muted">سؤال‌های فرم پس از افزودن اینجا نمایش داده می‌شوند...</div>';
                return;
            }

            let html = introBubble;
            questions.slice(0, 3).forEach(function (q, idx) {
                let qText = "سؤال " + (idx + 1) + " از " + questions.length + ":\n" + q.prompt;
                if (q.kind === "choice" && q.options) {
                    const opts = q.options.split(/\r?\n/).map(function (s) { return s.trim(); }).filter(Boolean);
                    if (opts.length) {
                        qText += "\n" + opts.map(function (o, i) { return (i + 1) + ". " + o; }).join("\n");
                    }
                }
                html += '<div class="wd-chat-bubble is-bot">' + escapeHtml(qText) + '</div>';
                html += '<div class="wd-chat-bubble is-user">' + (idx === 0 ? "پاسخ نمونه کاربر" : "...") + '</div>';
            });

            if (questions.length > 3) {
                html += '<div class="text-center small text-muted">+ ' + (questions.length - 3) + ' سؤال دیگر</div>';
            }

            html += '<div class="wd-chat-bubble is-bot">✅ ' + escapeHtml(completionMsg) + '</div>';
            previewBodyEl.innerHTML = html;
        }

        function renderAll() {
            if (countBadgeEl) countBadgeEl.textContent = questions.length + " / " + maxQuestions;
            if (addBtn) addBtn.disabled = questions.length >= maxQuestions;
            if (questionsJsonInput) questionsJsonInput.value = JSON.stringify(questions);

            if (!questions.length) {
                if (listEl) listEl.innerHTML = "";
                if (emptyEl) emptyEl.classList.remove("d-none");
            } else {
                if (emptyEl) emptyEl.classList.add("d-none");
                if (listEl) {
                    listEl.innerHTML = questions.map(function (q, idx) {
                        const kindLbl = KIND_LABELS[q.kind] || q.kind;
                        const optsCount = q.kind === "choice"
                            ? (q.options || "").split(/\r?\n/).filter(function (s) { return s.trim(); }).length
                            : 0;
                        return (
                            '<div class="wd-fm-q-row" data-idx="' + idx + '">' +
                                '<span class="wd-drag-handle" title="بکشید و جابه‌جا کنید"><i class="bi bi-grip-vertical"></i></span>' +
                                '<span class="wd-fm-q-num">' + (idx + 1) + '</span>' +
                                '<div class="wd-fm-q-body">' +
                                    '<div class="wd-fm-q-prompt">' + escapeHtml(q.prompt) + '</div>' +
                                    '<div class="wd-fm-q-meta">' +
                                        '<span class="wd-badge is-violet">' + escapeHtml(kindLbl) + '</span>' +
                                        (optsCount ? '<span class="wd-badge is-blue">' + optsCount + ' گزینه</span>' : '') +
                                    '</div>' +
                                '</div>' +
                                '<div class="wd-fm-q-actions">' +
                                    '<button type="button" class="btn btn-wd-ghost btn-sm" data-act="up" ' + (idx === 0 ? "disabled" : "") + ' title="بالا"><i class="bi bi-arrow-up"></i></button>' +
                                    '<button type="button" class="btn btn-wd-ghost btn-sm" data-act="down" ' + (idx === questions.length - 1 ? "disabled" : "") + ' title="پایین"><i class="bi bi-arrow-down"></i></button>' +
                                    '<button type="button" class="btn btn-wd-ghost btn-sm" data-act="edit" title="ویرایش"><i class="bi bi-pencil"></i></button>' +
                                    '<button type="button" class="btn btn-wd-danger-ghost btn-sm" data-act="delete" title="حذف"><i class="bi bi-trash3"></i></button>' +
                                '</div>' +
                            '</div>'
                        );
                    }).join("");
                }
            }

            renderPreview();
        }

        [nameInput, cancelInput, completionInput].forEach(function (inp) {
            if (inp) inp.addEventListener("input", renderPreview);
        });

        /* Question Modal */
        const qModalEl = document.getElementById("wdFmQuestionModal");
        const qModalTitle = document.getElementById("wdFmModalTitle");
        const qModalErr = document.getElementById("wdFmModalError");
        const qPromptInp = document.getElementById("wdFmQPrompt");
        const qPromptCount = document.getElementById("wdFmPromptCount");
        const qKindSel = document.getElementById("wdFmQKind");
        const qOptsWrap = document.getElementById("wdFmOptionsWrap");
        const qOptsInp = document.getElementById("wdFmQOptions");
        const qSaveBtn = document.getElementById("wdFmModalSaveBtn");

        let editingIdx = -1;

        function showModalError(msg) {
            if (!qModalErr) return;
            if (!msg) {
                qModalErr.classList.add("d-none");
                qModalErr.textContent = "";
            } else {
                qModalErr.textContent = msg;
                qModalErr.classList.remove("d-none");
            }
        }

        function syncKindUI() {
            if (!qOptsWrap || !qKindSel) return;
            qOptsWrap.classList.toggle("d-none", qKindSel.value !== "choice");
        }

        if (qKindSel) qKindSel.addEventListener("change", syncKindUI);
        if (qPromptInp) {
            qPromptInp.addEventListener("input", function () {
                if (qPromptCount) qPromptCount.textContent = qPromptInp.value.length + " / 500";
            });
        }

        function openQuestionModal(idx) {
            editingIdx = idx;
            showModalError("");
            const existing = idx >= 0 ? questions[idx] : null;
            if (qModalTitle) {
                qModalTitle.innerHTML = existing
                    ? '<i class="bi bi-pencil-square me-2"></i>ویرایش سؤال شماره ' + (idx + 1)
                    : '<i class="bi bi-patch-question me-2"></i>افزودن سؤال جدید';
            }
            if (qPromptInp) {
                qPromptInp.value = existing ? (existing.prompt || "") : "";
                if (qPromptCount) qPromptCount.textContent = qPromptInp.value.length + " / 500";
            }
            if (qKindSel) qKindSel.value = existing ? (existing.kind || "text") : "text";
            if (qOptsInp) qOptsInp.value = existing ? (existing.options || "") : "";
            syncKindUI();

            if (qModalEl && window.bootstrap) {
                window.bootstrap.Modal.getOrCreateInstance(qModalEl).show();
            }
        }

        if (addBtn) addBtn.addEventListener("click", function () { openQuestionModal(-1); });
        if (addFirstBtn) addFirstBtn.addEventListener("click", function () { openQuestionModal(-1); });

        if (listEl) {
            listEl.addEventListener("click", function (e) {
                const btn = e.target.closest("[data-act]");
                const row = e.target.closest("[data-idx]");
                if (!btn || !row) return;
                const idx = parseInt(row.getAttribute("data-idx"), 10);
                const act = btn.getAttribute("data-act");

                if (act === "edit") {
                    openQuestionModal(idx);
                } else if (act === "delete") {
                    questions.splice(idx, 1);
                    renderAll();
                } else if (act === "up" && idx > 0) {
                    const tmp = questions[idx - 1];
                    questions[idx - 1] = questions[idx];
                    questions[idx] = tmp;
                    renderAll();
                } else if (act === "down" && idx < questions.length - 1) {
                    const tmp = questions[idx + 1];
                    questions[idx + 1] = questions[idx];
                    questions[idx] = tmp;
                    renderAll();
                }
            });
        }

        if (qSaveBtn) {
            qSaveBtn.addEventListener("click", function () {
                const prompt = (qPromptInp ? qPromptInp.value : "").trim();
                const kind = qKindSel ? qKindSel.value : "text";
                let options = "";

                if (!prompt) {
                    showModalError("متن سؤال نمی‌تواند خالی باشد.");
                    return;
                }
                if (kind === "choice") {
                    const opts = (qOptsInp ? qOptsInp.value : "")
                        .split(/\r?\n/)
                        .map(function (s) { return s.trim(); })
                        .filter(Boolean);
                    if (opts.length < 2 || opts.length > 10) {
                        showModalError("سؤال انتخابی باید بین ۲ تا ۱۰ گزینه (هر گزینه در یک خط) داشته باشد.");
                        return;
                    }
                    options = opts.join("\n");
                }

                const qObj = { prompt: prompt.slice(0, 500), kind: kind, options: options };
                if (editingIdx >= 0) {
                    questions[editingIdx] = qObj;
                } else {
                    questions.push(qObj);
                }

                renderAll();
                if (qModalEl && window.bootstrap) {
                    const inst = window.bootstrap.Modal.getInstance(qModalEl);
                    if (inst) inst.hide();
                }
            });
        }

        form.addEventListener("submit", function (e) {
            if (!connInput || !connInput.value) {
                e.preventDefault();
                if (pagePickerModalEl && window.bootstrap) {
                    window.bootstrap.Modal.getOrCreateInstance(pagePickerModalEl).show();
                }
                return;
            }
            if (!questions.length) {
                e.preventDefault();
                window.wdToast("حداقل یک سؤال برای فرم اضافه کنید.");
                return;
            }
            if (questionsJsonInput) questionsJsonInput.value = JSON.stringify(questions);
        });

        bindPointerReorder(listEl, ".wd-fm-q-row", function () { return questions; }, renderAll);
        syncSelectedPageUI();
        renderAll();
    }

    document.addEventListener("DOMContentLoaded", function () {
        initViewSwitcherAndConfirms();
        initSubmissionsModal();
        initSubmissionsDatabase();
        initFormStudio();
    });
})();
