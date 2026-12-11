(function () {
  "use strict";

  const root = document.getElementById("wjStudioRoot");
  if (!root) return;

  const csrfInput = document.querySelector('#wjStudioForm input[name="csrfmiddlewaretoken"]');
  const csrfToken = csrfInput ? csrfInput.value : "";
  const contentArea = document.getElementById("id_content");
  const slugInput = document.getElementById("id_slug");
  const slugPreview = document.getElementById("wjSlugPreview");
  const formatSlugBtn = document.getElementById("wjFormatSlugBtn");
  const wordStat = document.getElementById("wjWordStat");
  const readTimeStat = document.getElementById("wjReadTimeStat");

  const escapeAttr = (s) =>
    String(s || "")
      .replace(/&/g, "&amp;")
      .replace(/"/g, "&quot;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;");

  const formatKb = (bytes) => `${Math.max(1, Math.round((bytes || 0) / 1024))} KB`;

  /* ------------------------------------------------------------------
     1. Live Slug Preview & Cleaner
  ------------------------------------------------------------------ */
  const syncSlugPreview = () => {
    if (!slugInput || !slugPreview) return;
    slugPreview.textContent = (slugInput.value || "").trim() || "your-slug";
  };
  slugInput?.addEventListener("input", syncSlugPreview);
  formatSlugBtn?.addEventListener("click", () => {
    if (!slugInput) return;
    const cleaned = (slugInput.value || "")
      .trim()
      .toLowerCase()
      .replace(/[^a-z0-9-]+/g, "-")
      .replace(/-+/g, "-")
      .replace(/^-|-$/g, "");
    slugInput.value = cleaned;
    syncSlugPreview();
  });
  syncSlugPreview();

  /* ------------------------------------------------------------------
     2. Word Count, Read Time & SEO Meters
  ------------------------------------------------------------------ */
  const updateStats = () => {
    if (!contentArea) return;
    const words = (contentArea.value || "").trim().split(/\s+/).filter(Boolean).length;
    const mins = Math.max(1, Math.ceil(words / 180));
    if (wordStat) wordStat.innerHTML = `<i class="bi bi-file-text"></i> ${words} کلمه`;
    if (readTimeStat) readTimeStat.innerHTML = `<i class="bi bi-clock"></i> ${mins} دقیقه مطالعه`;
  };
  contentArea?.addEventListener("input", updateStats);
  updateStats();

  const excerptInput = document.getElementById("id_excerpt");
  const excerptCounter = document.getElementById("wjExcerptCounter");
  const updateExcerptCounter = () => {
    if (!excerptInput || !excerptCounter) return;
    const len = (excerptInput.value || "").length;
    excerptCounter.textContent = `${len} / 420`;
  };
  excerptInput?.addEventListener("input", updateExcerptCounter);
  updateExcerptCounter();

  const metaInput = document.getElementById("id_meta_description");
  const metaCounter = document.getElementById("wjMetaCounter");
  const metaMeterFill = document.getElementById("wjMetaMeterFill");
  const updateMetaMeter = () => {
    if (!metaInput) return;
    const len = (metaInput.value || "").length;
    if (metaCounter) metaCounter.textContent = `${len} / 160`;
    if (metaMeterFill) {
      const pct = Math.min(100, Math.round((len / 160) * 100));
      metaMeterFill.style.width = `${pct}%`;
      metaMeterFill.classList.remove("is-ok", "is-warn", "is-over");
      if (len > 160) metaMeterFill.classList.add("is-over");
      else if (len >= 110) metaMeterFill.classList.add("is-ok");
      else metaMeterFill.classList.add("is-warn");
    }
  };
  metaInput?.addEventListener("input", updateMetaMeter);
  updateMetaMeter();

  /* ------------------------------------------------------------------
     3. Markdown Toolbar & Shortcuts
  ------------------------------------------------------------------ */
  const insertAtCursor = (snippet, wrapStart = "", wrapEnd = "") => {
    if (!contentArea) return;
    const start = contentArea.selectionStart || 0;
    const end = contentArea.selectionEnd || 0;
    const selected = contentArea.value.slice(start, end);
    const before = contentArea.value.slice(0, start);
    const after = contentArea.value.slice(end);

    let inserted = snippet;
    if (wrapStart && selected) {
      inserted = `${wrapStart}${selected}${wrapEnd}`;
    }

    contentArea.value = before + inserted + after;
    const nextPos = start + inserted.length;
    contentArea.setSelectionRange(nextPos, nextPos);
    contentArea.focus();
    updateStats();
    schedulePreviewIfVisible();
  };

  const TOOLBAR_MAP = {
    h2: { snippet: "\n## تیتر بخش جدید\n\n" },
    h3: { snippet: "\n### زیرتیتر جدید\n\n" },
    bold: { snippet: "**متن مهم**", wrapStart: "**", wrapEnd: "**" },
    italic: { snippet: "*متن تاکیدی*", wrapStart: "*", wrapEnd: "*" },
    quote: { snippet: "\n> **نکته کلیدی:** متن کادر هشدار یا نکته مهم...\n\n" },
    list: { snippet: "\n- مورد اول\n- مورد دوم\n- مورد سوم\n\n" },
    check: { snippet: "\n- [ ] مورد چک‌لیست اول\n- [ ] مورد چک‌لیست دوم\n\n" },
    table: {
      snippet: "\n| معیار | روش اشتباه | روش درست |\n| :--- | :--- | :--- |\n| نمونه ۱ | توضیح | توضیح |\n\n",
    },
    link: { snippet: "[متن لینک](https://winjob.ir)", wrapStart: "[", wrapEnd: "](https://winjob.ir)" },
    code: { snippet: "`کد نمونه`", wrapStart: "`", wrapEnd: "`" },
    hr: { snippet: "\n---\n\n" },
  };

  document.querySelectorAll("[data-md]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const cfg = TOOLBAR_MAP[btn.getAttribute("data-md")];
      if (cfg) insertAtCursor(cfg.snippet, cfg.wrapStart, cfg.wrapEnd);
    });
  });

  contentArea?.addEventListener("keydown", (e) => {
    if (!(e.ctrlKey || e.metaKey)) return;
    const key = e.key.toLowerCase();
    if (key === "b") {
      e.preventDefault();
      insertAtCursor("**متن مهم**", "**", "**");
    } else if (key === "i") {
      e.preventDefault();
      insertAtCursor("*متن تاکیدی*", "*", "*");
    } else if (key === "k") {
      e.preventDefault();
      insertAtCursor("[متن لینک](https://winjob.ir)", "[", "](https://winjob.ir)");
    }
  });

  /* ------------------------------------------------------------------
     4. Live Preview (Write / Split / Preview Modes)
  ------------------------------------------------------------------ */
  const workspace = document.getElementById("wjEditorWorkspace");
  const writePane = document.getElementById("wjWritePane");
  const previewPane = document.getElementById("wjPreviewPane");
  const previewHtml = document.getElementById("wjPreviewHtml");
  const refreshPreviewBtn = document.getElementById("wjRefreshPreviewBtn");
  const previewUrl = root.getAttribute("data-preview-url") || "";
  let currentMode = "write";
  let previewTimer = null;
  let previewAbort = null;

  const renderLivePreview = async () => {
    if (!previewHtml || !previewUrl) return;
    const text = contentArea?.value || "";
    if (!text.trim()) {
      previewHtml.innerHTML =
        '<div class="wj-preview-empty"><i class="bi bi-file-earmark-richtext"></i><p>متنی برای پیش‌نمایش وارد نشده است. شروع به نوشتن کنید تا ظاهر واقعی مقاله را ببینید.</p></div>';
      return;
    }

    if (previewAbort) previewAbort.abort();
    previewAbort = new AbortController();

    try {
      const fd = new FormData();
      fd.append("csrfmiddlewaretoken", csrfToken);
      fd.append("content", text);

      const res = await fetch(previewUrl, {
        method: "POST",
        body: fd,
        credentials: "same-origin",
        headers: { "X-Requested-With": "XMLHttpRequest" },
        signal: previewAbort.signal,
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      previewHtml.innerHTML = data.html || "<p>پیش‌نمایش آماده نشد.</p>";
    } catch (err) {
      if (err && err.name === "AbortError") return;
      previewHtml.innerHTML =
        '<div class="wj-preview-empty"><i class="bi bi-exclamation-triangle"></i><p>خطا در دریافت پیش‌نمایش زنده. لطفاً دوباره روی دکمه بروزرسانی کلیک کنید.</p></div>';
    }
  };

  function schedulePreviewIfVisible() {
    if (currentMode !== "split" && currentMode !== "preview") return;
    clearTimeout(previewTimer);
    previewTimer = setTimeout(renderLivePreview, 320);
  }

  contentArea?.addEventListener("input", schedulePreviewIfVisible);
  refreshPreviewBtn?.addEventListener("click", renderLivePreview);

  document.querySelectorAll(".wj-mode-tab").forEach((tab) => {
    tab.addEventListener("click", () => {
      const mode = tab.getAttribute("data-mode") || "write";
      currentMode = mode;
      document.querySelectorAll(".wj-mode-tab").forEach((t) => t.classList.toggle("is-active", t === tab));
      if (workspace) workspace.setAttribute("data-view-mode", mode);

      if (mode === "write") {
        writePane?.classList.remove("d-none");
        previewPane?.classList.add("d-none");
      } else if (mode === "preview") {
        writePane?.classList.add("d-none");
        previewPane?.classList.remove("d-none");
        if (previewHtml) previewHtml.innerHTML = '<div class="wj-preview-loading"><i class="bi bi-arrow-repeat"></i> در حال رندر پیش‌نمایش زنده...</div>';
        renderLivePreview();
      } else if (mode === "split") {
        writePane?.classList.remove("d-none");
        previewPane?.classList.remove("d-none");
        if (previewHtml && !previewHtml.innerHTML.trim()) {
          previewHtml.innerHTML = '<div class="wj-preview-loading"><i class="bi bi-arrow-repeat"></i> در حال رندر پیش‌نمایش زنده...</div>';
        }
        renderLivePreview();
      }
    });
  });

  /* ------------------------------------------------------------------
     5. Cover Image Drag & Drop Zone
  ------------------------------------------------------------------ */
  const coverDropzone = document.getElementById("wjCoverDropzone");
  const coverInput = document.getElementById("id_image");
  const coverClearCheckbox = document.querySelector('#wjCoverRealInputWrap input[type="checkbox"]');
  const coverPreviewImg = document.getElementById("wjCoverPreviewImg");
  const coverEmptyState = document.getElementById("wjCoverEmptyState");
  const coverOverlayActions = document.getElementById("wjCoverOverlayActions");
  const coverChangeBtn = document.getElementById("wjCoverChangeBtn");
  const coverRemoveBtn = document.getElementById("wjCoverRemoveBtn");
  const coverFileMeta = document.getElementById("wjCoverFileMeta");

  const showCoverFile = (file) => {
    if (!file || !coverPreviewImg) return;
    if (!/^image\/(webp|jpeg|png)$/i.test(file.type) && !/\.(webp|jpg|jpeg|png)$/i.test(file.name)) {
      if (coverFileMeta) {
        coverFileMeta.textContent = "فرمت مجاز کاور: WEBP, JPG, PNG";
        coverFileMeta.className = "wj-cover-file-meta is-err";
      }
      return;
    }

    if (coverClearCheckbox) coverClearCheckbox.checked = false;
    const reader = new FileReader();
    reader.onload = (ev) => {
      coverPreviewImg.src = String(ev.target?.result || "");
      coverPreviewImg.classList.remove("d-none");
      coverEmptyState?.classList.add("d-none");
      coverOverlayActions?.classList.remove("d-none");
      coverDropzone?.classList.add("has-image");
    };
    reader.readAsDataURL(file);

    if (coverFileMeta) {
      coverFileMeta.textContent = `${file.name} (${formatKb(file.size)})`;
      coverFileMeta.className = "wj-cover-file-meta";
    }
  };

  if (coverDropzone && coverInput) {
    coverDropzone.addEventListener("click", (e) => {
      if (e.target.closest("#wjCoverRemoveBtn")) return;
      coverInput.click();
    });
    coverDropzone.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        coverInput.click();
      }
    });
    coverChangeBtn?.addEventListener("click", (e) => {
      e.stopPropagation();
      coverInput.click();
    });
    coverRemoveBtn?.addEventListener("click", (e) => {
      e.stopPropagation();
      coverInput.value = "";
      if (coverClearCheckbox) coverClearCheckbox.checked = true;
      if (coverPreviewImg) {
        coverPreviewImg.src = "";
        coverPreviewImg.classList.add("d-none");
      }
      coverEmptyState?.classList.remove("d-none");
      coverOverlayActions?.classList.add("d-none");
      coverDropzone.classList.remove("has-image");
      if (coverFileMeta) {
        coverFileMeta.textContent = "";
        coverFileMeta.classList.add("d-none");
      }
    });

    coverInput.addEventListener("change", () => {
      const file = coverInput.files && coverInput.files[0];
      if (file) showCoverFile(file);
    });

    ["dragenter", "dragover"].forEach((evt) => {
      coverDropzone.addEventListener(evt, (e) => {
        e.preventDefault();
        e.stopPropagation();
        coverDropzone.classList.add("is-dragover");
      });
    });
    ["dragleave", "drop"].forEach((evt) => {
      coverDropzone.addEventListener(evt, (e) => {
        e.preventDefault();
        e.stopPropagation();
        coverDropzone.classList.remove("is-dragover");
      });
    });
    coverDropzone.addEventListener("drop", (e) => {
      const files = e.dataTransfer?.files;
      if (!files || !files.length) return;
      const dt = new DataTransfer();
      dt.items.add(files[0]);
      coverInput.files = dt.files;
      showCoverFile(files[0]);
    });
  }

  /* ------------------------------------------------------------------
     6. Multi-File Inline Media Drag & Drop + Textarea Drop/Paste
  ------------------------------------------------------------------ */
  const uploadUrl = root.getAttribute("data-media-upload-url") || "";
  const mediaDropzone = document.getElementById("wjMediaDropzone");
  const mediaFileInput = document.getElementById("wjMediaFileInput");
  const mediaAltInput = document.getElementById("wjMediaAltInput");
  const mediaProgressWrap = document.getElementById("wjMediaProgressWrap");
  const mediaProgressFill = document.getElementById("wjMediaProgressFill");
  const mediaUploadStatus = document.getElementById("wjMediaUploadStatus");
  const mediaGrid = document.getElementById("wjMediaGrid");
  const mediaCountBadge = document.getElementById("wjMediaCountBadge");

  const updateMediaCount = () => {
    if (!mediaGrid || !mediaCountBadge) return;
    const count = mediaGrid.querySelectorAll(".wj-media-item").length;
    mediaCountBadge.textContent = `${count} فایل`;
  };

  const buildMediaCard = (m) => {
    const extClass = m.ext === "GIF" ? "is-gif" : m.ext === "WEBP" ? "is-webp" : "";
    const card = document.createElement("div");
    card.className = "wj-media-item is-new";
    card.setAttribute("data-media-id", String(m.id));
    card.innerHTML = `
      <div class="wj-media-thumb-wrap">
        <img src="${escapeAttr(m.url)}" alt="${escapeAttr(m.alt_text)}" loading="lazy" />
        <span class="wj-media-ext-badge ${extClass}">${escapeAttr(m.ext || "IMG")}</span>
        <button type="button" class="wj-media-zoom-btn" data-zoom-src="${escapeAttr(m.url)}" data-zoom-alt="${escapeAttr(m.alt_text)}" title="بزرگ‌نمایی">
          <i class="bi bi-arrows-fullscreen"></i>
        </button>
      </div>
      <div class="wj-media-item-meta">
        <div class="wj-media-file-row">
          <span class="wj-media-name" dir="ltr" title="${escapeAttr(m.filename)}">${escapeAttr(m.filename)}</span>
          ${m.size_kb ? `<span class="wj-media-size" dir="ltr">${m.size_kb} KB</span>` : ""}
        </div>
        <div class="wj-media-actions">
          <button type="button" class="wj-mini-btn is-emerald" data-insert-md="${escapeAttr(m.markdown)}">
            <i class="bi bi-plus-circle-fill"></i> درج در متن
          </button>
          <button type="button" class="wj-mini-btn" data-copy-md="${escapeAttr(m.markdown)}">
            <i class="bi bi-clipboard"></i> کپی
          </button>
          <button type="button" class="wj-mini-btn is-danger" data-delete-media="${escapeAttr(m.delete_url)}" title="حذف فایل">
            <i class="bi bi-trash3"></i>
          </button>
        </div>
      </div>`;
    return card;
  };

  const uploadSingleMediaFile = async (file, customAlt = "") => {
    const fd = new FormData();
    fd.append("csrfmiddlewaretoken", csrfToken);
    fd.append("file", file);
    fd.append("alt_text", customAlt);

    const res = await fetch(uploadUrl, {
      method: "POST",
      body: fd,
      credentials: "same-origin",
      headers: { "X-Requested-With": "XMLHttpRequest" },
    });
    const data = await res.json();
    if (!res.ok || !data.ok) {
      throw new Error(data.message || `خطا در آپلود ${file.name}`);
    }
    return data.media;
  };

  const handleMediaFiles = async (fileList, { autoInsert = false } = {}) => {
    if (!uploadUrl || !mediaGrid) return;
    const files = Array.from(fileList || []).filter((f) =>
      /\.(webp|gif|png|jpg|jpeg)$/i.test(f.name || "") || /^image\//i.test(f.type || "")
    );
    if (!files.length) {
      if (mediaProgressWrap && mediaUploadStatus) {
        mediaProgressWrap.classList.remove("d-none");
        if (mediaProgressFill) mediaProgressFill.style.width = "0%";
        mediaUploadStatus.textContent = "فقط فایل‌های تصویر و گیف (WEBP, GIF, PNG, JPG) مجاز هستند.";
        mediaUploadStatus.className = "wj-upload-status-text is-err";
      }
      return;
    }

    if (mediaProgressWrap) mediaProgressWrap.classList.remove("d-none");
    if (mediaProgressFill) mediaProgressFill.style.width = "8%";
    if (mediaUploadStatus) {
      mediaUploadStatus.className = "wj-upload-status-text";
      mediaUploadStatus.textContent = `در حال آپلود ۱ از ${files.length}...`;
    }

    let uploaded = 0;
    const errors = [];
    const customAlt = files.length === 1 ? (mediaAltInput?.value || "").trim() : "";

    for (let i = 0; i < files.length; i++) {
      const f = files[i];
      if (mediaUploadStatus) {
        mediaUploadStatus.textContent = `در حال آپلود ${i + 1} از ${files.length}: ${f.name}`;
      }
      try {
        const m = await uploadSingleMediaFile(f, customAlt);
        document.getElementById("wjMediaEmpty")?.remove();
        mediaGrid.prepend(buildMediaCard(m));
        uploaded += 1;
        updateMediaCount();
        if (autoInsert) {
          insertAtCursor(`\n${m.markdown}\n\n`);
        }
      } catch (err) {
        errors.push(err.message || f.name);
      }
      if (mediaProgressFill) {
        mediaProgressFill.style.width = `${Math.round(((i + 1) / files.length) * 100)}%`;
      }
    }

    if (mediaFileInput) mediaFileInput.value = "";
    if (mediaAltInput && uploaded > 0) mediaAltInput.value = "";

    if (mediaUploadStatus) {
      if (errors.length && uploaded === 0) {
        mediaUploadStatus.textContent = errors[0];
        mediaUploadStatus.className = "wj-upload-status-text is-err";
      } else if (errors.length) {
        mediaUploadStatus.textContent = `${uploaded} فایل آپلود شد، ${errors.length} خطا: ${errors[0]}`;
        mediaUploadStatus.className = "wj-upload-status-text is-err";
      } else {
        mediaUploadStatus.textContent =
          uploaded === 1
            ? "فایل با موفقیت در پوشه مقاله ذخیره شد ✓"
            : `${uploaded} فایل با موفقیت در پوشه مقاله ذخیره شدند ✓`;
        mediaUploadStatus.className = "wj-upload-status-text is-ok";
      }
    }
  };

  if (uploadUrl && mediaDropzone && mediaFileInput && mediaGrid) {
    mediaDropzone.addEventListener("click", () => mediaFileInput.click());
    mediaDropzone.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        mediaFileInput.click();
      }
    });

    mediaFileInput.addEventListener("change", () => {
      if (mediaFileInput.files?.length) handleMediaFiles(mediaFileInput.files);
    });

    ["dragenter", "dragover"].forEach((evt) => {
      mediaDropzone.addEventListener(evt, (e) => {
        e.preventDefault();
        e.stopPropagation();
        mediaDropzone.classList.add("is-dragover");
      });
    });
    ["dragleave", "drop"].forEach((evt) => {
      mediaDropzone.addEventListener(evt, (e) => {
        e.preventDefault();
        e.stopPropagation();
        mediaDropzone.classList.remove("is-dragover");
      });
    });
    mediaDropzone.addEventListener("drop", (e) => {
      if (e.dataTransfer?.files?.length) {
        handleMediaFiles(e.dataTransfer.files);
      }
    });

    // Drag & Drop or Paste directly onto Markdown Textarea!
    if (contentArea && writePane) {
      ["dragenter", "dragover"].forEach((evt) => {
        writePane.addEventListener(evt, (e) => {
          if (e.dataTransfer?.types?.includes("Files")) {
            e.preventDefault();
            writePane.classList.add("is-file-drag");
          }
        });
      });
      ["dragleave", "drop"].forEach((evt) => {
        writePane.addEventListener(evt, (e) => {
          if (evt === "drop" && e.dataTransfer?.files?.length) {
            e.preventDefault();
            writePane.classList.remove("is-file-drag");
            handleMediaFiles(e.dataTransfer.files, { autoInsert: true });
          } else if (evt === "dragleave" && !writePane.contains(e.relatedTarget)) {
            writePane.classList.remove("is-file-drag");
          }
        });
      });

      contentArea.addEventListener("paste", (e) => {
        const items = e.clipboardData?.items;
        if (!items) return;
        const pastedFiles = [];
        for (const item of items) {
          if (item.kind === "file" && item.type.startsWith("image/")) {
            const f = item.getAsFile();
            if (f) pastedFiles.push(f);
          }
        }
        if (pastedFiles.length) {
          e.preventDefault();
          handleMediaFiles(pastedFiles, { autoInsert: true });
        }
      });
    }

    // Media Grid Actions (Insert, Copy, Zoom, 2-step safe Delete)
    mediaGrid.addEventListener("click", async (e) => {
      const insertBtn = e.target.closest("[data-insert-md]");
      if (insertBtn) {
        insertAtCursor(`\n${insertBtn.getAttribute("data-insert-md")}\n\n`);
        insertBtn.innerHTML = '<i class="bi bi-check2"></i> درج شد';
        setTimeout(() => {
          insertBtn.innerHTML = '<i class="bi bi-plus-circle-fill"></i> درج در متن';
        }, 1400);
        return;
      }

      const copyBtn = e.target.closest("[data-copy-md]");
      if (copyBtn) {
        const md = copyBtn.getAttribute("data-copy-md") || "";
        navigator.clipboard?.writeText(md).then(() => {
          copyBtn.innerHTML = '<i class="bi bi-check2"></i> کپی شد';
          setTimeout(() => {
            copyBtn.innerHTML = '<i class="bi bi-clipboard"></i> کپی';
          }, 1400);
        });
        return;
      }

      const zoomBtn = e.target.closest("[data-zoom-src]");
      if (zoomBtn) {
        openLightbox(zoomBtn.getAttribute("data-zoom-src"), zoomBtn.getAttribute("data-zoom-alt"));
        return;
      }

      const delBtn = e.target.closest("[data-delete-media]");
      if (delBtn) {
        if (!delBtn.classList.contains("is-confirming")) {
          delBtn.classList.add("is-confirming");
          delBtn.innerHTML = "حذف؟";
          setTimeout(() => {
            if (delBtn.isConnected && delBtn.classList.contains("is-confirming")) {
              delBtn.classList.remove("is-confirming");
              delBtn.innerHTML = '<i class="bi bi-trash3"></i>';
            }
          }, 3000);
          return;
        }
        const delUrl = delBtn.getAttribute("data-delete-media");
        delBtn.disabled = true;
        try {
          const fd = new FormData();
          fd.append("csrfmiddlewaretoken", csrfToken);
          const res = await fetch(delUrl, {
            method: "POST",
            body: fd,
            credentials: "same-origin",
            headers: { "X-Requested-With": "XMLHttpRequest" },
          });
          if (res.ok) {
            delBtn.closest(".wj-media-item")?.remove();
            updateMediaCount();
            if (!mediaGrid.querySelector(".wj-media-item")) {
              mediaGrid.innerHTML =
                '<div class="wj-media-empty" id="wjMediaEmpty"><i class="bi bi-images"></i><p>هنوز تصویر یا گیفی برای این مقاله آپلود نشده است. فایل‌های خود را در کادر بالا رها کنید.</p></div>';
            }
          }
        } finally {
          delBtn.disabled = false;
        }
      }
    });
  }

  /* ------------------------------------------------------------------
     7. Studio Media Lightbox
  ------------------------------------------------------------------ */
  const lightbox = document.getElementById("wjStudioLightbox");
  const lightboxImg = document.getElementById("wjStudioLightboxImg");
  const lightboxCaption = document.getElementById("wjStudioLightboxCaption");
  const lightboxClose = document.getElementById("wjStudioLightboxClose");

  function openLightbox(src, alt) {
    if (!lightbox || !lightboxImg || !src) return;
    lightboxImg.src = src;
    lightboxImg.alt = alt || "";
    if (lightboxCaption) lightboxCaption.textContent = alt || "";
    lightbox.classList.add("is-open");
    lightbox.setAttribute("aria-hidden", "false");
    document.body.style.overflow = "hidden";
  }

  function closeLightbox() {
    if (!lightbox) return;
    lightbox.classList.remove("is-open");
    lightbox.setAttribute("aria-hidden", "true");
    document.body.style.overflow = "";
  }

  lightboxClose?.addEventListener("click", closeLightbox);
  lightbox?.addEventListener("click", (e) => {
    if (e.target === lightbox) closeLightbox();
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeLightbox();
  });

  /* ------------------------------------------------------------------
     8. Interactive Tag Chips Manager
  ------------------------------------------------------------------ */
  const tagEditor = document.getElementById("wjTagEditor");
  const tagsPayloadInput = document.getElementById("wjTagsPayload");
  const tagChipsList = document.getElementById("wjTagChipsList");
  const tagTypeInput = document.getElementById("wjTagTypeInput");
  const tagAddBtn = document.getElementById("wjTagAddBtn");
  const tagSuggestions = document.getElementById("wjTagSuggestions");
  const tagCountBadge = document.getElementById("wjTagCountBadge");

  if (tagEditor && tagsPayloadInput && tagChipsList && tagTypeInput) {
    let selectedTags = [];
    try {
      const parsed = JSON.parse(tagEditor.getAttribute("data-initial-tags") || "[]");
      if (Array.isArray(parsed)) selectedTags = parsed.map((t) => String(t || "").trim()).filter(Boolean);
    } catch {
      selectedTags = [];
    }

    const syncTagsUI = () => {
      tagsPayloadInput.value = JSON.stringify(selectedTags);
      if (tagCountBadge) tagCountBadge.textContent = String(selectedTags.length);

      tagChipsList.innerHTML = "";
      if (!selectedTags.length) {
        const hint = document.createElement("span");
        hint.className = "wj-tag-empty-hint";
        hint.textContent = "هنوز برچسبی انتخاب نشده است";
        tagChipsList.appendChild(hint);
      } else {
        selectedTags.forEach((name, idx) => {
          const chip = document.createElement("span");
          chip.className = "wj-tag-chip";
          chip.innerHTML = `<span>#${escapeAttr(name)}</span><button type="button" data-remove-tag="${idx}" aria-label="حذف برچسب"><i class="bi bi-x"></i></button>`;
          tagChipsList.appendChild(chip);
        });
      }

      const lowerSet = new Set(selectedTags.map((t) => t.toLowerCase()));
      tagSuggestions?.querySelectorAll(".wj-tag-suggest-pill").forEach((pill) => {
        const name = (pill.getAttribute("data-tag-name") || "").trim();
        const active = lowerSet.has(name.toLowerCase());
        pill.classList.toggle("is-selected", active);
        const icon = pill.querySelector("i");
        if (icon) icon.className = active ? "bi bi-check2" : "bi bi-plus";
      });
    };

    const addTag = (raw) => {
      const parts = String(raw || "")
        .replace(/،/g, ",")
        .split(",")
        .map((s) => s.replace(/^#+/, "").replace(/\s+/g, " ").trim())
        .filter(Boolean);
      let changed = false;
      for (const p of parts) {
        if (selectedTags.length >= 20) break;
        const exists = selectedTags.some((t) => t.toLowerCase() === p.toLowerCase());
        if (!exists) {
          selectedTags.push(p.slice(0, 80));
          changed = true;
        }
      }
      if (changed) syncTagsUI();
    };

    const toggleTag = (name) => {
      const idx = selectedTags.findIndex((t) => t.toLowerCase() === name.toLowerCase());
      if (idx >= 0) {
        selectedTags.splice(idx, 1);
        syncTagsUI();
      } else {
        addTag(name);
      }
    };

    tagTypeInput.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === "," || e.key === "،") {
        e.preventDefault();
        const val = tagTypeInput.value.trim();
        if (val) {
          addTag(val);
          tagTypeInput.value = "";
          filterSuggestions("");
        }
      } else if (e.key === "Backspace" && !tagTypeInput.value && selectedTags.length) {
        selectedTags.pop();
        syncTagsUI();
      }
    });

    const filterSuggestions = (q) => {
      const needle = (q || "").trim().toLowerCase();
      tagSuggestions?.querySelectorAll(".wj-tag-suggest-pill").forEach((pill) => {
        const name = (pill.getAttribute("data-tag-name") || "").toLowerCase();
        pill.classList.toggle("d-none", Boolean(needle) && !name.includes(needle));
      });
    };

    tagTypeInput.addEventListener("input", () => filterSuggestions(tagTypeInput.value));

    tagAddBtn?.addEventListener("click", () => {
      const val = tagTypeInput.value.trim();
      if (val) {
        addTag(val);
        tagTypeInput.value = "";
        filterSuggestions("");
      }
      tagTypeInput.focus();
    });

    tagChipsList.addEventListener("click", (e) => {
      const btn = e.target.closest("[data-remove-tag]");
      if (!btn) return;
      const idx = Number(btn.getAttribute("data-remove-tag"));
      if (!Number.isNaN(idx) && idx >= 0 && idx < selectedTags.length) {
        selectedTags.splice(idx, 1);
        syncTagsUI();
      }
    });

    tagSuggestions?.addEventListener("click", (e) => {
      const pill = e.target.closest(".wj-tag-suggest-pill");
      if (!pill) return;
      const name = (pill.getAttribute("data-tag-name") || "").trim();
      if (name) toggleTag(name);
    });

    syncTagsUI();
  }
})();
