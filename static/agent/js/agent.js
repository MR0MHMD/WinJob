(function () {
    const root = document.getElementById('waDashboardRoot') || document.getElementById('waDetailRoot');

    // ---------------- Helper: Toast ----------------
    function notify(msg, type) {
        if (typeof window.showToast === 'function') window.showToast(msg, type || 'info');
        else if (typeof window.showNotificationModal === 'function') window.showNotificationModal('وین ایجنت', msg, type || 'info');
        else alert(msg);
    }

    function escapeHtml(str) {
        return String(str || '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
    }

    function fmtTime(sec) {
        if (!sec || !isFinite(sec)) return '00:00';
        const m = Math.floor(sec / 60);
        const s = Math.floor(sec % 60);
        return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
    }

    // ---------------- Custom Audio & Video Player ----------------
    function mountCustomPlayer(container, type, src) {
        const isVideo = type === 'video';
        const speeds = [1, 1.25, 1.5, 2];
        let speedIdx = 0;

        container.innerHTML = `
            <div class="wa-player-box">
                ${isVideo
                    ? `<video class="wa-player-video-el" src="${src}" preload="metadata" playsinline></video>`
                    : `<audio src="${src}" preload="metadata"></audio>`
                }
                <div class="wa-player-controls">
                    <button type="button" class="wa-player-play" title="پخش / توقف"><i class="bi bi-play-fill"></i></button>
                    <div class="wa-player-track">
                        <input type="range" class="wa-player-range" min="0" max="100" value="0" step="0.1">
                        <div class="wa-player-times">
                            <span class="js-cur">00:00</span>
                            <span class="js-dur">00:00</span>
                        </div>
                    </div>
                    <button type="button" class="wa-player-speed" title="سرعت پخش">1x</button>
                    ${isVideo ? `<button type="button" class="wa-player-fs" title="تمام‌صفحه"><i class="bi bi-arrows-fullscreen"></i></button>` : ''}
                </div>
            </div>
        `;

        const media = container.querySelector(isVideo ? 'video' : 'audio');
        const playBtn = container.querySelector('.wa-player-play');
        const range = container.querySelector('.wa-player-range');
        const curEl = container.querySelector('.js-cur');
        const durEl = container.querySelector('.js-dur');
        const speedBtn = container.querySelector('.wa-player-speed');
        const fsBtn = container.querySelector('.wa-player-fs');

        playBtn.addEventListener('click', () => {
            if (media.paused) media.play().catch(() => {});
            else media.pause();
        });
        media.addEventListener('play', () => { playBtn.innerHTML = '<i class="bi bi-pause-fill"></i>'; });
        media.addEventListener('pause', () => { playBtn.innerHTML = '<i class="bi bi-play-fill"></i>'; });
        media.addEventListener('loadedmetadata', () => { durEl.textContent = fmtTime(media.duration); });
        media.addEventListener('timeupdate', () => {
            curEl.textContent = fmtTime(media.currentTime);
            if (media.duration) range.value = (media.currentTime / media.duration) * 100;
        });
        range.addEventListener('input', () => {
            if (media.duration) media.currentTime = (Number(range.value) / 100) * media.duration;
        });
        speedBtn.addEventListener('click', () => {
            speedIdx = (speedIdx + 1) % speeds.length;
            media.playbackRate = speeds[speedIdx];
            speedBtn.textContent = speeds[speedIdx] + 'x';
        });
        if (fsBtn && media.requestFullscreen) {
            fsBtn.addEventListener('click', () => media.requestFullscreen());
        }
    }

    // Mount inline players on Detail Page
    document.querySelectorAll('.wa-custom-player[data-src]').forEach((el) => {
        mountCustomPlayer(el, el.dataset.playerType, el.dataset.src);
    });

    // ---------------- Live Users Search (Users Page) ----------------
    const userSearch = document.getElementById('waUserSearch');
    if (userSearch) {
        userSearch.addEventListener('input', () => {
            const q = userSearch.value.trim().toLowerCase();
            document.querySelectorAll('.js-user-row').forEach((row) => {
                const hay = (row.dataset.search || '').toLowerCase();
                row.style.display = (!q || hay.includes(q)) ? '' : 'none';
            });
        });
    }

    if (!root) return;

    const apiUrl = root.dataset.apiUrl || '';
    const exportUrl = root.dataset.exportUrl || '';
    const reviewUrl = root.dataset.reviewUrl || '';
    const deleteUrl = root.dataset.deleteUrl || '';
    const mediaUrl = root.dataset.mediaUrl || '';
    const backUrl = root.dataset.backUrl || '';
    const canManage = root.dataset.canManage === '1';
    const csrfToken = root.dataset.csrf || '';

    const STATUS_MAP = {
        new: { label: 'در انتظار بررسی', cls: 'is-new', icon: 'bi-hourglass-split' },
        approved: { label: 'برگزیده سریال', cls: 'is-approved', icon: 'bi-check-circle-fill' },
        rejected: { label: 'آرشیو شده', cls: 'is-rejected', icon: 'bi-archive-fill' },
    };

    function statusButtonsHtml(tracking, status) {
        if (!canManage) return '';
        if (status === 'new') {
            return `
                <button type="button" class="wa-act-btn is-approve js-review-btn" data-tracking="${escapeHtml(tracking)}" data-status="approved">
                    <i class="bi bi-check-circle"></i> برگزیده سریال
                </button>
                <button type="button" class="wa-act-btn is-archive js-review-btn" data-tracking="${escapeHtml(tracking)}" data-status="rejected">
                    <i class="bi bi-archive"></i> آرشیو
                </button>
            `;
        }
        return `
            <button type="button" class="wa-act-btn is-reconsider js-review-btn" data-tracking="${escapeHtml(tracking)}" data-status="new">
                <i class="bi bi-arrow-counterclockwise"></i> تجدید نظر در وضعیت
            </button>
        `;
    }

    // ---------------- Charts (Dashboard) ----------------
    const trendCanvas = document.getElementById('waTrendChart');
    if (trendCanvas && typeof window.Chart !== 'undefined') {
        const allSeries = JSON.parse(trendCanvas.dataset.series || '{}');
        let trendChart = null;
        function renderTrend(rangeKey) {
            const s = allSeries[rangeKey] || { labels: [], total: [], approved: [] };
            if (trendChart) trendChart.destroy();
            trendChart = new Chart(trendCanvas.getContext('2d'), {
                type: 'line',
                data: {
                    labels: s.labels,
                    datasets: [
                        {
                            label: 'کل خاطرات',
                            data: s.total,
                            borderColor: '#22d3ee',
                            backgroundColor: 'rgba(6, 182, 212, 0.16)',
                            fill: true,
                            tension: 0.35,
                            pointRadius: 3,
                        },
                        {
                            label: 'برگزیده سریال',
                            data: s.approved,
                            borderColor: '#34d399',
                            backgroundColor: 'rgba(16, 211, 150, 0.12)',
                            fill: true,
                            tension: 0.35,
                            pointRadius: 3,
                        },
                    ],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: { legend: { labels: { color: '#cbd5e1', font: { size: 11 } } } },
                    scales: {
                        x: { ticks: { color: '#94a3b8' }, grid: { color: 'rgba(255,255,255,0.05)' } },
                        y: { beginAtZero: true, ticks: { color: '#94a3b8', precision: 0 }, grid: { color: 'rgba(255,255,255,0.06)' } },
                    },
                },
            });
        }
        renderTrend('7d');
        document.querySelectorAll('#waChartRangeTabs .wa-range-btn').forEach((btn) => {
            btn.addEventListener('click', () => {
                document.querySelectorAll('#waChartRangeTabs .wa-range-btn').forEach((b) => b.classList.remove('is-active'));
                btn.classList.add('is-active');
                renderTrend(btn.dataset.range);
            });
        });
    }

    const donutCanvas = document.getElementById('waMediaDonutChart');
    if (donutCanvas && typeof window.Chart !== 'undefined') {
        const vals = JSON.parse(donutCanvas.dataset.values || '[0,0,0,0]');
        new Chart(donutCanvas.getContext('2d'), {
            type: 'doughnut',
            data: {
                labels: ['متن', 'صوت/ویس', 'تصویر', 'ویدیو'],
                datasets: [{ data: vals, backgroundColor: ['#22d3ee', '#fbbf24', '#34d399', '#f43f5e'], borderWidth: 0 }],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                cutout: '66%',
                plugins: { legend: { display: false } },
            },
        });
    }

    // ---------------- Live AJAX Filters + Card/Table View Switcher ----------------
    let currentView = localStorage.getItem('winagent_view_mode') || 'cards';
    let lastMemories = null;
    const container = document.getElementById('waMemoriesContainer');
    const loadingEl = document.getElementById('waAjaxLoading');

    function renderMemories(memories) {
        if (!container) return;
        const shownEl = document.getElementById('shownCount');
        if (shownEl) shownEl.textContent = memories.length;

        if (!memories.length) {
            container.innerHTML = `<div class="wa-empty"><i class="bi bi-inbox"></i><h4>خاطره‌ای با این فیلتر پیدا نشد</h4><p>فیلترها را تغییر دهید یا منتظر ثبت خاطرات جدید بمانید.</p></div>`;
            return;
        }

        if (currentView === 'table') {
            const rows = memories.map((m) => `
                <tr class="wa-memory-col" data-tracking="${escapeHtml(m.tracking_code)}">
                    <td><a href="${escapeHtml(m.detail_url)}" class="wa-code text-decoration-none">${escapeHtml(m.tracking_code)}</a></td>
                    <td><strong class="text-white">${escapeHtml(m.full_name)}</strong><div class="small text-white-50" dir="ltr">${escapeHtml(m.phone)}</div>${m.province ? `<div class="small text-info"><i class="bi bi-geo-alt-fill"></i> ${escapeHtml(m.province)}${m.city && m.city !== m.province ? "، " + escapeHtml(m.city) : ""}</div>` : ""}</td>
                    <td><span class="wa-badge ${escapeHtml(m.media_badge)}"><i class="bi ${escapeHtml(m.media_icon)}"></i> ${escapeHtml(m.media_label)}</span></td>
                    <td>${m.ai_score ? `<span class="wa-score ${escapeHtml(m.score_tier)}"><i class="bi bi-star-fill"></i> ${m.ai_score}/10</span>` : '—'}</td>
                    <td style="max-width:260px;"><div class="text-truncate">${escapeHtml(m.ai_summary || m.text_or_caption || '—')}</div></td>
                    <td><span class="wa-review-pill ${escapeHtml(m.status_badge)} js-status-pill"><i class="bi ${escapeHtml(m.status_icon)}"></i> ${escapeHtml(m.status_label)}</span></td>
                    <td class="wa-date">${escapeHtml(m.created_jalali)}</td>
                    <td>
                        <div class="d-flex flex-wrap gap-1 js-actions-bar" data-tracking="${escapeHtml(m.tracking_code)}" data-status="${escapeHtml(m.review_status)}">
                            <a href="${escapeHtml(m.detail_url)}" class="wa-act-btn is-detail" title="جزئیات"><i class="bi bi-eye-fill"></i></a>
                            ${m.file_id ? `<button type="button" class="wa-act-btn is-play js-open-media" data-file-id="${escapeHtml(m.file_id)}" data-media-type="${escapeHtml(m.media_type)}" data-tracking="${escapeHtml(m.tracking_code)}" data-title="${escapeHtml(m.tracking_code)} - ${escapeHtml(m.full_name)}"><i class="bi bi-play-circle-fill"></i></button>` : ''}
                            <span class="js-status-btns d-inline-flex gap-1">${statusButtonsHtml(m.tracking_code, m.review_status)}</span>
                            ${canManage ? `<button type="button" class="wa-act-btn is-delete js-delete-btn" data-tracking="${escapeHtml(m.tracking_code)}" title="حذف"><i class="bi bi-trash3"></i></button>` : ''}
                        </div>
                    </td>
                </tr>
            `).join('');
            container.innerHTML = `<div class="wa-table-card"><div class="table-responsive"><table class="wa-table"><thead><tr><th>کد پیگیری</th><th>فرستنده</th><th>قالب</th><th>امتیاز AI</th><th>خلاصه / متن</th><th>وضعیت</th><th>تاریخ</th><th>عملیات</th></tr></thead><tbody>${rows}</tbody></table></div></div>`;
            return;
        }

        const cards = memories.map((m) => `
            <div class="col-12 col-xl-6 wa-memory-col" data-tracking="${escapeHtml(m.tracking_code)}">
                <article class="wa-memory-card is-status-${escapeHtml(m.review_status)}">
                    <div class="wa-mem-top">
                        <div class="d-flex flex-wrap align-items-center gap-2">
                            <a href="${escapeHtml(m.detail_url)}" class="wa-code text-decoration-none">${escapeHtml(m.tracking_code)}</a>
                            <span class="wa-badge ${escapeHtml(m.media_badge)}"><i class="bi ${escapeHtml(m.media_icon)}"></i> ${escapeHtml(m.media_label)}${m.size_mb ? ` (${m.size_mb} MB)` : ''}</span>
                            ${m.ai_score ? `<span class="wa-score ${escapeHtml(m.score_tier)}"><i class="bi bi-star-fill"></i> ${m.ai_score}/10</span>` : ''}
                            ${m.ai_category ? `<span class="wa-cat">${escapeHtml(m.ai_category)}</span>` : ''}
                        </div>
                        <span class="wa-review-pill ${escapeHtml(m.status_badge)} js-status-pill"><i class="bi ${escapeHtml(m.status_icon)}"></i> ${escapeHtml(m.status_label)}</span>
                    </div>
                    <div class="wa-sender-row">
                        <span><i class="bi bi-person-fill"></i> <strong>${escapeHtml(m.full_name)}</strong></span>
                        <span dir="ltr"><i class="bi bi-telephone-fill"></i> ${escapeHtml(m.phone)}</span>${m.province ? `<span class="text-info"><i class="bi bi-geo-alt-fill"></i> ${escapeHtml(m.province)}${m.city && m.city !== m.province ? "، " + escapeHtml(m.city) : ""}</span>` : ""}
                        <span class="wa-date"><i class="bi bi-clock"></i> ${escapeHtml(m.created_jalali)}</span>
                    </div>
                    ${m.ai_summary ? `<div class="wa-ai-summary"><i class="bi bi-stars text-info"></i><span><strong>خلاصه AI:</strong> ${escapeHtml(m.ai_summary)}</span></div>` : ''}
                    ${m.text_or_caption ? `<div class="wa-mem-text">${escapeHtml(m.text_or_caption.slice(0, 240))}${m.text_or_caption.length > 240 ? '...' : ''}</div>` : ''}
                    <div class="wa-mem-actions js-actions-bar" data-tracking="${escapeHtml(m.tracking_code)}" data-status="${escapeHtml(m.review_status)}">
                        <a href="${escapeHtml(m.detail_url)}" class="wa-act-btn is-detail"><i class="bi bi-eye-fill"></i> جزئیات کامل</a>
                        ${m.file_id ? `<button type="button" class="wa-act-btn is-play js-open-media" data-file-id="${escapeHtml(m.file_id)}" data-media-type="${escapeHtml(m.media_type)}" data-tracking="${escapeHtml(m.tracking_code)}" data-title="${escapeHtml(m.tracking_code)} - ${escapeHtml(m.full_name)}"><i class="bi bi-play-circle-fill"></i> پخش</button>` : ''}
                        <span class="js-status-btns d-inline-flex flex-wrap gap-1">${statusButtonsHtml(m.tracking_code, m.review_status)}</span>
                        ${canManage ? `<button type="button" class="wa-act-btn is-delete ms-auto js-delete-btn" data-tracking="${escapeHtml(m.tracking_code)}"><i class="bi bi-trash3"></i> حذف</button>` : ''}
                    </div>
                </article>
            </div>
        `).join('');
        container.innerHTML = `<div class="row g-3" id="waCardsView">${cards}</div>`;
    }

    async function fetchFilteredMemories(forceRefresh = false) {
        if (!apiUrl) return;
        const params = new URLSearchParams();
        const q = (document.getElementById('waFilterQ')?.value || '').trim();
        const st = document.getElementById('waFilterStatus')?.value || 'all';
        const mt = document.getElementById('waFilterMedia')?.value || 'all';
        const cat = document.getElementById('waFilterCategory')?.value || 'all';
        const prov = document.getElementById('waFilterProvince')?.value || 'all';
        const sc = document.getElementById('waFilterScore')?.value || '';
        const sort = document.getElementById('waFilterSort')?.value || 'newest';
        const cid = document.getElementById('waFilterChatId')?.value || '';
        if (q) params.set('q', q);
        if (st && st !== 'all') params.set('status', st);
        if (mt && mt !== 'all') params.set('media_type', mt);
        if (cat && cat !== 'all') params.set('category', cat);
        if (prov && prov !== 'all') params.set('province', prov);
        if (sc) params.set('min_score', sc);
        if (sort && sort !== 'newest') params.set('sort', sort);
        if (cid) params.set('chat_id', cid);
        const expBtn = document.getElementById('waExportExcelBtn');
        if (expBtn && exportUrl) expBtn.href = params.toString() ? `${exportUrl}?${params.toString()}` : exportUrl;

        // بروزرسانی شمارنده و چیپ‌های فیلتر فعال
        const chips = [];
        if (st && st !== 'all') chips.push('وضعیت: ' + (STATUS_MAP[st]?.label || st));
        if (mt && mt !== 'all') chips.push('قالب: ' + mt);
        if (cat && cat !== 'all') chips.push('دسته: ' + cat);
        if (prov && prov !== 'all') chips.push('استان: ' + prov);
        if (sc) chips.push('امتیاز: ' + sc + '+');
        if (sort === 'score_desc') chips.push('مرتب‌سازی: بالاترین امتیاز AI');
        if (cid) chips.push('کاربر خاص');
        const cntEl = document.getElementById('waActiveFilterCount');
        const chipsEl = document.getElementById('waActiveChips');
        if (cntEl) {
            cntEl.textContent = chips.length;
            cntEl.style.display = chips.length ? 'inline-block' : 'none';
        }
        if (chipsEl) {
            chipsEl.innerHTML = chips.map((c) => `<span class="wa-chip-tag"><i class="bi bi-funnel"></i> ${escapeHtml(c)}</span>`).join('');
            chipsEl.style.display = chips.length ? 'flex' : 'none';
        }
        if (forceRefresh) params.set('refresh', '1');

        if (loadingEl) loadingEl.style.display = 'inline-flex';
        try {
            const resp = await fetch(`${apiUrl}?${params.toString()}`);
            const data = await resp.json();
            if (!resp.ok || !data.ok) throw new Error(data.error || 'خطا در دریافت داده‌ها');
            lastMemories = data.memories || [];
            renderMemories(lastMemories);
            if (data.stats) {
                const map = {
                    kpiTotalMemories: data.stats.total_memories,
                    kpiNewCount: data.stats.new_count,
                    kpiRegisteredUsers: data.stats.registered_users,
                    kpiAvgScore: data.stats.avg_ai_score,
                    kpiApproved: data.stats.approved_count,
                    kpiRejected: data.stats.rejected_count,
                };
                Object.entries(map).forEach(([id, val]) => {
                    const el = document.getElementById(id);
                    if (el) el.textContent = val;
                });
            }
            const syncEl = document.getElementById('waSyncTime');
            if (syncEl && data.generated_at) syncEl.textContent = `• آخرین همگام‌سازی: ${data.generated_at}`;
        } catch (err) {
            notify(err.message || 'خطا در بروزرسانی فیلترها', 'error');
        } finally {
            if (loadingEl) loadingEl.style.display = 'none';
        }
    }

    // Bind live AJAX filter inputs
    if (apiUrl) {
        let debounceTimer = null;
        const qInput = document.getElementById('waFilterQ');
        if (qInput) {
            qInput.addEventListener('input', () => {
                clearTimeout(debounceTimer);
                debounceTimer = setTimeout(() => fetchFilteredMemories(false), 320);
            });
        }
        const filterModalEl = document.getElementById('waFilterModal');
        const filterModal = filterModalEl && window.bootstrap ? new bootstrap.Modal(filterModalEl) : null;
        const applyFiltersBtn = document.getElementById('waApplyFiltersBtn');
        if (applyFiltersBtn) {
            applyFiltersBtn.addEventListener('click', async () => {
                const orig = applyFiltersBtn.innerHTML;
                applyFiltersBtn.disabled = true;
                applyFiltersBtn.innerHTML = '<span class="spinner-border spinner-border-sm"></span> در حال اعمال...';
                await fetchFilteredMemories(false);
                applyFiltersBtn.disabled = false;
                applyFiltersBtn.innerHTML = orig;
                if (filterModal) filterModal.hide();
            });
        }

        function resetAllFilters() {
            if (qInput) qInput.value = '';
            ['waFilterStatus', 'waFilterMedia', 'waFilterCategory', 'waFilterProvince'].forEach((id) => {
                const el = document.getElementById(id);
                if (el) el.value = 'all';
            });
            const scEl = document.getElementById('waFilterScore');
            if (scEl) scEl.value = '';
            const sortEl = document.getElementById('waFilterSort');
            if (sortEl) sortEl.value = 'newest';
            const cidEl = document.getElementById('waFilterChatId');
            if (cidEl) cidEl.value = '';
            fetchFilteredMemories(false);
        }

        const clearBtn = document.getElementById('waClearFiltersBtn');
        if (clearBtn) clearBtn.addEventListener('click', resetAllFilters);
        const modalResetBtn = document.getElementById('waModalResetFiltersBtn');
        if (modalResetBtn) {
            modalResetBtn.addEventListener('click', () => {
                resetAllFilters();
                if (filterModal) filterModal.hide();
            });
        }

        const refreshBtn = document.getElementById('waForceRefreshBtn');
        if (refreshBtn) {
            refreshBtn.addEventListener('click', async () => {
                const orig = refreshBtn.innerHTML;
                refreshBtn.disabled = true;
                refreshBtn.innerHTML = '<span class="spinner-border spinner-border-sm"></span> در حال انجام عملیات...';
                await fetchFilteredMemories(true);
                refreshBtn.disabled = false;
                refreshBtn.innerHTML = orig;
                notify('داده‌ها به‌صورت زنده از سرور بروزرسانی شد.', 'success');
            });
        }

        // View Switcher (Cards <-> Table)
        const switchBtns = document.querySelectorAll('#waViewSwitch .wa-view-btn');
        switchBtns.forEach((btn) => {
            if (btn.dataset.view === currentView) btn.classList.add('is-active');
            else btn.classList.remove('is-active');
            btn.addEventListener('click', () => {
                currentView = btn.dataset.view;
                localStorage.setItem('winagent_view_mode', currentView);
                switchBtns.forEach((b) => b.classList.toggle('is-active', b.dataset.view === currentView));
                if (lastMemories !== null) renderMemories(lastMemories);
                else fetchFilteredMemories(false);
            });
        });
        if (currentView === 'table') fetchFilteredMemories(false);
    }

    // ---------------- Event Delegation for Review / Reconsider / Delete / Media Modal ----------------
    const delModalEl = document.getElementById('waDeleteModal');
    const delCodeEl = document.getElementById('waDelCode');
    const confirmDelBtn = document.getElementById('waConfirmDeleteBtn');
    const delModal = delModalEl && window.bootstrap ? new bootstrap.Modal(delModalEl) : null;
    let pendingDeleteTracking = null;
    let redirectAfterDelete = false;

    const mediaModalEl = document.getElementById('waMediaModal');
    const mediaTitleEl = document.getElementById('waMediaTitle');
    const mediaBodyEl = document.getElementById('waMediaBody');
    const mediaModal = mediaModalEl && window.bootstrap ? new bootstrap.Modal(mediaModalEl) : null;
    if (mediaModalEl) {
        mediaModalEl.addEventListener('hidden.bs.modal', () => {
            if (mediaBodyEl) mediaBodyEl.innerHTML = '';
        });
    }

    document.addEventListener('click', async (ev) => {
        // 1) Review / Reconsider button
        const revBtn = ev.target.closest('.js-review-btn');
        if (revBtn) {
            const tracking = revBtn.dataset.tracking;
            const status = revBtn.dataset.status;
            const origHtml = revBtn.innerHTML;
            const bar = revBtn.closest('.js-actions-bar');
            const allBtnsInBar = bar ? bar.querySelectorAll('button') : [revBtn];

            allBtnsInBar.forEach((b) => { b.disabled = true; });
            revBtn.innerHTML = '<span class="spinner-border spinner-border-sm"></span> در حال انجام عملیات...';

            try {
                const resp = await fetch(reviewUrl, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken },
                    body: JSON.stringify({ tracking_code: tracking, review_status: status }),
                });
                const data = await resp.json();
                if (!resp.ok || !data.ok) throw new Error(data.error || 'خطا در بروزرسانی وضعیت');

                const meta = STATUS_MAP[status] || STATUS_MAP.new;
                const holder = revBtn.closest('.wa-memory-col') || document;
                const card = holder.querySelector ? holder.querySelector('.wa-memory-card') : null;
                const pill = holder.querySelector ? holder.querySelector('.js-status-pill') : document.getElementById('detailStatusPill');
                const statusBtnsWrap = bar ? bar.querySelector('.js-status-btns') : null;

                if (card) {
                    card.classList.remove('is-status-new', 'is-status-approved', 'is-status-rejected');
                    card.classList.add('is-status-' + status);
                }
                if (pill) {
                    pill.className = 'wa-review-pill js-status-pill ' + meta.cls;
                    pill.innerHTML = `<i class="bi ${meta.icon}"></i> ${meta.label}`;
                }
                if (statusBtnsWrap) {
                    statusBtnsWrap.innerHTML = statusButtonsHtml(tracking, status);
                }
                if (lastMemories) {
                    const item = lastMemories.find((x) => x.tracking_code === tracking);
                    if (item) {
                        item.review_status = status;
                        item.status_label = meta.label;
                        item.status_badge = meta.cls;
                        item.status_icon = meta.icon;
                    }
                }
                notify(`وضعیت خاطره ${tracking} به «${meta.label}» تغییر کرد.`, 'success');
            } catch (err) {
                revBtn.innerHTML = origHtml;
                notify(err.message || 'خطا در ارتباط با سرور', 'error');
            } finally {
                if (bar) bar.querySelectorAll('button').forEach((b) => { b.disabled = false; });
            }
            return;
        }

        // 2) Delete button (opens confirm modal)
        const delBtn = ev.target.closest('.js-delete-btn');
        if (delBtn) {
            pendingDeleteTracking = delBtn.dataset.tracking;
            redirectAfterDelete = delBtn.dataset.redirectAfter === '1';
            if (delCodeEl) delCodeEl.textContent = pendingDeleteTracking;
            if (delModal) delModal.show();
            return;
        }

        // 3) Open custom media player modal
        const playBtn = ev.target.closest('.js-open-media');
        if (playBtn) {
            const fileId = playBtn.dataset.fileId;
            const type = playBtn.dataset.mediaType;
            const tracking = playBtn.dataset.tracking || '';
            const title = playBtn.dataset.title || 'پخش فایل';
            const src = `${mediaUrl}?file_id=${encodeURIComponent(fileId)}&media_type=${encodeURIComponent(type)}&tracking=${encodeURIComponent(tracking)}`;
            const dlSrc = `${src}&download=1`;

            if (mediaTitleEl) mediaTitleEl.textContent = title;
            if (mediaBodyEl) {
                if (type === 'photo') {
                    mediaBodyEl.innerHTML = `<div class="text-center"><img src="${src}" class="img-fluid rounded-4" style="max-height:68vh;" alt="تصویر"></div><div class="mt-3 text-start"><a href="${dlSrc}" class="wa-btn is-sm"><i class="bi bi-download"></i> دانلود تصویر</a></div>`;
                } else {
                    mediaBodyEl.innerHTML = `<div id="waModalPlayerMount"></div><div class="mt-3 text-start"><a href="${dlSrc}" class="wa-btn is-sm"><i class="bi bi-download"></i> دانلود فایل اصلی</a></div>`;
                    mountCustomPlayer(document.getElementById('waModalPlayerMount'), type, src);
                }
            }
            if (mediaModal) mediaModal.show();
        }
    });

    if (confirmDelBtn) {
        confirmDelBtn.addEventListener('click', async () => {
            if (!pendingDeleteTracking) return;
            const orig = confirmDelBtn.innerHTML;
            confirmDelBtn.disabled = true;
            confirmDelBtn.innerHTML = '<span class="spinner-border spinner-border-sm"></span> در حال انجام عملیات...';
            try {
                const resp = await fetch(deleteUrl, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken },
                    body: JSON.stringify({ tracking_code: pendingDeleteTracking }),
                });
                const data = await resp.json();
                if (!resp.ok || !data.ok) throw new Error(data.error || 'حذف انجام نشد');

                if (redirectAfterDelete && backUrl) {
                    window.location.href = backUrl;
                    return;
                }
                const col = document.querySelector(`.wa-memory-col[data-tracking="${pendingDeleteTracking}"]`);
                if (col) col.remove();
                if (lastMemories) lastMemories = lastMemories.filter((x) => x.tracking_code !== pendingDeleteTracking);
                const shown = document.getElementById('shownCount');
                if (shown) shown.textContent = document.querySelectorAll('.wa-memory-col').length;
                if (delModal) delModal.hide();
                notify(`خاطره ${pendingDeleteTracking} با موفقیت حذف شد.`, 'success');
            } catch (err) {
                notify(err.message || 'خطا در حذف رکورد', 'error');
            } finally {
                confirmDelBtn.disabled = false;
                confirmDelBtn.innerHTML = orig;
                pendingDeleteTracking = null;
            }
        });
    }
})();
