/* WinDirect — Showcases List & Studio Controller (Wave 3) */
(function () {
    "use strict";

    function escapeHtml(str) {
        return String(str || "")
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#39;");
    }


    function cropImageToSquare1x1(file) {
        return new Promise(function (resolve) {
            const img = new Image();
            const objUrl = URL.createObjectURL(file);
            img.onload = function () {
                URL.revokeObjectURL(objUrl);
                const side = Math.min(img.width, img.height);
                const outSize = Math.min(side, 1080);
                const sx = Math.floor((img.width - side) / 2);
                const sy = Math.floor((img.height - side) / 2);
                const canvas = document.createElement("canvas");
                canvas.width = outSize;
                canvas.height = outSize;
                const ctx = canvas.getContext("2d");
                ctx.drawImage(img, sx, sy, side, side, 0, 0, outSize, outSize);
                const isPng = /\.png$/i.test(file.name || "");
                const mime = isPng ? "image/png" : "image/jpeg";
                canvas.toBlob(function (blob) {
                    if (!blob) { resolve(file); return; }
                    resolve(new File([blob], file.name || "card.jpg", { type: mime }));
                }, mime, 0.9);
            };
            img.onerror = function () {
                URL.revokeObjectURL(objUrl);
                resolve(file);
            };
            img.src = objUrl;
        });
    }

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

    function getCsrfToken() {
        const inp = document.querySelector('input[name="csrfmiddlewaretoken"]');
        return inp ? inp.value : "";
    }

    /* ------------------------------------------------------------------
       1. List Page: Live Grid/Table Switcher & Delete Confirm
       ------------------------------------------------------------------ */
    function initListPage() {
        const toggleBtns = document.querySelectorAll("[data-wd-view]");
        const viewInput = document.getElementById("wdScViewInput");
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
       2. Studio Editor Page
       ------------------------------------------------------------------ */
    function initStudioPage() {
        const form = document.getElementById("wdShowcaseForm");
        if (!form) return;

        const uploadUrl = form.getAttribute("data-upload-url") || "";
        const deleteUrlTpl = form.getAttribute("data-delete-url-tpl") || "";
        const maxCards = parseInt(form.getAttribute("data-max-cards") || "10", 10);
        const maxButtons = parseInt(form.getAttribute("data-max-buttons") || "3", 10);

        const cardsJsonInput = document.getElementById("wdScCardsJson");
        const connInput = document.getElementById("wdScConnection");
        const cardsListEl = document.getElementById("wdScCardsList");
        const emptyCardsEl = document.getElementById("wdScEmptyCards");
        const countBadgeEl = document.getElementById("wdScCountBadge");
        const addCardBtn = document.getElementById("wdScAddCardBtn");
        const addFirstBtn = document.getElementById("wdScAddFirstBtn");

        const previewCarouselEl = document.getElementById("wdPreviewCarousel");
        const previewNavEl = document.getElementById("wdPreviewNav");
        const previewDotsEl = document.getElementById("wdPreviewDots");
        const previewPrevBtn = document.getElementById("wdPreviewPrev");
        const previewNextBtn = document.getElementById("wdPreviewNext");
        const previewUsernameEl = document.getElementById("wdPreviewUsername");
        const previewAvatarEl = document.getElementById("wdPreviewAvatar");

        // Parse initial JSON payloads
        let cards = [];
        let connectionsMeta = {};
        try {
            const rawCards = document.getElementById("wdScExistingCards");
            if (rawCards) cards = JSON.parse(rawCards.textContent || "[]") || [];
        } catch (_) { cards = []; }
        try {
            const rawMeta = document.getElementById("wdScConnectionsMeta");
            if (rawMeta) connectionsMeta = JSON.parse(rawMeta.textContent || "{}") || {};
        } catch (_) { connectionsMeta = {}; }

        let previewIndex = 0;

        /* Smart Page Picker */
        const pickedBox = document.getElementById("wdScPickedBox");
        const pickPageBtn = document.getElementById("wdScPickPageBtn");
        const pickedName = document.getElementById("wdScPickedName");
        const pickedAvatar = document.getElementById("wdScPickedAvatar");
        const pagePickerModalEl = document.getElementById("wdScPagePickerModal");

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

        /* Render Cards List & Carousel Preview */
        function renderAll() {
            if (countBadgeEl) countBadgeEl.textContent = cards.length + " / " + maxCards;
            if (addCardBtn) addCardBtn.disabled = cards.length >= maxCards;
            if (cardsJsonInput) cardsJsonInput.value = JSON.stringify(cards);

            if (!cards.length) {
                if (cardsListEl) cardsListEl.innerHTML = "";
                if (emptyCardsEl) emptyCardsEl.classList.remove("d-none");
            } else {
                if (emptyCardsEl) emptyCardsEl.classList.add("d-none");
                if (cardsListEl) {
                    cardsListEl.innerHTML = cards.map(function (c, idx) {
                        const btnsCount = (c.buttons || []).length;
                        const thumbHtml = c.image_url
                            ? '<img src="' + escapeHtml(c.image_url) + '" alt="">'
                            : '<i class="bi bi-card-image"></i>';
                        return (
                            '<div class="wd-sc-item-row" data-idx="' + idx + '">' +
                                '<span class="wd-drag-handle" title="بکشید و جابه‌جا کنید"><i class="bi bi-grip-vertical"></i></span>' +
                                '<div class="wd-sc-item-thumb">' + thumbHtml + '</div>' +
                                '<div class="wd-sc-item-info">' +
                                    '<div class="wd-sc-item-title">' + (idx + 1) + '. ' + escapeHtml(c.title) + '</div>' +
                                    '<div class="wd-sc-item-sub">' + escapeHtml(c.subtitle || "بدون زیرعنوان") + '</div>' +
                                    '<div class="wd-sc-item-tags">' +
                                        '<span class="wd-badge is-violet"><i class="bi bi-hand-index-thumb me-1"></i>' + btnsCount + ' دکمه</span>' +
                                        (c.image_url ? '<span class="wd-badge is-connected"><i class="bi bi-image me-1"></i>دارای تصویر</span>' : '') +
                                    '</div>' +
                                '</div>' +
                                '<div class="wd-sc-item-actions">' +
                                    '<button type="button" class="btn btn-wd-ghost btn-sm" data-act="up" ' + (idx === 0 ? "disabled" : "") + ' title="انتقال به بالا"><i class="bi bi-arrow-up"></i></button>' +
                                    '<button type="button" class="btn btn-wd-ghost btn-sm" data-act="down" ' + (idx === cards.length - 1 ? "disabled" : "") + ' title="انتقال به پایین"><i class="bi bi-arrow-down"></i></button>' +
                                    '<button type="button" class="btn btn-wd-ghost btn-sm" data-act="edit" title="ویرایش کارت"><i class="bi bi-pencil"></i></button>' +
                                    '<button type="button" class="btn btn-wd-danger-ghost btn-sm" data-act="delete" title="حذف کارت"><i class="bi bi-trash3"></i></button>' +
                                '</div>' +
                            '</div>'
                        );
                    }).join("");
                }
            }

            renderPreview();
        }

        function renderPreview() {
            if (!previewCarouselEl) return;
            if (!cards.length) {
                previewCarouselEl.innerHTML =
                    '<div class="wd-carousel-empty">' +
                        '<i class="bi bi-images"></i>' +
                        '<span>با افزودن کارت‌ها، پیش‌نمایش اسلایدی اینجا نمایش داده می‌شود</span>' +
                    '</div>';
                if (previewNavEl) previewNavEl.classList.add("d-none");
                return;
            }

            if (previewIndex >= cards.length) previewIndex = cards.length - 1;
            if (previewIndex < 0) previewIndex = 0;

            const c = cards[previewIndex];
            const imgHtml = c.image_url
                ? '<img src="' + escapeHtml(c.image_url) + '" alt="" class="wd-ig-card-img">'
                : '<div class="wd-ig-card-img-placeholder"><i class="bi bi-image"></i></div>';
            const btnsHtml = (c.buttons || []).length
                ? '<div class="wd-ig-card-btns">' +
                  c.buttons.map(function (b) {
                      return '<div class="wd-ig-card-btn">' + escapeHtml(b.title) + '</div>';
                  }).join("") +
                  '</div>'
                : "";

            previewCarouselEl.innerHTML =
                '<div class="wd-ig-card">' +
                    imgHtml +
                    '<div class="wd-ig-card-body">' +
                        '<div class="wd-ig-card-title">' + escapeHtml(c.title) + '</div>' +
                        (c.subtitle ? '<div class="wd-ig-card-sub">' + escapeHtml(c.subtitle) + '</div>' : '') +
                    '</div>' +
                    btnsHtml +
                '</div>';

            if (previewNavEl && previewDotsEl) {
                previewNavEl.classList.toggle("d-none", cards.length <= 1);
                previewDotsEl.innerHTML = cards.map(function (_, i) {
                    return '<span class="wd-carousel-dot ' + (i === previewIndex ? "is-active" : "") + '" data-dot="' + i + '"></span>';
                }).join("");
            }
        }

        if (previewPrevBtn) {
            previewPrevBtn.addEventListener("click", function () {
                if (!cards.length) return;
                previewIndex = (previewIndex - 1 + cards.length) % cards.length;
                renderPreview();
            });
        }
        if (previewNextBtn) {
            previewNextBtn.addEventListener("click", function () {
                if (!cards.length) return;
                previewIndex = (previewIndex + 1) % cards.length;
                renderPreview();
            });
        }
        if (previewDotsEl) {
            previewDotsEl.addEventListener("click", function (e) {
                const dot = e.target.closest("[data-dot]");
                if (!dot) return;
                previewIndex = parseInt(dot.getAttribute("data-dot") || "0", 10);
                renderPreview();
            });
        }

        /* Card Modal State */
        const cardModalEl = document.getElementById("wdScCardModal");
        const modalTitleEl = document.getElementById("wdScCardModalTitle");
        const modalErrEl = document.getElementById("wdScModalError");
        const titleInput = document.getElementById("wdScCardTitle");
        const subInput = document.getElementById("wdScCardSubtitle");
        const titleCountEl = document.getElementById("wdScTitleCount");
        const subCountEl = document.getElementById("wdScSubCount");
        const btnsContainer = document.getElementById("wdScButtonsContainer");
        const addBtnRowBtn = document.getElementById("wdScAddBtnRow");
        const modalSaveBtn = document.getElementById("wdScModalSaveBtn");

        const dropzoneEl = document.getElementById("wdScDropzone");
        const fileInput = document.getElementById("wdScFileInput");
        const dropIdle = document.getElementById("wdScDropIdle");
        const dropProgress = document.getElementById("wdScDropProgress");
        const progressBar = document.getElementById("wdScProgressBar");
        const progressPct = document.getElementById("wdScProgressPct");
        const dropPreview = document.getElementById("wdScDropPreview");
        const previewImg = document.getElementById("wdScPreviewImg");
        const fileNameEl = document.getElementById("wdScFileName");
        const removeImgBtn = document.getElementById("wdScRemoveImgBtn");

        let editingIdx = -1;
        let draftMediaId = null;
        let draftImageUrl = "";
        let draftFileName = "";
        let draftButtons = [];
        let isUploading = false;

        function showModalError(msg) {
            if (!modalErrEl) return;
            if (!msg) {
                modalErrEl.classList.add("d-none");
                modalErrEl.textContent = "";
            } else {
                modalErrEl.textContent = msg;
                modalErrEl.classList.remove("d-none");
            }
        }

        function updateCounters() {
            if (titleCountEl && titleInput) titleCountEl.textContent = titleInput.value.length + " / 80";
            if (subCountEl && subInput) subCountEl.textContent = subInput.value.length + " / 80";
        }

        if (titleInput) titleInput.addEventListener("input", updateCounters);
        if (subInput) subInput.addEventListener("input", updateCounters);

        function syncDropzoneUI() {
            if (!dropIdle || !dropProgress || !dropPreview) return;
            dropIdle.classList.toggle("d-none", isUploading || Boolean(draftImageUrl));
            dropProgress.classList.toggle("d-none", !isUploading);
            dropPreview.classList.toggle("d-none", isUploading || !draftImageUrl);
            if (draftImageUrl && previewImg) {
                previewImg.src = draftImageUrl;
                if (fileNameEl) fileNameEl.textContent = draftFileName || "تصویر کارت";
            }
        }

        function renderButtonRows() {
            if (!btnsContainer) return;
            if (addBtnRowBtn) addBtnRowBtn.disabled = draftButtons.length >= maxButtons;
            if (!draftButtons.length) {
                btnsContainer.innerHTML = '<div class="text-muted small">هنوز دکمه‌ای برای این کارت تعریف نشده است.</div>';
                return;
            }
            btnsContainer.innerHTML = draftButtons.map(function (b, idx) {
                return (
                    '<div class="wd-btn-row-card" data-bidx="' + idx + '">' +
                        '<div class="row g-2 align-items-center">' +
                            '<div class="col-12 col-md-5">' +
                                '<input type="text" class="form-control form-control-sm" data-bfield="title" maxlength="20" value="' + escapeHtml(b.title) + '" placeholder="عنوان دکمه (حداکثر ۲۰ کاراکتر)">' +
                            '</div>' +
                            '<div class="col-10 col-md-6">' +
                                '<input type="url" class="form-control form-control-sm" data-bfield="url" value="' + escapeHtml(b.url || "") + '" placeholder="لینک مقصد (اختیاری — https://...)">' +
                            '</div>' +
                            '<div class="col-2 col-md-1 text-end">' +
                                '<button type="button" class="btn btn-wd-danger-ghost btn-sm" data-bremove="' + idx + '" title="حذف دکمه"><i class="bi bi-x-lg"></i></button>' +
                            '</div>' +
                        '</div>' +
                    '</div>'
                );
            }).join("");
        }

        if (btnsContainer) {
            btnsContainer.addEventListener("input", function (e) {
                const row = e.target.closest("[data-bidx]");
                if (!row) return;
                const bidx = parseInt(row.getAttribute("data-bidx"), 10);
                const field = e.target.getAttribute("data-bfield");
                if (!draftButtons[bidx] || !field) return;
                draftButtons[bidx][field] = e.target.value;
                if (field === "url") {
                    draftButtons[bidx].has_url = Boolean(e.target.value.trim());
                }
            });
            btnsContainer.addEventListener("click", function (e) {
                const rm = e.target.closest("[data-bremove]");
                if (!rm) return;
                const bidx = parseInt(rm.getAttribute("data-bremove"), 10);
                draftButtons.splice(bidx, 1);
                renderButtonRows();
            });
        }

        if (addBtnRowBtn) {
            addBtnRowBtn.addEventListener("click", function () {
                if (draftButtons.length >= maxButtons) return;
                draftButtons.push({ title: "", has_url: false, url: "" });
                renderButtonRows();
            });
        }

        function uploadSingleImage(file) {
            showModalError("");
            const cid = connInput ? String(connInput.value || "").trim() : "";
            if (!cid) {
                showModalError("ابتدا پیج اینستاگرام را انتخاب کنید.");
                return;
            }
            const nameLower = (file.name || "").toLowerCase();
            if (!/\.(png|jpe?g)$/.test(nameLower)) {
                showModalError("فقط تصاویر با فرمت PNG یا JPG مجاز هستند.");
                return;
            }
            if (file.size > 8 * 1024 * 1024) {
                showModalError("حجم تصویر نباید بیشتر از ۸ مگابایت باشد.");
                return;
            }

            isUploading = true;
            if (progressBar) progressBar.style.width = "5%";
            if (progressPct) progressPct.textContent = "۵٪";
            syncDropzoneUI();

            cropImageToSquare1x1(file).then(function (squareFile) {
            const fd = new FormData();
            fd.append("connection_id", cid);
            fd.append("kind", "image");
            fd.append("file", squareFile);

            const xhr = new XMLHttpRequest();
            xhr.open("POST", uploadUrl, true);
            xhr.setRequestHeader("X-CSRFToken", getCsrfToken());

            xhr.upload.onprogress = function (ev) {
                if (ev.lengthComputable) {
                    const pct = Math.min(98, Math.round((ev.loaded / ev.total) * 100));
                    if (progressBar) progressBar.style.width = pct + "%";
                    if (progressPct) progressPct.textContent = pct + "٪";
                }
            };

            xhr.onload = function () {
                isUploading = false;
                let data = {};
                try { data = JSON.parse(xhr.responseText || "{}"); } catch (_) {}
                if (xhr.status >= 200 && xhr.status < 300 && data.success) {
                    draftMediaId = data.media_upload_id;
                    draftImageUrl = data.url;
                    draftFileName = data.file_name || file.name;
                    syncDropzoneUI();
                } else {
                    syncDropzoneUI();
                    showModalError(data.message || "آپلود تصویر با خطا مواجه شد. لطفاً دوباره تلاش کنید.");
                }
            };

            xhr.onerror = function () {
                isUploading = false;
                syncDropzoneUI();
                showModalError("خطا در ارتباط با سرور هنگام آپلود تصویر.");
            };

            xhr.send(fd);
            });
        }

        if (dropzoneEl && fileInput) {
            dropzoneEl.addEventListener("click", function (e) {
                if (e.target.closest("#wdScRemoveImgBtn")) return;
                if (!isUploading && !draftImageUrl) fileInput.click();
            });
            dropzoneEl.addEventListener("dragover", function (e) {
                e.preventDefault();
                if (!isUploading && !draftImageUrl) dropzoneEl.classList.add("is-dragover");
            });
            dropzoneEl.addEventListener("dragleave", function () {
                dropzoneEl.classList.remove("is-dragover");
            });
            dropzoneEl.addEventListener("drop", function (e) {
                e.preventDefault();
                dropzoneEl.classList.remove("is-dragover");
                if (isUploading || draftImageUrl) return;
                if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0]) {
                    uploadSingleImage(e.dataTransfer.files[0]);
                }
            });
            fileInput.addEventListener("change", function () {
                if (fileInput.files && fileInput.files[0]) {
                    uploadSingleImage(fileInput.files[0]);
                }
                fileInput.value = "";
            });
        }

        if (removeImgBtn) {
            removeImgBtn.addEventListener("click", function (e) {
                e.stopPropagation();
                if (draftMediaId && deleteUrlTpl) {
                    const delUrl = deleteUrlTpl.replace("/0/", "/" + draftMediaId + "/");
                    fetch(delUrl, {
                        method: "POST",
                        headers: { "X-CSRFToken": getCsrfToken() },
                    }).catch(function () {});
                }
                draftMediaId = null;
                draftImageUrl = "";
                draftFileName = "";
                syncDropzoneUI();
            });
        }

        function openCardModal(idx) {
            const cid = connInput ? String(connInput.value || "").trim() : "";
            if (!cid) {
                if (pagePickerModalEl && window.bootstrap) {
                    window.bootstrap.Modal.getOrCreateInstance(pagePickerModalEl).show();
                } else {
                    window.wdToast("ابتدا پیج اینستاگرام را انتخاب کنید.");
                }
                return;
            }
            editingIdx = idx;
            showModalError("");
            const existing = idx >= 0 ? cards[idx] : null;
            if (modalTitleEl) {
                modalTitleEl.innerHTML = existing
                    ? '<i class="bi bi-pencil-square me-2"></i>ویرایش کارت شماره ' + (idx + 1)
                    : '<i class="bi bi-card-heading me-2"></i>افزودن کارت جدید';
            }
            if (titleInput) titleInput.value = existing ? (existing.title || "") : "";
            if (subInput) subInput.value = existing ? (existing.subtitle || "") : "";
            draftMediaId = existing ? (existing.media_upload_id || null) : null;
            draftImageUrl = existing ? (existing.image_url || "") : "";
            draftFileName = existing ? (existing.file_name || "") : "";
            draftButtons = existing ? JSON.parse(JSON.stringify(existing.buttons || [])) : [];
            isUploading = false;

            updateCounters();
            syncDropzoneUI();
            renderButtonRows();

            if (cardModalEl && window.bootstrap) {
                window.bootstrap.Modal.getOrCreateInstance(cardModalEl).show();
            }
        }

        if (addCardBtn) addCardBtn.addEventListener("click", function () { openCardModal(-1); });
        if (addFirstBtn) addFirstBtn.addEventListener("click", function () { openCardModal(-1); });

        if (cardsListEl) {
            cardsListEl.addEventListener("click", function (e) {
                const btn = e.target.closest("[data-act]");
                const row = e.target.closest("[data-idx]");
                if (!btn || !row) return;
                const idx = parseInt(row.getAttribute("data-idx"), 10);
                const act = btn.getAttribute("data-act");

                if (act === "edit") {
                    openCardModal(idx);
                } else if (act === "delete") {
                    cards.splice(idx, 1);
                    renderAll();
                } else if (act === "up" && idx > 0) {
                    const tmp = cards[idx - 1];
                    cards[idx - 1] = cards[idx];
                    cards[idx] = tmp;
                    renderAll();
                } else if (act === "down" && idx < cards.length - 1) {
                    const tmp = cards[idx + 1];
                    cards[idx + 1] = cards[idx];
                    cards[idx] = tmp;
                    renderAll();
                }
            });
        }

        if (modalSaveBtn) {
            modalSaveBtn.addEventListener("click", function () {
                if (isUploading) {
                    showModalError("لطفاً تا پایان آپلود تصویر صبر کنید.");
                    return;
                }
                const title = (titleInput ? titleInput.value : "").trim();
                const subtitle = (subInput ? subInput.value : "").trim();
                if (!title) {
                    showModalError("عنوان کارت نمی‌تواند خالی باشد.");
                    return;
                }

                const cleanBtns = [];
                for (let i = 0; i < draftButtons.length; i++) {
                    const bTitle = (draftButtons[i].title || "").trim();
                    const bUrl = (draftButtons[i].url || "").trim();
                    if (!bTitle) {
                        showModalError("عنوان دکمه شماره " + (i + 1) + " خالی است.");
                        return;
                    }
                    if (bUrl && !/^https?:\/\//i.test(bUrl)) {
                        showModalError("لینک دکمه «" + bTitle + "» باید با http:// یا https:// شروع شود.");
                        return;
                    }
                    cleanBtns.push({ title: bTitle.slice(0, 20), has_url: Boolean(bUrl), url: bUrl });
                }

                const cardObj = {
                    title: title.slice(0, 80),
                    subtitle: subtitle.slice(0, 80),
                    media_upload_id: draftMediaId,
                    image_url: draftImageUrl,
                    file_name: draftFileName,
                    buttons: cleanBtns,
                };

                if (editingIdx >= 0) {
                    cards[editingIdx] = cardObj;
                    previewIndex = editingIdx;
                } else {
                    cards.push(cardObj);
                    previewIndex = cards.length - 1;
                }

                renderAll();
                if (cardModalEl && window.bootstrap) {
                    const inst = window.bootstrap.Modal.getInstance(cardModalEl);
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
            if (!cards.length) {
                e.preventDefault();
                window.wdToast("حداقل یک کارت برای ویترین اضافه کنید.");
                return;
            }
            if (cardsJsonInput) cardsJsonInput.value = JSON.stringify(cards);
        });

        bindPointerReorder(cardsListEl, ".wd-sc-item-row", function () { return cards; }, renderAll);
        syncSelectedPageUI();
        renderAll();
    }

    document.addEventListener("DOMContentLoaded", function () {
        initListPage();
        initStudioPage();
    });
})();
