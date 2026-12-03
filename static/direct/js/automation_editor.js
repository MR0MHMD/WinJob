/* WinDirect — Smart Auto-Reply List & Studio Controller (Wave 4)
 * - Live Grid/Table switcher on rules list
 * - Smart Page Picker (hidden for single page, visual card modal for multi-page)
 * - Post / Story / Direct trigger + Comment / Direct / Both reply channel
 * - 7-Type Message Modal with strict Form mutual exclusivity
 * - Confirm-before-switch-kind + instant cloud delete
 * - Single-file Drag & Drop XHR Uploader with strict accept filters
 * - Pure Web Audio API WAV Voice Recorder (zero CDN, offline-ready)
 * - Visual Card Picker for Showcases & Forms + Real Live Phone Preview
 */
(function () {
    "use strict";

    const MEDIA_RULES = {
        image: {
            accept: ".png,.jpg,.jpeg,image/png,image/jpeg",
            regex: /\.(png|jpe?g)$/i,
            maxMb: 8,
            title: "تصویر را اینجا بکشید و رها کنید یا کلیک کنید",
            sub: "فقط PNG یا JPG — حداکثر ۸ مگابایت (ذخیره امن در فضای ابری وین دایرکت)",
        },
        video: {
            accept: ".mp4,.mov,.avi,.webm,.ogg,video/mp4,video/quicktime,video/webm",
            regex: /\.(mp4|mov|avi|webm|ogg)$/i,
            maxMb: 25,
            title: "ویدیو را اینجا بکشید و رها کنید یا کلیک کنید",
            sub: "فرمت‌های MP4, MOV, AVI, WEBM, OGG — حداکثر ۲۵ مگابایت",
        },
        audio: {
            accept: ".mp3,.wav,.m4a,.aac,.mp4,audio/mpeg,audio/wav,audio/mp4,audio/aac",
            regex: /\.(mp3|wav|m4a|aac|mp4)$/i,
            maxMb: 25,
            title: "یا یک فایل صوتی را اینجا بکشید و رها کنید",
            sub: "فرمت‌های MP3, WAV, M4A, AAC, MP4 — حداکثر ۲۵ مگابایت",
        },
        file: {
            accept: ".pdf,application/pdf",
            regex: /\.pdf$/i,
            maxMb: 25,
            title: "فایل PDF را اینجا بکشید و رها کنید یا کلیک کنید",
            sub: "فقط فایل PDF — حداکثر ۲۵ مگابایت",
        },
    };

    const KIND_META = {
        text: { label: "پیام متنی", icon: "bi-chat-text" },
        image: { label: "تصویر", icon: "bi-image" },
        video: { label: "ویدیو", icon: "bi-camera-video" },
        audio: { label: "صوت / ویس", icon: "bi-mic" },
        file: { label: "فایل PDF", icon: "bi-file-earmark-pdf" },
        showcase: { label: "ویترین اسلایدی", icon: "bi-images" },
        form: { label: "فرم هوشمند", icon: "bi-ui-checks-grid" },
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

    function getCsrfToken() {
        const inp = document.querySelector('input[name="csrfmiddlewaretoken"]');
        return inp ? inp.value : "";
    }

    function parseJsonScript(id, fallback) {
        try {
            const el = document.getElementById(id);
            if (!el) return fallback;
            return JSON.parse(el.textContent || "") || fallback;
        } catch (_) {
            return fallback;
        }
    }

    /* ------------------------------------------------------------------
       Pure JS 16-bit PCM WAV Encoder for Web Audio API Voice Recorder
       ------------------------------------------------------------------ */


    /* ------------------------------------------------------------------
       Custom WinDirect Audio & Video Player Engine (Zero native browser chrome)
       ------------------------------------------------------------------ */
    const WAVE_HEIGHTS = [32, 58, 44, 82, 66, 95, 50, 74, 88, 40, 64, 92, 55, 78, 46, 86, 62, 70, 38, 80, 52, 68, 42, 60];
    let activeMediaEl = null;

    function fmtMediaTime(sec) {
        if (!isFinite(sec) || sec < 0) return "0:00";
        const s = Math.floor(sec);
        const m = Math.floor(s / 60);
        const r = String(s % 60).padStart(2, "0");
        return m + ":" + r;
    }

    function buildCustomAudioHtml(url) {
        const bars = WAVE_HEIGHTS.map(function (h, i) {
            return '<span class="wd-ap-bar" data-bar="' + i + '" style="height:' + h + '%"></span>';
        }).join("");
        return (
            '<div class="wd-ap" data-wd-audio-player data-src="' + escapeHtml(url) + '">' +
                '<button type="button" class="wd-ap-play" data-ap-toggle aria-label="پخش"><i class="bi bi-play-fill"></i></button>' +
                '<div class="wd-ap-mid">' +
                    '<div class="wd-ap-wave" data-ap-wave>' + bars + '</div>' +
                    '<div class="wd-ap-meta"><span data-ap-cur>0:00</span><span data-ap-dur>0:00</span></div>' +
                '</div>' +
                '<button type="button" class="wd-ap-speed" data-ap-speed>1x</button>' +
                '<audio preload="metadata" src="' + escapeHtml(url) + '"></audio>' +
            '</div>'
        );
    }

    function buildCustomVideoHtml(url) {
        return (
            '<div class="wd-vp" data-wd-video-player>' +
                '<video preload="metadata" playsinline src="' + escapeHtml(url) + '"></video>' +
                '<button type="button" class="wd-vp-bigplay" data-vp-toggle aria-label="پخش"><i class="bi bi-play-fill"></i></button>' +
                '<div class="wd-vp-controls">' +
                    '<button type="button" class="wd-vp-btn" data-vp-toggle aria-label="پخش"><i class="bi bi-play-fill"></i></button>' +
                    '<div class="wd-vp-track" data-vp-track><div class="wd-vp-fill" data-vp-fill></div></div>' +
                    '<span class="wd-vp-time" data-vp-time>0:00</span>' +
                    '<button type="button" class="wd-vp-btn" data-vp-mute aria-label="صدا"><i class="bi bi-volume-up-fill"></i></button>' +
                    '<button type="button" class="wd-vp-btn" data-vp-fs aria-label="تمام‌صفحه"><i class="bi bi-arrows-fullscreen"></i></button>' +
                '</div>' +
            '</div>'
        );
    }

    function hydrateCustomPlayers(rootEl) {
        if (!rootEl) return;

        // Audio players
        rootEl.querySelectorAll("[data-wd-audio-player]").forEach(function (wrap) {
            if (wrap.dataset.hydrated) return;
            wrap.dataset.hydrated = "1";
            const audio = wrap.querySelector("audio");
            const playBtn = wrap.querySelector("[data-ap-toggle]");
            const waveEl = wrap.querySelector("[data-ap-wave]");
            const curEl = wrap.querySelector("[data-ap-cur]");
            const durEl = wrap.querySelector("[data-ap-dur]");
            const speedBtn = wrap.querySelector("[data-ap-speed]");
            const bars = Array.prototype.slice.call(wrap.querySelectorAll(".wd-ap-bar"));
            if (!audio || !playBtn) return;

            const speeds = [1, 1.5, 2];
            let speedIdx = 0;

            function syncWave() {
                const dur = audio.duration || 0;
                const pct = dur > 0 ? audio.currentTime / dur : 0;
                const litCount = Math.round(pct * bars.length);
                bars.forEach(function (b, idx) { b.classList.toggle("is-played", idx < litCount); });
                if (curEl) curEl.textContent = fmtMediaTime(audio.currentTime);
            }

            audio.addEventListener("loadedmetadata", function () {
                if (durEl) durEl.textContent = fmtMediaTime(audio.duration);
            });
            audio.addEventListener("timeupdate", syncWave);
            audio.addEventListener("play", function () {
                if (activeMediaEl && activeMediaEl !== audio) {
                    try { activeMediaEl.pause(); } catch (_) {}
                }
                activeMediaEl = audio;
                playBtn.innerHTML = '<i class="bi bi-pause-fill"></i>';
            });
            audio.addEventListener("pause", function () {
                playBtn.innerHTML = '<i class="bi bi-play-fill"></i>';
            });
            audio.addEventListener("ended", function () {
                playBtn.innerHTML = '<i class="bi bi-play-fill"></i>';
                syncWave();
            });

            playBtn.addEventListener("click", function (e) {
                e.stopPropagation();
                if (audio.paused) audio.play().catch(function () {});
                else audio.pause();
            });

            if (waveEl) {
                waveEl.addEventListener("click", function (e) {
                    e.stopPropagation();
                    if (!audio.duration) return;
                    const rect = waveEl.getBoundingClientRect();
                    const ratio = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
                    audio.currentTime = ratio * audio.duration;
                    syncWave();
                });
            }

            if (speedBtn) {
                speedBtn.addEventListener("click", function (e) {
                    e.stopPropagation();
                    speedIdx = (speedIdx + 1) % speeds.length;
                    audio.playbackRate = speeds[speedIdx];
                    speedBtn.textContent = speeds[speedIdx] + "x";
                });
            }
        });

        // Video players
        rootEl.querySelectorAll("[data-wd-video-player]").forEach(function (wrap) {
            if (wrap.dataset.hydrated) return;
            wrap.dataset.hydrated = "1";
            const video = wrap.querySelector("video");
            const toggleBtns = wrap.querySelectorAll("[data-vp-toggle]");
            const trackEl = wrap.querySelector("[data-vp-track]");
            const fillEl = wrap.querySelector("[data-vp-fill]");
            const timeEl = wrap.querySelector("[data-vp-time]");
            const muteBtn = wrap.querySelector("[data-vp-mute]");
            const fsBtn = wrap.querySelector("[data-vp-fs]");
            if (!video) return;

            function syncPlayIcon() {
                const icon = video.paused ? '<i class="bi bi-play-fill"></i>' : '<i class="bi bi-pause-fill"></i>';
                wrap.classList.toggle("is-playing", !video.paused);
                toggleBtns.forEach(function (b) { b.innerHTML = icon; });
            }

            function togglePlay(e) {
                if (e) e.stopPropagation();
                if (video.paused) video.play().catch(function () {});
                else video.pause();
            }

            video.addEventListener("click", togglePlay);
            toggleBtns.forEach(function (b) { b.addEventListener("click", togglePlay); });

            video.addEventListener("play", function () {
                if (activeMediaEl && activeMediaEl !== video) {
                    try { activeMediaEl.pause(); } catch (_) {}
                }
                activeMediaEl = video;
                syncPlayIcon();
            });
            video.addEventListener("pause", syncPlayIcon);
            video.addEventListener("ended", syncPlayIcon);
            video.addEventListener("timeupdate", function () {
                const dur = video.duration || 0;
                if (fillEl && dur > 0) fillEl.style.width = ((video.currentTime / dur) * 100) + "%";
                if (timeEl) timeEl.textContent = fmtMediaTime(video.currentTime);
            });
            video.addEventListener("loadedmetadata", function () {
                if (timeEl) timeEl.textContent = fmtMediaTime(video.duration);
            });

            if (trackEl) {
                trackEl.addEventListener("click", function (e) {
                    e.stopPropagation();
                    if (!video.duration) return;
                    const rect = trackEl.getBoundingClientRect();
                    const ratio = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
                    video.currentTime = ratio * video.duration;
                });
            }
            if (muteBtn) {
                muteBtn.addEventListener("click", function (e) {
                    e.stopPropagation();
                    video.muted = !video.muted;
                    muteBtn.innerHTML = video.muted
                        ? '<i class="bi bi-volume-mute-fill"></i>'
                        : '<i class="bi bi-volume-up-fill"></i>';
                });
            }
            if (fsBtn) {
                fsBtn.addEventListener("click", function (e) {
                    e.stopPropagation();
                    if (video.requestFullscreen) video.requestFullscreen();
                });
            }
        });
    }

    function encodeAudioBufferToWavBlob(audioBuffer, forceMono) {
        const numCh = forceMono ? 1 : Math.min(2, audioBuffer.numberOfChannels || 1);
        const sampleRate = audioBuffer.sampleRate || 44100;
        const length = audioBuffer.length;
        const bytesPerSample = 2;
        const blockAlign = numCh * bytesPerSample;
        const dataSize = length * blockAlign;
        const buffer = new ArrayBuffer(44 + dataSize);
        const view = new DataView(buffer);

        function writeStr(pos, s) {
            for (let i = 0; i < s.length; i++) view.setUint8(pos + i, s.charCodeAt(i));
        }

        writeStr(0, "RIFF");
        view.setUint32(4, 36 + dataSize, true);
        writeStr(8, "WAVE");
        writeStr(12, "fmt ");
        view.setUint32(16, 16, true);
        view.setUint16(20, 1, true); // PCM
        view.setUint16(22, numCh, true);
        view.setUint32(24, sampleRate, true);
        view.setUint32(28, sampleRate * blockAlign, true);
        view.setUint16(32, blockAlign, true);
        view.setUint16(34, 16, true);
        writeStr(36, "data");
        view.setUint32(40, dataSize, true);

        const ch0 = audioBuffer.getChannelData(0);
        const ch1 = numCh === 2 && audioBuffer.numberOfChannels > 1 ? audioBuffer.getChannelData(1) : null;

        let offset = 44;
        for (let i = 0; i < length; i++) {
            if (numCh === 2 && ch1) {
                const s0 = Math.max(-1, Math.min(1, ch0[i]));
                const s1 = Math.max(-1, Math.min(1, ch1[i]));
                view.setInt16(offset, s0 < 0 ? s0 * 0x8000 : s0 * 0x7fff, true);
                view.setInt16(offset + 2, s1 < 0 ? s1 * 0x8000 : s1 * 0x7fff, true);
                offset += 4;
            } else {
                const sample = ch1 ? (ch0[i] + ch1[i]) * 0.5 : ch0[i];
                const s = Math.max(-1, Math.min(1, sample));
                view.setInt16(offset, s < 0 ? s * 0x8000 : s * 0x7fff, true);
                offset += 2;
            }
        }
        return new Blob([view], { type: "audio/wav" });
    }

    function convertMp3ToWavFile(file) {
        return new Promise(function (resolve, reject) {
            const AudioCtx = window.AudioContext || window.webkitAudioContext;
            if (!AudioCtx) {
                reject(new Error("مرورگر شما از تبدیل خودکار MP3 پشتیبانی نمی‌کند؛ لطفاً فایل WAV یا M4A آپلود کنید."));
                return;
            }
            file.arrayBuffer().then(function (buf) {
                const ctx = new AudioCtx();
                return ctx.decodeAudioData(buf).then(function (decoded) {
                    try { ctx.close(); } catch (_) {}
                    const baseName = (file.name || "audio").replace(/\.mp3$/i, "");
                    const maxBytes = 25 * 1024 * 1024;
                    // اول با کیفیت اصلی کامل (sampleRate واقعی + استریو) تبدیل می‌کنیم
                    let wavBlob = encodeAudioBufferToWavBlob(decoded, false);
                    // فقط اگر حجم بالای ۲۵ مگابایت شد، به مونو با همان sampleRate اصلی تبدیل می‌کنیم
                    if (wavBlob.size > maxBytes && decoded.numberOfChannels > 1) {
                        wavBlob = encodeAudioBufferToWavBlob(decoded, true);
                    }
                    resolve(new File([wavBlob], baseName + ".wav", { type: "audio/wav" }));
                });
            }).catch(function () {
                reject(new Error("تبدیل فایل MP3 به فرمت استاندارد اینستاگرام ناموفق بود؛ لطفاً فایل WAV یا M4A انتخاب کنید."));
            });
        });
    }

    function encodeWavBlob(chunks, sampleRate) {
        let totalLen = 0;
        for (let i = 0; i < chunks.length; i++) totalLen += chunks[i].length;
        const merged = new Float32Array(totalLen);
        let offset = 0;
        for (let i = 0; i < chunks.length; i++) {
            merged.set(chunks[i], offset);
            offset += chunks[i].length;
        }

        const buffer = new ArrayBuffer(44 + merged.length * 2);
        const view = new DataView(buffer);

        function writeStr(pos, s) {
            for (let i = 0; i < s.length; i++) view.setUint8(pos + i, s.charCodeAt(i));
        }

        writeStr(0, "RIFF");
        view.setUint32(4, 36 + merged.length * 2, true);
        writeStr(8, "WAVE");
        writeStr(12, "fmt ");
        view.setUint32(16, 16, true);
        view.setUint16(20, 1, true); // PCM
        view.setUint16(22, 1, true); // Mono
        view.setUint32(24, sampleRate, true);
        view.setUint32(28, sampleRate * 2, true);
        view.setUint16(32, 2, true);
        view.setUint16(34, 16, true);
        writeStr(36, "data");
        view.setUint32(40, merged.length * 2, true);

        let pos = 44;
        for (let i = 0; i < merged.length; i++) {
            const s = Math.max(-1, Math.min(1, merged[i]));
            view.setInt16(pos, s < 0 ? s * 0x8000 : s * 0x7fff, true);
            pos += 2;
        }
        return new Blob([view], { type: "audio/wav" });
    }

    /* ------------------------------------------------------------------
       1. Rules List Page (Grid/Table Switcher + Confirm)
       ------------------------------------------------------------------ */
    function initListPage() {
        const toggleBtns = document.querySelectorAll("[data-wd-view]");
        const viewInput = document.getElementById("wdRulesViewInput");
        const panes = document.querySelectorAll("[data-wd-view-pane]");

        toggleBtns.forEach(function (btn) {
            btn.addEventListener("click", function () {
                const mode = btn.getAttribute("data-wd-view");
                toggleBtns.forEach(function (b) { b.classList.toggle("is-active", b === btn); });
                panes.forEach(function (pane) {
                    pane.classList.toggle("d-none", pane.getAttribute("data-wd-view-pane") !== mode);
                });
                if (viewInput) viewInput.value = mode;
                try {
                    const url = new URL(window.location.href);
                    url.searchParams.set("view", mode);
                    window.history.replaceState({}, "", url.toString());
                } catch (_) {}
            });
        });

    }

    /* ------------------------------------------------------------------
       2. Smart Auto-Reply Studio
       ------------------------------------------------------------------ */
    function initStudio() {
        const root = document.getElementById("wdRuleStudioRoot");
        const form = document.getElementById("wdRuleForm");
        if (!root || !form) return;

        const uploadUrl = root.getAttribute("data-upload-url") || "";
        const deleteMediaUrlTpl = root.getAttribute("data-delete-media-url-tpl") || "";
        const postsLoadUrl = root.getAttribute("data-posts-load-url") || "";
        const postsStatusUrl = root.getAttribute("data-posts-status-url") || "";
        const storiesLoadUrl = root.getAttribute("data-stories-load-url") || "";
        const storiesStatusUrl = root.getAttribute("data-stories-status-url") || "";

        const maxKeywords = parseInt(root.getAttribute("data-max-keywords") || "20", 10);
        const minReplies = parseInt(root.getAttribute("data-min-replies") || "3", 10);
        const maxReplies = parseInt(root.getAttribute("data-max-replies") || "5", 10);
        const maxItems = parseInt(root.getAttribute("data-max-items") || "5", 10);
        const maxButtons = parseInt(root.getAttribute("data-max-buttons") || "3", 10);

        const connInput = document.getElementById("id_connection");
        const targetInput = document.getElementById("id_target_type");
        const postMediaInput = document.getElementById("id_post_media_id");
        const channelInput = document.getElementById("id_reply_channel");
        const itemsJsonInput = document.getElementById("wdResponseItemsJson");
        const hiddenKeywordsWrap = document.getElementById("wdHiddenKeywordsWrap");
        const requireFollowInput = document.getElementById("id_require_follow");
        const matchTypeSelect = document.getElementById("id_match_type");
        const matchAnyOpt = document.getElementById("wdMatchAnyOpt");
        const kwInputCol = document.getElementById("wdKwInputCol");
        const anyMatchBanner = document.getElementById("wdAnyMatchBanner");
        const showcaseSlideState = {};
        const followPromptInput = document.getElementById("id_follow_prompt_text");
        const followBtnInput = document.getElementById("id_follow_prompt_button");
        const openingPromptInput = document.getElementById("id_opening_prompt_text");
        const openingBtnInput = document.getElementById("id_opening_prompt_button");

        let keywords = parseJsonScript("wdExistingKeywords", []);
        let commentReplies = parseJsonScript("wdExistingReplies", []);
        let responseItems = parseJsonScript("wdExistingItems", []);
        const showcasesData = parseJsonScript("wdShowcasesData", []);
        const formsData = parseJsonScript("wdFormsData", []);
        const connectionsMeta = parseJsonScript("wdConnectionsMeta", {});

        while (commentReplies.length < minReplies) commentReplies.push("");

        /* ---- Smart Page Picker ---- */
        const pickedBox = document.getElementById("wdRulePickedBox");
        const pickPageBtn = document.getElementById("wdRulePickPageBtn");
        const pickedName = document.getElementById("wdRulePickedName");
        const pickedAvatar = document.getElementById("wdRulePickedAvatar");
        const pagePickerModalEl = document.getElementById("wdPagePickerModal");
        const previewUsernameEl = document.getElementById("wdPreviewUsername");
        const previewAvatarEl = document.getElementById("wdPreviewAvatar");

        function syncPageUI() {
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
            document.querySelectorAll("[data-pick-conn]").forEach(function (card) {
                card.classList.toggle("is-selected", card.getAttribute("data-pick-conn") === cid);
            });
        }

        document.querySelectorAll("[data-pick-conn]").forEach(function (card) {
            card.addEventListener("click", function () {
                if (connInput) connInput.value = card.getAttribute("data-pick-conn");
                if (postMediaInput) postMediaInput.value = "";
                syncPageUI();
                syncTriggerAndChannelUI();
                if (pagePickerModalEl && window.bootstrap) {
                    const inst = window.bootstrap.Modal.getInstance(pagePickerModalEl);
                    if (inst) inst.hide();
                }
            });
        });

        /* ---- Trigger & Channel UI ---- */
        const mediaScopeBox = document.getElementById("wdMediaScopeBox");
        const mediaScopeTitle = document.getElementById("wdMediaScopeTitle");
        const mediaScopeLabel = document.getElementById("wdMediaScopeLabel");
        const openMediaPickerLbl = document.getElementById("wdOpenMediaPickerLbl");
        const clearMediaScopeBtn = document.getElementById("wdClearMediaScopeBtn");
        const channelSection = document.getElementById("wdChannelSection");
        const commentRepliesSection = document.getElementById("wdCommentRepliesSection");
        const directSequenceSection = document.getElementById("wdDirectSequenceSection");
        const openingGateBox = document.getElementById("wdOpeningGateBox");
        const followGateBox = document.getElementById("wdFollowGateBox");
        const followFieldsWrap = document.getElementById("wdFollowFieldsWrap");

        function syncTriggerAndChannelUI() {
            const target = targetInput ? targetInput.value : "post";
            if (target !== "post" && channelInput) {
                channelInput.value = "direct";
            }
            const channel = channelInput ? channelInput.value : "direct";

            document.querySelectorAll("[data-target-choice]").forEach(function (btn) {
                btn.classList.toggle("is-active", btn.getAttribute("data-target-choice") === target);
            });
            document.querySelectorAll("[data-channel-choice]").forEach(function (btn) {
                btn.classList.toggle("is-active", btn.getAttribute("data-channel-choice") === channel);
            });

            if (mediaScopeBox) {
                mediaScopeBox.classList.toggle("d-none", target === "direct");
                const hasSpecific = Boolean(postMediaInput && postMediaInput.value.trim());
                if (target === "post") {
                    if (mediaScopeTitle) mediaScopeTitle.textContent = "محدوده اعمال روی پست‌ها";
                    if (mediaScopeLabel) mediaScopeLabel.textContent = hasSpecific ? ("پست انتخاب‌شده (کد: " + postMediaInput.value + ")") : "همه پست‌ها و ریلزهای پیج";
                    if (openMediaPickerLbl) openMediaPickerLbl.textContent = "انتخاب پست مشخص";
                } else if (target === "story") {
                    if (mediaScopeTitle) mediaScopeTitle.textContent = "محدوده اعمال روی استوری‌ها";
                    if (mediaScopeLabel) mediaScopeLabel.textContent = hasSpecific ? ("استوری انتخاب‌شده (کد: " + postMediaInput.value + ")") : "همه استوری‌های فعال پیج";
                    if (openMediaPickerLbl) openMediaPickerLbl.textContent = "انتخاب استوری مشخص";
                }
                if (clearMediaScopeBtn) clearMediaScopeBtn.classList.toggle("d-none", !hasSpecific);
            }

            if (channelSection) channelSection.classList.toggle("d-none", target !== "post");
            if (commentRepliesSection) {
                commentRepliesSection.classList.toggle(
                    "d-none",
                    !(target === "post" && (channel === "comment" || channel === "both"))
                );
            }
            if (directSequenceSection) {
                directSequenceSection.classList.toggle(
                    "d-none",
                    target === "post" && channel === "comment"
                );
            }

            const isPostWithDirect = target === "post" && (channel === "direct" || channel === "both");
            if (followGateBox) followGateBox.classList.toggle("d-none", !isPostWithDirect);
            if (followFieldsWrap && requireFollowInput) {
                followFieldsWrap.classList.toggle("d-none", !requireFollowInput.checked);
            }
            if (openingGateBox) {
                const showOpening = isPostWithDirect && responseItems.length > 1 && !(requireFollowInput && requireFollowInput.checked);
                openingGateBox.classList.toggle("d-none", !showOpening);
            }

            if (matchTypeSelect && matchAnyOpt) {
                const allowAny = target === "post" || target === "story";
                matchAnyOpt.disabled = !allowAny;
                matchAnyOpt.hidden = !allowAny;
                if (!allowAny && matchTypeSelect.value === "any") {
                    matchTypeSelect.value = "contains";
                }
                const isAny = matchTypeSelect.value === "any";
                if (kwInputCol) kwInputCol.classList.toggle("d-none", isAny);
                if (kwChipsEl) kwChipsEl.classList.toggle("d-none", isAny);
                if (anyMatchBanner) anyMatchBanner.classList.toggle("d-none", !isAny);
            }

            renderPhonePreview();
        }

        document.querySelectorAll("[data-target-choice]").forEach(function (btn) {
            btn.addEventListener("click", function () {
                const next = btn.getAttribute("data-target-choice");
                if (targetInput) targetInput.value = next;
                if (postMediaInput) postMediaInput.value = "";
                syncTriggerAndChannelUI();
            });
        });

        document.querySelectorAll("[data-channel-choice]").forEach(function (btn) {
            btn.addEventListener("click", function () {
                if (channelInput) channelInput.value = btn.getAttribute("data-channel-choice");
                syncTriggerAndChannelUI();
            });
        });

        if (clearMediaScopeBtn) {
            clearMediaScopeBtn.addEventListener("click", function () {
                if (postMediaInput) postMediaInput.value = "";
                syncTriggerAndChannelUI();
            });
        }

        if (requireFollowInput) requireFollowInput.addEventListener("change", syncTriggerAndChannelUI);
        if (matchTypeSelect) matchTypeSelect.addEventListener("change", syncTriggerAndChannelUI);
        [followPromptInput, followBtnInput, openingPromptInput, openingBtnInput].forEach(function (el) {
            if (el) el.addEventListener("input", renderPhonePreview);
        });

        /* ---- Async Post / Story Picker Modal ---- */
        const mediaPickerModalEl = document.getElementById("wdMediaPickerModal");
        const mediaPickerTitle = document.getElementById("wdMediaPickerTitle");
        const mediaPickerBody = document.getElementById("wdMediaPickerBody");
        const openMediaPickerBtn = document.getElementById("wdOpenMediaPickerBtn");
        const reloadMediaPickerBtn = document.getElementById("wdMediaPickerReloadBtn");
        let pollTimer = null;

        function renderMediaSkeletons() {
            if (!mediaPickerBody) return;
            let html = "";
            for (let i = 0; i < 8; i++) {
                html +=
                    '<div class="wd-media-skeleton-card">' +
                        '<div class="wd-skeleton wd-media-sk-thumb"></div>' +
                        '<div class="p-2">' +
                            '<div class="wd-skeleton wd-media-sk-line"></div>' +
                            '<div class="wd-skeleton wd-media-sk-line is-short"></div>' +
                        '</div>' +
                    '</div>';
            }
            mediaPickerBody.innerHTML = html;
        }

        function fetchRemoteMedia(forceRefresh) {
            const cid = connInput ? String(connInput.value || "").trim() : "";
            const target = targetInput ? targetInput.value : "post";
            if (!cid) {
                if (pagePickerModalEl && window.bootstrap) {
                    window.bootstrap.Modal.getOrCreateInstance(pagePickerModalEl).show();
                } else {
                    window.wdToast("ابتدا پیج اینستاگرام را انتخاب کنید.");
                }
                return;
            }
            if (pollTimer) { clearTimeout(pollTimer); pollTimer = null; }
            if (mediaPickerTitle) {
                mediaPickerTitle.innerHTML = target === "story"
                    ? '<i class="bi bi-play-circle me-2"></i>انتخاب استوری فعال پیج'
                    : '<i class="bi bi-grid-1x2 me-2"></i>انتخاب پست یا ریلز پیج';
            }
            renderMediaSkeletons();

            const loadUrl = target === "story" ? storiesLoadUrl : postsLoadUrl;
            const statusUrl = target === "story" ? storiesStatusUrl : postsStatusUrl;

            // اگر forceRefresh نیست، اول وضعیت کش فعلی را چک کن تا اگر آماده است فوری نمایش دهد
            if (!forceRefresh) {
                fetch(statusUrl + "?connection_id=" + encodeURIComponent(cid), {
                    headers: { "X-Requested-With": "XMLHttpRequest" },
                })
                    .then(function (r) { return r.json(); })
                    .then(function (st) {
                        if (st.status === "ready") {
                            renderMediaPickerItems(target === "story" ? (st.stories || []) : (st.posts || []), target);
                        } else if (st.status === "loading") {
                            pollMediaStatus(statusUrl, cid, target, 0);
                        } else {
                            triggerRemoteLoad(loadUrl, statusUrl, cid, target);
                        }
                    })
                    .catch(function () {
                        triggerRemoteLoad(loadUrl, statusUrl, cid, target);
                    });
                return;
            }

            triggerRemoteLoad(loadUrl, statusUrl, cid, target);
        }

        function triggerRemoteLoad(loadUrl, statusUrl, cid, target) {
            const fd = new FormData();
            fd.append("connection_id", cid);
            fetch(loadUrl, {
                method: "POST",
                headers: { "X-CSRFToken": getCsrfToken(), "X-Requested-With": "XMLHttpRequest" },
                body: fd,
            })
                .then(function (r) { return r.json(); })
                .then(function (data) {
                    if (data.status === "ready") {
                        renderMediaPickerItems(target === "story" ? (data.stories || []) : (data.posts || []), target);
                    } else if (data.success || data.status === "loading") {
                        pollMediaStatus(statusUrl, cid, target, 0);
                    } else {
                        if (mediaPickerBody) {
                            mediaPickerBody.innerHTML = '<div class="wd-media-picker-msg text-warning"><i class="bi bi-exclamation-circle fs-3 d-block mb-2"></i>' + escapeHtml(data.message || "خطا در ارسال درخواست دریافت لیست.") + '</div>';
                        }
                    }
                })
                .catch(function () {
                    if (mediaPickerBody) {
                        mediaPickerBody.innerHTML = '<div class="wd-media-picker-msg text-danger"><i class="bi bi-wifi-off fs-3 d-block mb-2"></i>خطا در ارتباط با سرور.</div>';
                    }
                });
        }

        function pollMediaStatus(statusUrl, cid, target, tries) {
            if (tries > 25) {
                if (mediaPickerBody) {
                    mediaPickerBody.innerHTML = '<div class="wd-media-picker-msg text-warning"><i class="bi bi-clock-history fs-3 d-block mb-2"></i>زمان دریافت لیست به پایان رسید؛ روی «بروزرسانی لیست» کلیک کنید.</div>';
                }
                return;
            }
            fetch(statusUrl + "?connection_id=" + encodeURIComponent(cid), {
                headers: { "X-Requested-With": "XMLHttpRequest" },
            })
                .then(function (r) { return r.json(); })
                .then(function (data) {
                    if (data.status === "ready") {
                        renderMediaPickerItems(target === "story" ? (data.stories || []) : (data.posts || []), target);
                    } else if (data.status === "failed" || data.status === "error") {
                        if (mediaPickerBody) {
                            mediaPickerBody.innerHTML = '<div class="wd-media-picker-msg text-danger"><i class="bi bi-exclamation-triangle fs-3 d-block mb-2"></i>' + escapeHtml(data.message || "خطا در دریافت لیست") + '</div>';
                        }
                    } else {
                        pollTimer = setTimeout(function () { pollMediaStatus(statusUrl, cid, target, tries + 1); }, 1100);
                    }
                })
                .catch(function () {
                    if (mediaPickerBody) {
                        mediaPickerBody.innerHTML = '<div class="wd-media-picker-msg text-danger">خطا در بررسی وضعیت دریافت.</div>';
                    }
                });
        }

        function renderMediaPickerItems(items, target) {
            if (!mediaPickerBody) return;
            if (!items || !items.length) {
                const emptyText = target === "story"
                    ? "در حال حاضر هیچ استوری فعالی (۲۴ ساعت اخیر) در این پیج وجود ندارد."
                    : "هیچ پست یا ریلزی در این پیج یافت نشد.";
                mediaPickerBody.innerHTML = '<div class="wd-media-picker-msg text-muted"><i class="bi bi-inbox fs-2 d-block mb-2"></i>' + emptyText + '</div>';
                return;
            }
            const curId = postMediaInput ? postMediaInput.value : "";
            mediaPickerBody.innerHTML = items.map(function (it) {
                const mid = String(it.id || it.media_id || "");
                const mType = String(it.media_type || "").toUpperCase();
                const isVideo = mType === "VIDEO" || mType === "REELS" || /\.mp4(\?|$)/i.test(String(it.media_url || ""));
                const thumb = it.thumbnail_url || (!isVideo ? it.media_url : "") || "";
                const cap = (it.caption || "").trim() || (isVideo ? "ویدیو / ریلز #" + mid.slice(-6) : "پست #" + mid.slice(-6));
                let mediaEl = "";
                if (thumb) {
                    mediaEl = '<img src="' + escapeHtml(thumb) + '" alt="" loading="lazy">';
                } else if (isVideo && it.media_url) {
                    mediaEl = '<video src="' + escapeHtml(it.media_url) + '#t=0.5" muted playsinline preload="metadata"></video>';
                } else {
                    mediaEl = '<div class="wd-media-tile-fallback"><i class="bi bi-' + (isVideo ? 'play-btn-fill' : 'image') + '"></i></div>';
                }
                const typeBadge = isVideo
                    ? '<span class="wd-media-type-badge"><i class="bi bi-play-fill"></i> ریلز / ویدیو</span>'
                    : (mType === "CAROUSEL_ALBUM" ? '<span class="wd-media-type-badge"><i class="bi bi-layers"></i> آلبوم</span>' : '');
                return (
                    '<button type="button" class="wd-media-tile ' + (mid === curId ? "is-selected" : "") + '" data-pick-media="' + escapeHtml(mid) + '">' +
                        '<div class="wd-media-tile-visual">' + mediaEl + typeBadge + '</div>' +
                        '<div class="wd-media-tile-cap" title="' + escapeHtml(cap) + '">' + escapeHtml(cap) + '</div>' +
                    '</button>'
                );
            }).join("");
        }

        if (mediaPickerBody) {
            mediaPickerBody.addEventListener("click", function (e) {
                const tile = e.target.closest("[data-pick-media]");
                if (!tile) return;
                if (postMediaInput) postMediaInput.value = tile.getAttribute("data-pick-media") || "";
                syncTriggerAndChannelUI();
                if (mediaPickerModalEl && window.bootstrap) {
                    const inst = window.bootstrap.Modal.getInstance(mediaPickerModalEl);
                    if (inst) inst.hide();
                }
            });
        }
        if (openMediaPickerBtn) {
            openMediaPickerBtn.addEventListener("click", function () {
                if (mediaPickerModalEl && window.bootstrap) {
                    window.bootstrap.Modal.getOrCreateInstance(mediaPickerModalEl).show();
                }
                fetchRemoteMedia(false);
            });
        }
        if (reloadMediaPickerBtn) {
            reloadMediaPickerBtn.addEventListener("click", function () { fetchRemoteMedia(true); });
        }

        /* ---- Keywords ---- */
        const kwInput = document.getElementById("wdKwInput");
        const kwAddBtn = document.getElementById("wdKwAddBtn");
        const kwChipsEl = document.getElementById("wdKeywordsChips");
        const kwCountBadge = document.getElementById("wdKwCountBadge");

        function renderKeywords() {
            if (kwCountBadge) kwCountBadge.textContent = keywords.length + " / " + maxKeywords;
            if (hiddenKeywordsWrap) {
                hiddenKeywordsWrap.innerHTML = keywords.map(function (k) {
                    return '<input type="hidden" name="keywords[]" value="' + escapeHtml(k) + '">';
                }).join("");
            }
            if (kwChipsEl) {
                if (!keywords.length) {
                    kwChipsEl.innerHTML = '<span class="text-muted small">هنوز کلیدواژه‌ای اضافه نشده است.</span>';
                } else {
                    kwChipsEl.innerHTML = keywords.map(function (k, idx) {
                        return (
                            '<span class="wd-kw-pill">' +
                                '<span>' + escapeHtml(k) + '</span>' +
                                '<button type="button" data-rm-kw="' + idx + '" aria-label="حذف"><i class="bi bi-x"></i></button>' +
                            '</span>'
                        );
                    }).join("");
                }
            }
            renderPhonePreview();
        }

        function addKeywordFromInput() {
            if (!kwInput) return;
            const val = kwInput.value.trim();
            if (!val) return;
            if (keywords.length >= maxKeywords) {
                window.wdToast("حداکثر " + maxKeywords + " کلیدواژه مجاز است.");
                return;
            }
            if (!keywords.some(function (k) { return k.toLowerCase() === val.toLowerCase(); })) {
                keywords.push(val);
            }
            kwInput.value = "";
            renderKeywords();
        }

        if (kwAddBtn) kwAddBtn.addEventListener("click", addKeywordFromInput);
        if (kwInput) {
            kwInput.addEventListener("keydown", function (e) {
                if (e.key === "Enter") {
                    e.preventDefault();
                    addKeywordFromInput();
                }
            });
        }
        if (kwChipsEl) {
            kwChipsEl.addEventListener("click", function (e) {
                const btn = e.target.closest("[data-rm-kw]");
                if (!btn) return;
                keywords.splice(parseInt(btn.getAttribute("data-rm-kw"), 10), 1);
                renderKeywords();
            });
        }

        /* ---- Comment Replies Builder ---- */
        const repliesListEl = document.getElementById("wdCommentRepliesList");
        const replyCountBadge = document.getElementById("wdReplyCountBadge");
        const addReplyBtn = document.getElementById("wdAddCommentReplyBtn");

        const REPLY_PLACEHOLDERS = [
            "پاسخ ۱ (الزامی): مثلاً دایرکت براتون ارسال شد 🌹",
            "پاسخ ۲ (الزامی): مثلاً پیام‌تون رو توی دایرکت جواب دادم ✨",
            "پاسخ ۳ (الزامی): مثلاً لینک و جزئیات براتون دایرکت شد 🙌",
            "پاسخ ۴ (اختیاری): مثلاً دایرکت‌تون رو چک کنید لطفاً 💌",
            "پاسخ ۵ (اختیاری): مثلاً اطلاعات کامل رو براتون فرستادم 🌟",
        ];

        function renderCommentReplies() {
            const filledCount = commentReplies.filter(function (s) { return s.trim(); }).length;
            if (replyCountBadge) replyCountBadge.textContent = filledCount + " / " + maxReplies;
            if (addReplyBtn) addReplyBtn.disabled = commentReplies.length >= maxReplies;
            if (!repliesListEl) return;
            repliesListEl.innerHTML = commentReplies.map(function (txt, idx) {
                const ph = REPLY_PLACEHOLDERS[idx] || ("پاسخ کامنت شماره " + (idx + 1));
                return (
                    '<div class="wd-comment-reply-row" data-ridx="' + idx + '">' +
                        '<input type="text" name="comment_replies[]" class="form-control" maxlength="500" value="' + escapeHtml(txt) + '" placeholder="' + escapeHtml(ph) + '">' +
                        (commentReplies.length > minReplies
                            ? '<button type="button" class="btn btn-wd-danger-ghost btn-sm" data-rm-reply="' + idx + '" title="حذف"><i class="bi bi-trash3"></i></button>'
                            : '') +
                    '</div>'
                );
            }).join("");
            renderPhonePreview();
        }

        if (repliesListEl) {
            repliesListEl.addEventListener("input", function (e) {
                const row = e.target.closest("[data-ridx]");
                if (!row) return;
                commentReplies[parseInt(row.getAttribute("data-ridx"), 10)] = e.target.value;
                if (replyCountBadge) {
                    const filledCount = commentReplies.filter(function (s) { return s.trim(); }).length;
                    replyCountBadge.textContent = filledCount + " / " + maxReplies;
                }
                renderPhonePreview();
            });
            repliesListEl.addEventListener("click", function (e) {
                const rm = e.target.closest("[data-rm-reply]");
                if (!rm) return;
                commentReplies.splice(parseInt(rm.getAttribute("data-rm-reply"), 10), 1);
                renderCommentReplies();
            });
        }
        if (addReplyBtn) {
            addReplyBtn.addEventListener("click", function () {
                if (commentReplies.length >= maxReplies) return;
                commentReplies.push("");
                renderCommentReplies();
            });
        }

        /* ---- Direct Response Sequence ---- */
        const itemsListEl = document.getElementById("wdResponseItemsList");
        const emptyItemsBox = document.getElementById("wdEmptyItemsBox");
        const itemsCountBadge = document.getElementById("wdItemsCountBadge");
        const addMsgBtn = document.getElementById("wdAddMsgBtn");
        const addFirstMsgBtn = document.getElementById("wdAddFirstMsgBtn");
        const formExclusiveNotice = document.getElementById("wdFormExclusiveNotice");

        function hasFormInSequence() {
            return responseItems.some(function (it) { return it.kind === "form"; });
        }

        function renderResponseItems() {
            const hasForm = hasFormInSequence();
            if (itemsCountBadge) itemsCountBadge.textContent = responseItems.length + " / " + maxItems;
            if (addMsgBtn) addMsgBtn.disabled = hasForm || responseItems.length >= maxItems;
            if (formExclusiveNotice) formExclusiveNotice.classList.toggle("d-none", !hasForm);
            if (itemsJsonInput) itemsJsonInput.value = JSON.stringify(responseItems);

            if (!responseItems.length) {
                if (itemsListEl) itemsListEl.innerHTML = "";
                if (emptyItemsBox) emptyItemsBox.classList.remove("d-none");
            } else {
                if (emptyItemsBox) emptyItemsBox.classList.add("d-none");
                if (itemsListEl) {
                    itemsListEl.innerHTML = responseItems.map(function (it, idx) {
                        const meta = KIND_META[it.kind] || KIND_META.text;
                        let summary = "";
                        if (it.kind === "text") {
                            summary = it.text || "";
                        } else if (it.kind === "showcase") {
                            const sc = showcasesData.find(function (s) { return s.id === it.showcase_id; });
                            summary = "ویترین: " + (sc ? sc.name : (it.showcase_name || "#" + it.showcase_id));
                        } else if (it.kind === "form") {
                            const fm = formsData.find(function (f) { return f.id === it.form_id; });
                            summary = "فرم هوشمند: " + (fm ? fm.name : (it.form_name || "#" + it.form_id));
                        } else {
                            summary = (it.media && it.media.name) ? it.media.name : "فایل آپلودشده در فضای ابری";
                        }

                        return (
                            '<div class="wd-msg-item-card" data-midx="' + idx + '">' +
                                '<span class="wd-drag-handle" title="بکشید و جابه‌جا کنید"><i class="bi bi-grip-vertical"></i></span>' +
                                '<span class="wd-msg-item-ico"><i class="bi ' + meta.icon + '"></i></span>' +
                                '<div class="wd-msg-item-body">' +
                                    '<div class="wd-msg-item-title">پیام ' + (idx + 1) + ' — ' + meta.label + '</div>' +
                                    '<div class="wd-msg-item-preview">' + escapeHtml(summary) + '</div>' +
                                '</div>' +
                                '<div class="wd-msg-item-actions">' +
                                    '<button type="button" class="btn btn-wd-ghost btn-sm" data-mact="up" ' + (idx === 0 ? "disabled" : "") + ' title="بالا"><i class="bi bi-arrow-up"></i></button>' +
                                    '<button type="button" class="btn btn-wd-ghost btn-sm" data-mact="down" ' + (idx === responseItems.length - 1 ? "disabled" : "") + ' title="پایین"><i class="bi bi-arrow-down"></i></button>' +
                                    '<button type="button" class="btn btn-wd-ghost btn-sm" data-mact="edit" title="ویرایش"><i class="bi bi-pencil"></i></button>' +
                                    '<button type="button" class="btn btn-wd-danger-ghost btn-sm" data-mact="delete" title="حذف"><i class="bi bi-trash3"></i></button>' +
                                '</div>' +
                            '</div>'
                        );
                    }).join("");
                }
            }
            syncTriggerAndChannelUI();
        }

        if (itemsListEl) {
            itemsListEl.addEventListener("click", function (e) {
                const btn = e.target.closest("[data-mact]");
                const row = e.target.closest("[data-midx]");
                if (!btn || !row) return;
                const idx = parseInt(row.getAttribute("data-midx"), 10);
                const act = btn.getAttribute("data-mact");

                if (act === "edit") {
                    openMsgModal(idx);
                } else if (act === "delete") {
                    responseItems.splice(idx, 1);
                    renderResponseItems();
                } else if (act === "up" && idx > 0) {
                    const tmp = responseItems[idx - 1];
                    responseItems[idx - 1] = responseItems[idx];
                    responseItems[idx] = tmp;
                    renderResponseItems();
                } else if (act === "down" && idx < responseItems.length - 1) {
                    const tmp = responseItems[idx + 1];
                    responseItems[idx + 1] = responseItems[idx];
                    responseItems[idx] = tmp;
                    renderResponseItems();
                }
            });
        }

        /* ---- Live Phone Mockup Preview ---- */
        const phoneBodyEl = document.getElementById("wdPhonePreviewBody");

        function renderPhonePreview() {
            if (!phoneBodyEl) return;
            const target = targetInput ? targetInput.value : "post";
            const channel = channelInput ? channelInput.value : "direct";
            const sampleKw = keywords[0] || "قیمت";

            let html = "";
            if (target === "post") {
                html += '<div class="wd-chat-bubble is-user">💬 کامنت کاربر: «' + escapeHtml(sampleKw) + '»</div>';
            } else if (target === "story") {
                html += '<div class="wd-chat-bubble is-user">🔥 ریپلای استوری: «' + escapeHtml(sampleKw) + '»</div>';
            } else {
                html += '<div class="wd-chat-bubble is-user">' + escapeHtml(sampleKw) + '</div>';
            }

            if (target === "post" && (channel === "comment" || channel === "both")) {
                const sampleReply = (commentReplies.find(function (r) { return r.trim(); }) || "دایرکت براتون ارسال شد 🌹").trim();
                html += '<div class="wd-chat-bubble is-comment"><strong>پاسخ عمومی زیر کامنت:</strong>\n' + escapeHtml(sampleReply) + '</div>';
            }

            if (target !== "post" || channel !== "comment") {
                const isPostDirect = target === "post";
                if (isPostDirect && requireFollowInput && requireFollowInput.checked) {
                    const fTxt = (followPromptInput ? followPromptInput.value : "").trim() || "ابتدا پیج را فالو کنید و سپس روی دکمه زیر بزنید.";
                    const fBtn = (followBtnInput ? followBtnInput.value : "").trim() || "فالو کردم";
                    html += '<div class="wd-chat-bubble is-bot">' + escapeHtml(fTxt) + '<div class="wd-chat-btn-pill">' + escapeHtml(fBtn) + '</div></div>';
                } else if (isPostDirect && responseItems.length > 1) {
                    const oTxt = (openingPromptInput ? openingPromptInput.value : "").trim() || "برای دریافت محتوا روی دکمه زیر بزنید 👇";
                    const oBtn = (openingBtnInput ? openingBtnInput.value : "").trim() || "دریافت محتوا";
                    html += '<div class="wd-chat-bubble is-bot">' + escapeHtml(oTxt) + '<div class="wd-chat-btn-pill">' + escapeHtml(oBtn) + '</div></div>';
                }

                if (!responseItems.length) {
                    html += '<div class="wd-chat-bubble is-bot text-muted">پیام‌های دایرکت پس از افزودن اینجا نمایش داده می‌شوند...</div>';
                } else {
                    responseItems.forEach(function (it) {
                        if (it.kind === "text") {
                            const btnsHtml = (it.buttons || []).map(function (b) {
                                return '<div class="wd-chat-btn-pill">' + escapeHtml(b.title) + '</div>';
                            }).join("");
                            html += '<div class="wd-chat-bubble is-bot">' + escapeHtml(it.text) + btnsHtml + '</div>';
                        } else if (it.kind === "image" && it.media && it.media.url) {
                            html += '<div class="wd-chat-bubble is-bot p-1"><img src="' + escapeHtml(it.media.url) + '" class="wd-chat-img" alt=""></div>';
                        } else if (it.kind === "video") {
                            if (it.media && it.media.url) {
                                html += '<div class="wd-chat-media-bubble">' + buildCustomVideoHtml(it.media.url) + '</div>';
                            } else {
                                html += '<div class="wd-chat-bubble is-bot"><i class="bi bi-camera-video-fill text-danger me-1"></i>پیام ویدیویی</div>';
                            }
                        } else if (it.kind === "audio") {
                            if (it.media && it.media.url) {
                                html += '<div class="wd-chat-media-bubble">' + buildCustomAudioHtml(it.media.url) + '</div>';
                            } else {
                                html += '<div class="wd-chat-bubble is-bot"><i class="bi bi-mic-fill text-info me-1"></i>پیام صوتی</div>';
                            }
                        } else if (it.kind === "file") {
                            html += '<div class="wd-chat-bubble is-bot"><i class="bi bi-file-earmark-pdf-fill text-warning me-1"></i>فایل PDF: ' + escapeHtml((it.media && it.media.name) || "سند PDF") + '</div>';
                        } else if (it.kind === "showcase") {
                            const sc = showcasesData.find(function (s) { return s.id === it.showcase_id; });
                            const scCards = (sc && sc.cards) ? sc.cards : [];
                            if (scCards.length) {
                                const slideKey = "sc_" + it.showcase_id;
                                let sIdx = showcaseSlideState[slideKey] || 0;
                                if (sIdx >= scCards.length || sIdx < 0) sIdx = 0;
                                const card = scCards[sIdx];
                                const btns = (card.buttons || []).map(function (b) {
                                    return '<div class="wd-chat-btn-pill">' + escapeHtml(b.title) + '</div>';
                                }).join("");
                                const dotsHtml = scCards.map(function (_, di) {
                                    return '<span class="wd-mini-sc-dot ' + (di === sIdx ? "is-active" : "") + '" data-sc-dot="' + slideKey + '" data-sc-idx="' + di + '"></span>';
                                }).join("");
                                const navHtml = scCards.length > 1
                                    ? '<div class="wd-mini-sc-nav">' +
                                        '<button type="button" class="wd-mini-sc-arrow" data-sc-nav="' + slideKey + '" data-sc-dir="-1" aria-label="قبلی"><i class="bi bi-chevron-right"></i></button>' +
                                        '<div class="wd-mini-sc-dots">' + dotsHtml + '</div>' +
                                        '<button type="button" class="wd-mini-sc-arrow" data-sc-nav="' + slideKey + '" data-sc-dir="1" aria-label="بعدی"><i class="bi bi-chevron-left"></i></button>' +
                                      '</div>'
                                    : '';
                                html +=
                                    '<div class="wd-ig-carousel-mini">' +
                                        (card.image_url ? '<img src="' + escapeHtml(card.image_url) + '" alt="">' : '') +
                                        '<div class="wd-ig-carousel-mini-body">' +
                                            '<div class="fw-bold text-white small">' + escapeHtml(card.title) + '</div>' +
                                            (card.subtitle ? '<div class="text-muted small">' + escapeHtml(card.subtitle) + '</div>' : '') +
                                            btns +
                                        '</div>' +
                                        navHtml +
                                    '</div>';
                            } else {
                                html += '<div class="wd-chat-bubble is-bot"><i class="bi bi-images me-1"></i>ویترین: ' + escapeHtml(sc ? sc.name : "ویترین اسلایدی") + '</div>';
                            }
                        } else if (it.kind === "form") {
                            const fm = formsData.find(function (f) { return f.id === it.form_id; });
                            const fmName = fm ? fm.name : (it.form_name || "فرم هوشمند");
                            const fmCancel = (fm && fm.cancel_keyword) ? fm.cancel_keyword : "لغو";
                            const fmQuestions = (fm && fm.questions) ? fm.questions : [];
                            html +=
                                '<div class="wd-chat-bubble is-bot">' +
                                    '📋 <strong>' + escapeHtml(fmName) + '</strong>\nلطفاً فقط به سؤالات پاسخ دهید. برای خروج روی دکمه زیر بزنید یا «' + escapeHtml(fmCancel) + '» بفرستید:' +
                                    '<div class="wd-chat-cancel-btn">انصراف از فرم ❌</div>' +
                                '</div>';
                            if (fmQuestions.length) {
                                fmQuestions.forEach(function (q, qIdx) {
                                    let qTxt = "سؤال " + (qIdx + 1) + " از " + fmQuestions.length + ":\n" + q.prompt;
                                    if (q.kind === "choice" && q.options) {
                                        const opts = q.options.split(/\r?\n/).map(function (o) { return o.trim(); }).filter(Boolean);
                                        if (opts.length) qTxt += "\n" + opts.map(function (o, oi) { return (oi + 1) + ". " + o; }).join("\n");
                                    }
                                    html += '<div class="wd-chat-bubble is-bot">' + escapeHtml(qTxt) + '</div>';
                                    html += '<div class="wd-chat-bubble is-user">پاسخ کاربر...</div>';
                                });
                            }
                            if (fm && fm.completion_text) {
                                html += '<div class="wd-chat-bubble is-bot">✅ ' + escapeHtml(fm.completion_text) + '</div>';
                            }
                        }
                    });
                }
            }
            phoneBodyEl.innerHTML = html;
            hydrateCustomPlayers(phoneBodyEl);
        }

        if (phoneBodyEl) {
            phoneBodyEl.addEventListener("click", function (e) {
                const dot = e.target.closest("[data-sc-dot]");
                if (dot) {
                    const key = dot.getAttribute("data-sc-dot");
                    showcaseSlideState[key] = parseInt(dot.getAttribute("data-sc-idx") || "0", 10);
                    renderPhonePreview();
                    return;
                }
                const arrow = e.target.closest("[data-sc-nav]");
                if (!arrow) return;
                const key = arrow.getAttribute("data-sc-nav");
                const dir = parseInt(arrow.getAttribute("data-sc-dir") || "1", 10);
                const scId = parseInt(key.replace("sc_", ""), 10);
                const sc = showcasesData.find(function (s) { return s.id === scId; });
                const total = (sc && sc.cards) ? sc.cards.length : 1;
                const cur = showcaseSlideState[key] || 0;
                showcaseSlideState[key] = (cur + dir + total) % total;
                renderPhonePreview();
            });
        }

        /* ---- 7-Type Message Modal & Voice Recorder ---- */
        const msgModalEl = document.getElementById("wdMsgModal");
        const msgModalTitle = document.getElementById("wdMsgModalTitle");
        const msgModalErr = document.getElementById("wdMsgModalError");
        const kindFormBtn = document.getElementById("wdKindFormBtn");
        const kindFormDisabledHint = document.getElementById("wdKindFormDisabledHint");

        const paneText = document.getElementById("wdPaneText");
        const paneMedia = document.getElementById("wdPaneMedia");
        const paneShowcase = document.getElementById("wdPaneShowcase");
        const paneForm = document.getElementById("wdPaneForm");

        const msgTextInp = document.getElementById("wdMsgText");
        const msgTextCount = document.getElementById("wdMsgTextCount");
        const msgButtonsWrap = document.getElementById("wdMsgButtonsWrap");
        const msgAddBtnRow = document.getElementById("wdMsgAddBtnRow");
        const msgSaveBtn = document.getElementById("wdMsgModalSaveBtn");

        const dropzoneEl = document.getElementById("wdMsgDropzone");
        const fileInput = document.getElementById("wdMsgFileInput");
        const dropIdle = document.getElementById("wdMsgDropIdle");
        const dropTitle = document.getElementById("wdMsgDropTitle");
        const dropSub = document.getElementById("wdMsgDropSub");
        const dropProgress = document.getElementById("wdMsgDropProgress");
        const progressBar = document.getElementById("wdMsgProgressBar");
        const progressPct = document.getElementById("wdMsgProgressPct");
        const dropPreview = document.getElementById("wdMsgDropPreview");
        const mediaVisual = document.getElementById("wdMsgMediaVisual");
        const fileNameEl = document.getElementById("wdMsgFileName");
        const removeMediaBtn = document.getElementById("wdMsgRemoveMediaBtn");

        const showcaseGrid = document.getElementById("wdShowcasePickerGrid");
        const formGrid = document.getElementById("wdFormPickerGrid");

        // Voice Recorder Elements
        const voiceBox = document.getElementById("wdVoiceRecorderBox");
        const voiceTimer = document.getElementById("wdVoiceTimer");
        const voiceStartBtn = document.getElementById("wdVoiceStartBtn");
        const voiceStopBtn = document.getElementById("wdVoiceStopBtn");
        const voiceCancelBtn = document.getElementById("wdVoiceCancelBtn");
        const voiceReviewBox = document.getElementById("wdVoiceReviewBox");
        const voiceAudioEl = document.getElementById("wdVoiceAudioPreview");
        const voiceUploadBtn = document.getElementById("wdVoiceUploadBtn");
        const voiceRetryBtn = document.getElementById("wdVoiceRetryBtn");

        let editingIdx = -1;
        let draftKind = "text";
        let draftButtons = [];
        let draftMedia = null;
        let draftShowcaseId = null;
        let draftFormId = null;
        let isUploading = false;

        // Web Audio Recording State
        let audioCtx = null;
        let mediaStream = null;
        let scriptNode = null;
        let recordedChunks = [];
        let recordedBlob = null;
        let recTimerId = null;
        let recSeconds = 0;

        function stopAudioStreamOnly() {
            if (recTimerId) { clearInterval(recTimerId); recTimerId = null; }
            if (scriptNode) { try { scriptNode.disconnect(); } catch (_) {} scriptNode = null; }
            if (audioCtx) { try { audioCtx.close(); } catch (_) {} audioCtx = null; }
            if (mediaStream) {
                mediaStream.getTracks().forEach(function (t) { t.stop(); });
                mediaStream = null;
            }
        }

        function resetVoiceRecorderUI() {
            stopAudioStreamOnly();
            recordedChunks = [];
            recordedBlob = null;
            recSeconds = 0;
            if (voiceTimer) voiceTimer.textContent = "00:00";
            if (voiceStartBtn) voiceStartBtn.classList.remove("d-none");
            if (voiceStopBtn) voiceStopBtn.classList.add("d-none");
            if (voiceCancelBtn) voiceCancelBtn.classList.add("d-none");
            if (voiceReviewBox) voiceReviewBox.classList.add("d-none");
        }

        function formatSec(s) {
            const m = String(Math.floor(s / 60)).padStart(2, "0");
            const r = String(s % 60).padStart(2, "0");
            return m + ":" + r;
        }

        if (voiceStartBtn) {
            voiceStartBtn.addEventListener("click", function () {
                showModalError("");
                if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
                    showModalError("مرورگر شما از ضبط مستقیم صدا پشتیبانی نمی‌کند؛ لطفاً فایل صوتی آپلود کنید.");
                    return;
                }
                navigator.mediaDevices.getUserMedia({ audio: true })
                    .then(function (stream) {
                        mediaStream = stream;
                        const AudioContextCls = window.AudioContext || window.webkitAudioContext;
                        audioCtx = new AudioContextCls();
                        const source = audioCtx.createMediaStreamSource(stream);
                        scriptNode = audioCtx.createScriptProcessor(4096, 1, 1);
                        recordedChunks = [];
                        scriptNode.onaudioprocess = function (e) {
                            recordedChunks.push(new Float32Array(e.inputBuffer.getChannelData(0)));
                        };
                        source.connect(scriptNode);
                        scriptNode.connect(audioCtx.destination);

                        recSeconds = 0;
                        if (voiceTimer) voiceTimer.textContent = "00:00";
                        recTimerId = setInterval(function () {
                            recSeconds += 1;
                            if (voiceTimer) voiceTimer.textContent = formatSec(recSeconds);
                        }, 1000);

                        voiceStartBtn.classList.add("d-none");
                        if (voiceStopBtn) voiceStopBtn.classList.remove("d-none");
                        if (voiceCancelBtn) voiceCancelBtn.classList.remove("d-none");
                        if (voiceReviewBox) voiceReviewBox.classList.add("d-none");
                    })
                    .catch(function () {
                        showModalError("دسترسی به میکروفون رد شد یا میکروفونی متصل نیست.");
                    });
            });
        }

        if (voiceStopBtn) {
            voiceStopBtn.addEventListener("click", function () {
                const sr = audioCtx ? audioCtx.sampleRate : 44100;
                stopAudioStreamOnly();
                recordedBlob = encodeWavBlob(recordedChunks, sr);
                if (voiceAudioEl) {
                    voiceAudioEl.innerHTML = buildCustomAudioHtml(URL.createObjectURL(recordedBlob));
                    hydrateCustomPlayers(voiceAudioEl);
                }
                if (voiceStopBtn) voiceStopBtn.classList.add("d-none");
                if (voiceCancelBtn) voiceCancelBtn.classList.add("d-none");
                if (voiceReviewBox) voiceReviewBox.classList.remove("d-none");
            });
        }

        if (voiceCancelBtn) voiceCancelBtn.addEventListener("click", resetVoiceRecorderUI);
        if (voiceRetryBtn) voiceRetryBtn.addEventListener("click", resetVoiceRecorderUI);

        if (voiceUploadBtn) {
            voiceUploadBtn.addEventListener("click", function () {
                if (!recordedBlob) return;
                const wavFile = new File([recordedBlob], "voice_" + Date.now() + ".wav", { type: "audio/wav" });
                resetVoiceRecorderUI();
                uploadSingleFile(wavFile);
            });
        }

        function showModalError(msg) {
            if (!msgModalErr) return;
            if (!msg) {
                msgModalErr.classList.add("d-none");
                msgModalErr.textContent = "";
            } else {
                msgModalErr.textContent = msg;
                msgModalErr.classList.remove("d-none");
            }
        }

        function deleteCloudMedia(mediaId) {
            if (!mediaId || !deleteMediaUrlTpl) return;
            const url = deleteMediaUrlTpl.replace("/0/", "/" + mediaId + "/");
            fetch(url, {
                method: "POST",
                headers: { "X-CSRFToken": getCsrfToken() },
            }).catch(function () {});
        }

        function renderModalButtons() {
            if (!msgButtonsWrap) return;
            if (msgAddBtnRow) msgAddBtnRow.disabled = draftButtons.length >= maxButtons;
            if (!draftButtons.length) {
                msgButtonsWrap.innerHTML = '<div class="text-muted small">دکمه‌ای اضافه نشده است.</div>';
                return;
            }
            msgButtonsWrap.innerHTML = draftButtons.map(function (b, idx) {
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
                                '<button type="button" class="btn btn-wd-danger-ghost btn-sm" data-brm="' + idx + '"><i class="bi bi-x-lg"></i></button>' +
                            '</div>' +
                        '</div>' +
                    '</div>'
                );
            }).join("");
        }

        if (msgButtonsWrap) {
            msgButtonsWrap.addEventListener("input", function (e) {
                const row = e.target.closest("[data-bidx]");
                if (!row) return;
                const bidx = parseInt(row.getAttribute("data-bidx"), 10);
                const field = e.target.getAttribute("data-bfield");
                if (!draftButtons[bidx] || !field) return;
                draftButtons[bidx][field] = e.target.value;
                if (field === "url") draftButtons[bidx].has_url = Boolean(e.target.value.trim());
            });
            msgButtonsWrap.addEventListener("click", function (e) {
                const rm = e.target.closest("[data-brm]");
                if (!rm) return;
                draftButtons.splice(parseInt(rm.getAttribute("data-brm"), 10), 1);
                renderModalButtons();
            });
        }
        if (msgAddBtnRow) {
            msgAddBtnRow.addEventListener("click", function () {
                if (draftButtons.length >= maxButtons) return;
                draftButtons.push({ title: "", has_url: false, url: "" });
                renderModalButtons();
            });
        }
        if (msgTextInp) {
            msgTextInp.addEventListener("input", function () {
                if (msgTextCount) msgTextCount.textContent = msgTextInp.value.length + " / 2000";
            });
        }

        function renderAssetPickers() {
            const cid = parseInt(connInput ? connInput.value : "0", 10);
            if (showcaseGrid) {
                const list = showcasesData.filter(function (s) { return !cid || s.connection_id === cid; });
                if (!list.length) {
                    showcaseGrid.innerHTML = '<div class="text-muted small py-3">هنوز ویترینی برای این پیج نساخته‌اید.</div>';
                } else {
                    showcaseGrid.innerHTML = list.map(function (s) {
                        const img = s.cards && s.cards[0] && s.cards[0].image_url;
                        return (
                            '<button type="button" class="wd-asset-card ' + (draftShowcaseId === s.id ? "is-selected" : "") + '" data-pick-sc="' + s.id + '">' +
                                '<span class="wd-asset-thumb">' + (img ? '<img src="' + escapeHtml(img) + '" alt="">' : '<i class="bi bi-images"></i>') + '</span>' +
                                '<div><div class="fw-bold small">' + escapeHtml(s.name) + '</div><div class="text-muted small">' + s.cards_count + ' کارت</div></div>' +
                            '</button>'
                        );
                    }).join("");
                }
            }
            if (formGrid) {
                const list = formsData.filter(function (f) { return !cid || f.connection_id === cid; });
                if (!list.length) {
                    formGrid.innerHTML = '<div class="text-muted small py-3">هنوز فرم هوشمندی برای این پیج نساخته‌اید.</div>';
                } else {
                    formGrid.innerHTML = list.map(function (f) {
                        return (
                            '<button type="button" class="wd-asset-card ' + (draftFormId === f.id ? "is-selected" : "") + '" data-pick-fm="' + f.id + '">' +
                                '<span class="wd-asset-thumb"><i class="bi bi-ui-checks-grid"></i></span>' +
                                '<div><div class="fw-bold small">' + escapeHtml(f.name) + '</div><div class="text-muted small">' + f.questions_count + ' سؤال</div></div>' +
                            '</button>'
                        );
                    }).join("");
                }
            }
        }

        if (showcaseGrid) {
            showcaseGrid.addEventListener("click", function (e) {
                const btn = e.target.closest("[data-pick-sc]");
                if (!btn) return;
                draftShowcaseId = parseInt(btn.getAttribute("data-pick-sc"), 10);
                renderAssetPickers();
            });
        }
        if (formGrid) {
            formGrid.addEventListener("click", function (e) {
                const btn = e.target.closest("[data-pick-fm]");
                if (!btn) return;
                draftFormId = parseInt(btn.getAttribute("data-pick-fm"), 10);
                renderAssetPickers();
            });
        }

        function syncMediaDropzoneUI() {
            const rule = MEDIA_RULES[draftKind];
            if (rule && fileInput) {
                fileInput.setAttribute("accept", rule.accept);
                if (dropTitle) dropTitle.textContent = rule.title;
                if (dropSub) dropSub.textContent = rule.sub;
            }
            if (voiceBox) voiceBox.classList.toggle("d-none", draftKind !== "audio" || Boolean(draftMedia));
            if (dropIdle) dropIdle.classList.toggle("d-none", isUploading || Boolean(draftMedia));
            if (dropProgress) dropProgress.classList.toggle("d-none", !isUploading);
            if (dropPreview) dropPreview.classList.toggle("d-none", isUploading || !draftMedia);

            if (draftMedia && mediaVisual) {
                if (draftKind === "image") {
                    mediaVisual.innerHTML = '<img src="' + escapeHtml(draftMedia.url) + '" alt="">';
                } else if (draftKind === "audio") {
                    mediaVisual.innerHTML = buildCustomAudioHtml(draftMedia.url);
                    hydrateCustomPlayers(mediaVisual);
                } else if (draftKind === "video") {
                    mediaVisual.innerHTML = buildCustomVideoHtml(draftMedia.url);
                    hydrateCustomPlayers(mediaVisual);
                } else {
                    mediaVisual.innerHTML = '<div class="py-3 text-warning"><i class="bi bi-file-earmark-pdf fs-1"></i></div>';
                }
                if (fileNameEl) fileNameEl.textContent = draftMedia.name || "فایل آپلودشده";
            }
        }

        function syncModalKindPanes() {
            document.querySelectorAll("#wdMsgTypeGrid [data-kind]").forEach(function (tile) {
                tile.classList.toggle("is-active", tile.getAttribute("data-kind") === draftKind);
            });
            if (paneText) paneText.classList.toggle("d-none", draftKind !== "text");
            if (paneMedia) paneMedia.classList.toggle("d-none", !MEDIA_RULES[draftKind]);
            if (paneShowcase) paneShowcase.classList.toggle("d-none", draftKind !== "showcase");
            if (paneForm) paneForm.classList.toggle("d-none", draftKind !== "form");

            if (MEDIA_RULES[draftKind]) syncMediaDropzoneUI();
            if (draftKind === "showcase" || draftKind === "form") renderAssetPickers();
        }

        function uploadSingleFile(file) {
            showModalError("");
            const cid = connInput ? String(connInput.value || "").trim() : "";
            const rule = MEDIA_RULES[draftKind];
            if (!cid || !rule) return;
            if (!rule.regex.test(file.name || "")) {
                showModalError("فرمت فایل با نوع انتخاب‌شده مطابقت ندارد.");
                return;
            }
            if (file.size > rule.maxMb * 1024 * 1024) {
                showModalError("حجم فایل نباید بیشتر از " + rule.maxMb + " مگابایت باشد.");
                return;
            }

            isUploading = true;
            if (progressBar) progressBar.style.width = "5%";
            if (progressPct) progressPct.textContent = "۵٪";
            syncMediaDropzoneUI();

            const needsMp3Convert = draftKind === "audio" && /\.mp3$/i.test(file.name || "");
            const prepPromise = needsMp3Convert
                ? convertMp3ToWavFile(file)
                : Promise.resolve(file);

            prepPromise.then(function (readyFile) {
                if (readyFile.size > rule.maxMb * 1024 * 1024) {
                    isUploading = false;
                    syncMediaDropzoneUI();
                    showModalError("حجم فایل پس از تبدیل بیشتر از " + rule.maxMb + " مگابایت شد؛ لطفاً فایل کوتاه‌تری انتخاب کنید.");
                    return;
                }
                const fd = new FormData();
                fd.append("connection_id", cid);
                fd.append("kind", draftKind);
                fd.append("file", readyFile);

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
                    draftMedia = {
                        id: data.media_upload_id,
                        url: data.url,
                        name: data.file_name || file.name,
                        kind: draftKind,
                    };
                    syncMediaDropzoneUI();
                } else {
                    syncMediaDropzoneUI();
                    showModalError(data.message || "آپلود فایل ناموفق بود.");
                }
            };
            xhr.onerror = function () {
                isUploading = false;
                syncMediaDropzoneUI();
                showModalError("خطا در ارتباط با سرور هنگام آپلود.");
            };
                xhr.send(fd);
            }).catch(function (err) {
                isUploading = false;
                syncMediaDropzoneUI();
                showModalError((err && err.message) || "تبدیل فایل صوتی ناموفق بود.");
            });
        }

        if (dropzoneEl && fileInput) {
            dropzoneEl.addEventListener("click", function (e) {
                if (e.target.closest("#wdMsgRemoveMediaBtn")) return;
                if (!isUploading && !draftMedia) fileInput.click();
            });
            dropzoneEl.addEventListener("dragover", function (e) {
                e.preventDefault();
                if (!isUploading && !draftMedia) dropzoneEl.classList.add("is-dragover");
            });
            dropzoneEl.addEventListener("dragleave", function () { dropzoneEl.classList.remove("is-dragover"); });
            dropzoneEl.addEventListener("drop", function (e) {
                e.preventDefault();
                dropzoneEl.classList.remove("is-dragover");
                if (isUploading || draftMedia) return;
                if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0]) {
                    uploadSingleFile(e.dataTransfer.files[0]);
                }
            });
            fileInput.addEventListener("change", function () {
                if (fileInput.files && fileInput.files[0]) uploadSingleFile(fileInput.files[0]);
                fileInput.value = "";
            });
        }

        if (removeMediaBtn) {
            removeMediaBtn.addEventListener("click", function (e) {
                e.stopPropagation();
                if (draftMedia && draftMedia.id) deleteCloudMedia(draftMedia.id);
                draftMedia = null;
                syncMediaDropzoneUI();
            });
        }

        document.querySelectorAll("#wdMsgTypeGrid [data-kind]").forEach(function (tile) {
            tile.addEventListener("click", function () {
                if (tile.disabled) return;
                const nextKind = tile.getAttribute("data-kind");
                if (nextKind === draftKind) return;
                if (isUploading) {
                    showModalError("لطفاً تا پایان آپلود فعلی صبر کنید.");
                    return;
                }
                if (draftMedia && draftMedia.id) {
                    /* handled via modal */
                    deleteCloudMedia(draftMedia.id);
                    draftMedia = null;
                }
                resetVoiceRecorderUI();
                showModalError("");
                draftKind = nextKind;
                syncModalKindPanes();
            });
        });

        function openMsgModal(idx) {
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
            resetVoiceRecorderUI();

            const existing = idx >= 0 ? responseItems[idx] : null;
            const otherItemsCount = responseItems.length - (existing ? 1 : 0);
            const formDisallowed = otherItemsCount > 0;
            if (kindFormBtn) {
                kindFormBtn.disabled = formDisallowed;
                kindFormBtn.classList.toggle("is-disabled", formDisallowed);
            }
            if (kindFormDisabledHint) kindFormDisabledHint.classList.toggle("d-none", !formDisallowed);

            if (msgModalTitle) {
                msgModalTitle.innerHTML = existing
                    ? '<i class="bi bi-pencil-square me-2"></i>ویرایش پیام شماره ' + (idx + 1)
                    : '<i class="bi bi-chat-square-text me-2"></i>افزودن پیام جدید';
            }

            draftKind = existing ? (existing.kind || "text") : "text";
            if (msgTextInp) {
                msgTextInp.value = existing ? (existing.text || "") : "";
                if (msgTextCount) msgTextCount.textContent = msgTextInp.value.length + " / 2000";
            }
            draftButtons = existing ? JSON.parse(JSON.stringify(existing.buttons || [])) : [];
            draftMedia = existing && existing.media ? JSON.parse(JSON.stringify(existing.media)) : null;
            draftShowcaseId = existing ? (existing.showcase_id || null) : null;
            draftFormId = existing ? (existing.form_id || null) : null;
            isUploading = false;

            renderModalButtons();
            syncModalKindPanes();

            if (msgModalEl && window.bootstrap) {
                window.bootstrap.Modal.getOrCreateInstance(msgModalEl).show();
            }
        }

        if (addMsgBtn) addMsgBtn.addEventListener("click", function () { openMsgModal(-1); });
        if (addFirstMsgBtn) addFirstMsgBtn.addEventListener("click", function () { openMsgModal(-1); });

        if (msgModalEl) {
            msgModalEl.addEventListener("hidden.bs.modal", resetVoiceRecorderUI);
        }

        if (msgSaveBtn) {
            msgSaveBtn.addEventListener("click", function () {
                if (isUploading) {
                    showModalError("لطفاً تا پایان آپلود فایل صبر کنید.");
                    return;
                }
                let item = { kind: draftKind, text: "", buttons: [], media_upload_id: null, media: null, showcase_id: null, form_id: null };

                if (draftKind === "text") {
                    const t = (msgTextInp ? msgTextInp.value : "").trim();
                    if (!t) { showModalError("متن پیام نمی‌تواند خالی باشد."); return; }
                    const cleanBtns = [];
                    for (let i = 0; i < draftButtons.length; i++) {
                        const bt = (draftButtons[i].title || "").trim();
                        const bu = (draftButtons[i].url || "").trim();
                        if (!bt) { showModalError("عنوان دکمه شماره " + (i + 1) + " خالی است."); return; }
                        if (bu && !/^https?:\/\//i.test(bu)) { showModalError("لینک دکمه باید با http:// یا https:// شروع شود."); return; }
                        cleanBtns.push({ title: bt.slice(0, 20), has_url: Boolean(bu), url: bu });
                    }
                    item.text = t;
                    item.buttons = cleanBtns;
                } else if (draftKind === "showcase") {
                    if (!draftShowcaseId) { showModalError("لطفاً یک ویترین انتخاب کنید."); return; }
                    const sc = showcasesData.find(function (s) { return s.id === draftShowcaseId; });
                    item.showcase_id = draftShowcaseId;
                    item.showcase_name = sc ? sc.name : "";
                } else if (draftKind === "form") {
                    if (!draftFormId) { showModalError("لطفاً یک فرم هوشمند انتخاب کنید."); return; }
                    const fm = formsData.find(function (f) { return f.id === draftFormId; });
                    item.form_id = draftFormId;
                    item.form_name = fm ? fm.name : "";
                } else {
                    if (!draftMedia || !draftMedia.id) { showModalError("لطفاً ابتدا فایل مورد نظر را آپلود کنید."); return; }
                    item.media_upload_id = draftMedia.id;
                    item.media = draftMedia;
                }

                if (editingIdx >= 0) responseItems[editingIdx] = item;
                else responseItems.push(item);

                renderResponseItems();
                if (msgModalEl && window.bootstrap) {
                    const inst = window.bootstrap.Modal.getInstance(msgModalEl);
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
            const isAnyMatch = matchTypeSelect && matchTypeSelect.value === "any";
            if (!isAnyMatch && !keywords.length) {
                e.preventDefault();
                window.wdToast("حداقل یک کلیدواژه فعال‌ساز اضافه کنید.");
                return;
            }
            const curTarget = targetInput ? targetInput.value : "post";
            const curChannel = channelInput ? channelInput.value : "direct";
            if (curTarget === "post" && (curChannel === "comment" || curChannel === "both")) {
                const validReplies = commentReplies.filter(function (s) { return s.trim(); });
                if (validReplies.length < minReplies) {
                    e.preventDefault();
                    window.wdToast("برای جلوگیری از اسپم در اینستاگرام، باید حداقل " + minReplies + " متن پاسخ کامنت پر کنید.");
                    return;
                }
                const normSet = new Set(
                    validReplies.map(function (s) {
                        return s.replace(/ي/g, "ی").replace(/ك/g, "ک").replace(/\s+/g, " ").trim().toLowerCase();
                    })
                );
                if (normSet.size < validReplies.length) {
                    e.preventDefault();
                    window.wdToast("متن‌های پاسخ کامنت نباید تکراری باشند؛ تمام پیام‌های ضداسپم باید با هم متفاوت باشند.");
                    return;
                }
            }
            if (itemsJsonInput) itemsJsonInput.value = JSON.stringify(responseItems);
        });

        bindPointerReorder(itemsListEl, ".wd-msg-item-card", function () { return responseItems; }, renderResponseItems);
        syncPageUI();
        renderKeywords();
        renderCommentReplies();
        renderResponseItems();
    }

    document.addEventListener("DOMContentLoaded", function () {
        initListPage();
        initStudio();
    });
})();
