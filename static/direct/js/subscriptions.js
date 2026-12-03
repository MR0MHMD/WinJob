/* WinDirect Subscriptions v2 — Bundle Calculator, Referral AJAX, Affiliate Charts, Live Countdown & Donut */
(function () {
    "use strict";

    function formatNum(amount) {
        var num = Number(amount) || 0;
        return Math.round(num).toLocaleString("en-US");
    }

    function getCsrfToken() {
        var inp = document.querySelector("input[name='csrfmiddlewaretoken']");
        if (inp) return inp.value;
        var m = document.cookie.match(/csrftoken=([^;]+)/);
        return m ? decodeURIComponent(m[1]) : "";
    }

    document.addEventListener("DOMContentLoaded", function () {
        // 0) Collapsible Policy & Rules Panel
        document.querySelectorAll("[data-wd-policy-box]").forEach(function (box) {
            var toggle = box.querySelector("[data-wd-policy-toggle]");
            var body = box.querySelector("[data-wd-policy-body]");
            if (!toggle || !body) return;
            toggle.addEventListener("click", function () {
                var isOpen = box.classList.toggle("is-open");
                body.classList.toggle("d-none", !isOpen);
                toggle.setAttribute("aria-expanded", isOpen ? "true" : "false");
            });
        });

        // 1) Interactive Follower-Tier Bundle Builder on plans.html
        var bundleForm = document.getElementById("wdBundleBuilderForm");
        if (bundleForm && bundleForm.dataset.pricingConfig) {
            var cfg = {};
            try { cfg = JSON.parse(bundleForm.dataset.pricingConfig); } catch (e) { cfg = {}; }

            var ecoInput = document.getElementById("wdInputEco");
            var proInput = document.getElementById("wdInputPro");
            var durInput = document.getElementById("wdInputDuration");
            var kindInput = document.getElementById("wdInputKind");

            var ecoCountEl = document.getElementById("wdEcoCount");
            var proCountEl = document.getElementById("wdProCount");
            var durBadge = document.getElementById("wdBundleDurationBadge");
            var modeSwitch = document.getElementById("wdBundleModeSwitch");
            var modeBtns = bundleForm.querySelectorAll("[data-wd-bundle-mode]");
            var durBtns = bundleForm.querySelectorAll("[data-wd-duration]");
            var errBox = document.getElementById("wdBundleErrorBox");
            var submitBtn = document.getElementById("wdBundleSubmitBtn");
            var submitLbl = document.getElementById("wdBundleSubmitLabel");

            var eco = parseInt(ecoInput ? ecoInput.value : "1", 10) || 0;
            var pro = parseInt(proInput ? proInput.value : "0", 10) || 0;
            var duration = parseInt(durInput ? durInput.value : "30", 10) || 30;
            var selectedUpgradeMode = "upgrade";

            var tierMults = (Array.isArray(cfg.tier_multipliers) && cfg.tier_multipliers.length)
                ? cfg.tier_multipliers
                : [1.0, 0.8, 0.65, 0.5];

            function calcTierMonthly(count, base) {
                if (count <= 0) return 0;
                var total = 0;
                for (var i = 0; i < count; i++) {
                    var ratio = i < tierMults.length ? tierMults[i] : tierMults[tierMults.length - 1];
                    total += base * ratio;
                }
                return Math.round(total);
            }

            function calcBundle(eCount, pCount, durDays) {
                var dInfo = (cfg.durations && cfg.durations[String(durDays)]) || { months: 1, discount: 0, label: "یک‌ماهه" };
                var keepRatio = 1 - (dInfo.discount / 100);
                var cL = calcTierMonthly(eCount, cfg.economy_base || 499000);
                var cH = calcTierMonthly(pCount, cfg.pro_base || 1390000);
                var monthly = cL + cH;
                var ecoNet = eCount > 0 ? Math.round(cL * dInfo.months * keepRatio) : 0;
                var proNet = pCount > 0 ? Math.round(cH * dInfo.months * keepRatio) : 0;
                var subtotal = Math.round(cL * dInfo.months) + Math.round(cH * dInfo.months);
                var finalPrice = ecoNet + proNet;
                var discAmt = Math.max(0, subtotal - finalPrice);
                return {
                    cL: cL,
                    cH: cH,
                    monthly: monthly,
                    subtotal: subtotal,
                    discPct: dInfo.discount,
                    discAmt: discAmt,
                    finalPrice: finalPrice,
                    label: dInfo.label,
                };
            }

            function renderBundle() {
                if (ecoCountEl) ecoCountEl.textContent = String(eco);
                if (proCountEl) proCountEl.textContent = String(pro);
                if (ecoInput) ecoInput.value = String(eco);
                if (proInput) proInput.value = String(pro);
                if (durInput) durInput.value = String(duration);

                var res = calcBundle(eco, pro, duration);
                if (durBadge) durBadge.textContent = res.label;

                var parts = [];
                if (eco > 0) parts.push(eco + " پیج اقتصادی");
                if (pro > 0) parts.push(pro + " پیج حرفه‌ای");
                var planLbl = parts.length ? parts.join(" + ") : "پیجی انتخاب نشده";

                var setText = function (id, txt) {
                    var el = document.getElementById(id);
                    if (el) el.textContent = txt;
                };
                setText("wdSummaryPlanLabel", planLbl);
                setText("wdSummaryEcoMonthly", formatNum(res.cL));
                setText("wdSummaryProMonthly", formatNum(res.cH));
                setText("wdSummaryDiscPct", String(res.discPct));
                setText("wdSummaryDiscAmt", formatNum(res.discAmt));

                var ecoRow = document.getElementById("wdSummaryEcoRow");
                var proRow = document.getElementById("wdSummaryProRow");
                var discRow = document.getElementById("wdSummaryPeriodDiscRow");
                var upRow = document.getElementById("wdSummaryUpgradeRow");
                var penRow = document.getElementById("wdSummaryPenaltyRow");

                if (ecoRow) ecoRow.classList.toggle("d-none", eco <= 0);
                if (proRow) proRow.classList.toggle("d-none", pro <= 0);

                var errMsg = "";
                var kind = "purchase";
                var payable = res.finalPrice;
                var upgradeCost = 0;
                var penalty = 0;

                if (eco + pro < 1) {
                    errMsg = "لطفاً حداقل یک پیج اقتصادی یا حرفه‌ای انتخاب کنید.";
                } else if (cfg.has_active_paid) {
                    var curEco = cfg.current_economy || 0;
                    var curPro = cfg.current_pro || 0;
                    var curTotal = curEco + curPro;
                    if (eco + pro < curTotal || pro < curPro) {
                        errMsg = "در طول اشتراک فعال نمی‌توانید تعداد پیج‌ها را کاهش دهید یا از حرفه‌ای به اقتصادی تنزل دهید.";
                    } else if (eco === curEco && pro === curPro) {
                        kind = "purchase";
                        if (modeSwitch) modeSwitch.classList.add("d-none");
                        setText("wdSummaryPayLabel", "تمدید اشتراک فعلی");
                        setText("wdSummaryDaysNote", "افزودن +" + duration + " روز به انتهای اعتبار فعلی");
                        if (submitLbl) submitLbl.textContent = "تمدید اشتراک (+" + duration + " روز)";
                    } else {
                        if (modeSwitch) modeSwitch.classList.remove("d-none");
                        kind = selectedUpgradeMode;
                        var baseDur = cfg.current_duration_days || 30;
                        var targetOnCurDur = calcBundle(eco, pro, baseDur).finalPrice;
                        var targetDaily = targetOnCurDur / baseDur;
                        var curDaily = cfg.current_credit_daily || 0;
                        upgradeCost = Math.max(0, Math.round((targetDaily - curDaily) * (cfg.remaining_days || 1)));
                        if (cfg.pending_mismatch_penalty > 0 && pro > curPro) {
                            penalty = cfg.pending_mismatch_penalty;
                        }
                        if (kind === "upgrade") {
                            payable = upgradeCost + penalty;
                            setText("wdSummaryPayLabel", "مابه‌التفاوت افزودن / ارتقا");
                            setText("wdSummaryDaysNote", "برای " + cfg.remaining_days + " روز باقی‌مانده (تاریخ انقضا ثابت)");
                            if (submitLbl) submitLbl.textContent = "پرداخت مابه‌التفاوت و ارتقا";
                        } else {
                            payable = upgradeCost + res.finalPrice + penalty;
                            setText("wdSummaryPayLabel", "مجموع ارتقا + تمدید " + res.label);
                            setText("wdSummaryDaysNote", "ارتقای " + cfg.remaining_days + " روز باقی‌مانده + " + duration + " روز جدید");
                            if (submitLbl) submitLbl.textContent = "ارتقا و تمدید (" + duration + " روزه)";
                        }
                    }
                } else {
                    if (modeSwitch) modeSwitch.classList.add("d-none");
                    if (cfg.pending_mismatch_penalty > 0 && pro > 0) {
                        penalty = cfg.pending_mismatch_penalty;
                    }
                    payable = res.finalPrice + penalty;
                    setText("wdSummaryPayLabel", "مبلغ سبد انتخابی (" + res.label + ")");
                    setText("wdSummaryDaysNote", "اعتبار کامل " + duration + " روزه · فعال‌سازی آنی");
                    if (submitLbl) submitLbl.textContent = "ادامه و مشاهده فاکتور پرداخت";
                }

                if (kindInput) kindInput.value = kind;
                if (discRow) discRow.classList.toggle("d-none", !(res.discAmt > 0 && kind !== "upgrade"));
                if (upRow) upRow.classList.toggle("d-none", !(upgradeCost > 0));
                if (penRow) penRow.classList.toggle("d-none", !(penalty > 0));
                setText("wdSummaryUpgradeCost", formatNum(upgradeCost));
                setText("wdSummaryPenaltyAmt", formatNum(penalty));
                setText("wdSummaryFinalPrice", formatNum(payable));

                if (errBox) {
                    errBox.textContent = errMsg;
                    errBox.classList.toggle("d-none", !errMsg);
                }
                if (submitBtn) submitBtn.disabled = Boolean(errMsg);
            }

            bundleForm.querySelectorAll("[data-stepper]").forEach(function (wrap) {
                var which = wrap.getAttribute("data-stepper");
                wrap.querySelectorAll("[data-step-delta]").forEach(function (btn) {
                    btn.addEventListener("click", function () {
                        var delta = parseInt(btn.getAttribute("data-step-delta"), 10) || 0;
                        if (which === "eco") eco = Math.max(0, Math.min(50, eco + delta));
                        if (which === "pro") pro = Math.max(0, Math.min(50, pro + delta));
                        renderBundle();
                    });
                });
            });

            durBtns.forEach(function (btn) {
                btn.addEventListener("click", function () {
                    duration = parseInt(btn.getAttribute("data-wd-duration"), 10) || 30;
                    durBtns.forEach(function (b) { b.classList.toggle("is-active", b === btn); });
                    renderBundle();
                });
            });

            modeBtns.forEach(function (btn) {
                btn.addEventListener("click", function () {
                    selectedUpgradeMode = btn.getAttribute("data-wd-bundle-mode") || "upgrade";
                    modeBtns.forEach(function (b) { b.classList.toggle("is-active", b === btn); });
                    renderBundle();
                });
            });

            renderBundle();
        }

        // 2) Live Countdown Timer on current.html
        var cdRoot = document.getElementById("wdSubCountdown");
        if (cdRoot && cdRoot.dataset.endsIso) {
            var endMs = Date.parse(cdRoot.dataset.endsIso);
            if (!isNaN(endMs)) {
                var elD = document.getElementById("wdCdDays");
                var elH = document.getElementById("wdCdHours");
                var elM = document.getElementById("wdCdMins");
                var elS = document.getElementById("wdCdSecs");
                var tick = function () {
                    var diff = Math.max(0, Math.floor((endMs - Date.now()) / 1000));
                    if (elD) elD.textContent = String(Math.floor(diff / 86400));
                    if (elH) elH.textContent = String(Math.floor((diff % 86400) / 3600)).padStart(2, "0");
                    if (elM) elM.textContent = String(Math.floor((diff % 3600) / 60)).padStart(2, "0");
                    if (elS) elS.textContent = String(diff % 60).padStart(2, "0");
                };
                tick();
                setInterval(tick, 1000);
            }
        }

        // 3) Donut Chart on current.html
        var donutCanvas = document.getElementById("wdSubDonutCanvas");
        if (donutCanvas && window.Chart) {
            var rem = parseInt(donutCanvas.dataset.remaining || "0", 10);
            var elap = parseInt(donutCanvas.dataset.elapsed || "0", 10);
            if (rem === 0 && elap === 0) rem = 1;
            new window.Chart(donutCanvas.getContext("2d"), {
                type: "doughnut",
                data: {
                    labels: ["روزهای باقی‌مانده", "روزهای سپری‌شده"],
                    datasets: [{
                        data: [rem, elap],
                        backgroundColor: ["#e85d8c", "rgba(255, 255, 255, 0.1)"],
                        borderColor: ["#f59f5b", "rgba(255, 255, 255, 0.04)"],
                        borderWidth: 2,
                    }],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: true,
                    cutout: "74%",
                    plugins: { legend: { display: false } },
                },
            });
        }

        // 4) Progress bar width from data-pct
        document.querySelectorAll("[data-wd-progress-pct]").forEach(function (bar) {
            var pct = Math.min(100, Math.max(0, parseInt(bar.getAttribute("data-wd-progress-pct") || "0", 10)));
            bar.style.width = pct + "%";
        });

        // 5) Payment method card selection on checkout.html
        var payLabels = document.querySelectorAll("[data-wd-pay-method]");
        payLabels.forEach(function (label) {
            var radio = label.querySelector("input[type='radio']");
            if (!radio) return;
            var sync = function () {
                payLabels.forEach(function (el) {
                    var r = el.querySelector("input[type='radio']");
                    el.classList.toggle("is-selected", Boolean(r && r.checked));
                });
            };
            radio.addEventListener("change", sync);
            sync();
        });

        // 6) Live AJAX Referral Code apply / remove on checkout.html
        var refBox = document.getElementById("wdReferralBox");
        if (refBox) {
            var applyUrl = refBox.dataset.applyUrl;
            var removeUrl = refBox.dataset.removeUrl;
            var inputEl = document.getElementById("wdReferralInput");
            var applyBtn = document.getElementById("wdReferralApplyBtn");
            var removeBtn = document.getElementById("wdReferralRemoveBtn");
            var msgEl = document.getElementById("wdReferralMsg");
            var badgeEl = document.getElementById("wdReferralGiftBadge");
            var giftRow = document.getElementById("wdQuoteGiftRow");

            var showMsg = function (text, ok) {
                if (!msgEl) return;
                msgEl.textContent = text;
                msgEl.className = "small mt-2 " + (ok ? "text-success" : "text-danger");
                msgEl.classList.remove("d-none");
            };

            if (applyBtn && inputEl && applyUrl) {
                applyBtn.addEventListener("click", function () {
                    var code = inputEl.value.trim();
                    if (!code) {
                        showMsg("لطفاً کد معرف را وارد کنید.", false);
                        return;
                    }
                    applyBtn.disabled = true;
                    fetch(applyUrl, {
                        method: "POST",
                        headers: { "Content-Type": "application/json", "X-CSRFToken": getCsrfToken() },
                        body: JSON.stringify({ code: code }),
                    })
                        .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, data: d }; }); })
                        .then(function (res) {
                            if (res.ok && res.data.success) {
                                showMsg(res.data.message || "کد معرف اعمال شد.", true);
                                if (removeBtn) removeBtn.classList.remove("d-none");
                                if (badgeEl) badgeEl.classList.remove("d-none");
                                if (giftRow) giftRow.classList.remove("d-none");
                            } else {
                                showMsg(res.data.message || "کد معرف معتبر نیست.", false);
                            }
                        })
                        .catch(function () { showMsg("خطا در ارتباط با سرور.", false); })
                        .finally(function () { applyBtn.disabled = false; });
                });
            }

            if (removeBtn && removeUrl) {
                removeBtn.addEventListener("click", function () {
                    removeBtn.disabled = true;
                    fetch(removeUrl, {
                        method: "POST",
                        headers: { "Content-Type": "application/json", "X-CSRFToken": getCsrfToken() },
                        body: JSON.stringify({}),
                    })
                        .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, data: d }; }); })
                        .then(function (res) {
                            if (res.ok && res.data.success) {
                                if (inputEl) inputEl.value = "";
                                removeBtn.classList.add("d-none");
                                if (badgeEl) badgeEl.classList.add("d-none");
                                if (giftRow) giftRow.classList.add("d-none");
                                showMsg(res.data.message || "کد معرف حذف شد.", true);
                            } else {
                                showMsg(res.data.message || "خطا در حذف کد معرف.", false);
                            }
                        })
                        .catch(function () { showMsg("خطا در ارتباط با سرور.", false); })
                        .finally(function () { removeBtn.disabled = false; });
                });
            }
        }

        // 7) One-click copy referral code (supports main button & table chips)
        document.querySelectorAll("[data-copy-code], #wdCopyReferralBtn").forEach(function (btn) {
            btn.addEventListener("click", function () {
                var code = btn.getAttribute("data-copy-code") || btn.getAttribute("data-code") || "";
                if (!code || !navigator.clipboard) return;
                navigator.clipboard.writeText(code).then(function () {
                    var orig = btn.innerHTML;
                    btn.innerHTML = '<i class="bi bi-check2"></i> کپی شد';
                    btn.classList.add("is-copied");
                    setTimeout(function () {
                        btn.innerHTML = orig;
                        btn.classList.remove("is-copied");
                    }, 1600);
                });
            });
        });

        // 8) Affiliate Dashboard Charts (Line chart for daily income, horizontal bar for team, zero negative axes, Persian font)
        var affRoot = document.getElementById("wdAffiliateRoot");
        if (affRoot && affRoot.dataset.chartUrl && window.Chart) {
            var bodyFont = window.getComputedStyle(document.body).fontFamily || "sans-serif";
            window.Chart.defaults.font.family = bodyFont;
            window.Chart.defaults.font.size = 12;

            var fmtFa = function (v) {
                var n = Number(v || 0);
                if (n < 0) n = 0;
                return n.toLocaleString("fa-IR");
            };

            var showEmptyState = function (canvasEl, emptyId) {
                if (canvasEl) canvasEl.classList.add("d-none");
                var emptyEl = document.getElementById(emptyId);
                if (emptyEl) emptyEl.classList.remove("d-none");
            };

            fetch(affRoot.dataset.chartUrl)
                .then(function (r) { return r.ok ? r.json() : null; })
                .then(function (data) {
                    if (!data) return;

                    var labels = Array.isArray(data.labels) ? data.labels : [];
                    var incomes = Array.isArray(data.income_series) ? data.income_series : [];
                    var sales = Array.isArray(data.sales_series) ? data.sales_series : [];

                    // 8a. Daily Income LINE Chart — ONLY active days with data, strict min: 0
                    var trendCanvas = document.getElementById("wdAffiliateTrendChart");
                    if (trendCanvas) {
                        if (!labels.length) {
                            showEmptyState(trendCanvas, "wdTrendEmpty");
                        } else {
                            var ctx = trendCanvas.getContext("2d");
                            var areaGrad = ctx.createLinearGradient(0, 0, 0, 260);
                            areaGrad.addColorStop(0, "rgba(232, 93, 140, 0.36)");
                            areaGrad.addColorStop(0.65, "rgba(124, 92, 255, 0.12)");
                            areaGrad.addColorStop(1, "rgba(124, 92, 255, 0.0)");

                            new window.Chart(ctx, {
                                type: "line",
                                data: {
                                    labels: labels,
                                    datasets: [{
                                        label: "درآمد روزانه",
                                        data: incomes,
                                        borderColor: "#e85d8c",
                                        borderWidth: 3,
                                        backgroundColor: areaGrad,
                                        fill: true,
                                        tension: 0.35,
                                        pointRadius: 5,
                                        pointHoverRadius: 7,
                                        pointBackgroundColor: "#f59f5b",
                                        pointBorderColor: "#ffffff",
                                        pointBorderWidth: 2,
                                    }],
                                },
                                options: {
                                    responsive: true,
                                    maintainAspectRatio: false,
                                    interaction: { mode: "index", intersect: false },
                                    plugins: {
                                        legend: { display: false },
                                        tooltip: {
                                            rtl: true,
                                            backgroundColor: "rgba(18, 15, 32, 0.96)",
                                            borderColor: "rgba(232, 93, 140, 0.45)",
                                            borderWidth: 1,
                                            padding: 12,
                                            titleColor: "#ffd1a8",
                                            bodyColor: "#ffffff",
                                            callbacks: {
                                                title: function (items) {
                                                    return items.length ? "تاریخ: " + items[0].label : "";
                                                },
                                                label: function (ctxItem) {
                                                    var i = ctxItem.dataIndex;
                                                    var sCount = sales[i] || 0;
                                                    return [
                                                        " درآمد: " + fmtFa(ctxItem.parsed.y) + " تومان",
                                                        " تعداد فروش: " + fmtFa(sCount) + " سفارش",
                                                    ];
                                                },
                                            },
                                        },
                                    },
                                    scales: {
                                        x: {
                                            ticks: { color: "#cbd5e1", autoSkip: false, maxRotation: 0 },
                                            grid: { color: "rgba(255, 255, 255, 0.04)" },
                                        },
                                        y: {
                                            min: 0,
                                            beginAtZero: true,
                                            ticks: {
                                                color: "#9e99b0",
                                                precision: 0,
                                                callback: function (val) {
                                                    if (val < 0) return "";
                                                    return fmtFa(val);
                                                },
                                            },
                                            grid: { color: "rgba(255, 255, 255, 0.06)" },
                                        },
                                    },
                                },
                            });
                        }
                    }

                    // 8b. Partner Revenue Source Doughnut
                    var scenCanvas = document.getElementById("wdAffiliateScenarioChart");
                    if (scenCanvas) {
                        var scenVals = Array.isArray(data.scenario_values) ? data.scenario_values : [];
                        var scenTotal = scenVals.reduce(function (a, b) { return a + Number(b || 0); }, 0);
                        if (!data.has_scenario_data || scenTotal <= 0) {
                            showEmptyState(scenCanvas, "wdScenarioEmpty");
                        } else {
                            new window.Chart(scenCanvas.getContext("2d"), {
                                type: "doughnut",
                                data: {
                                    labels: data.scenario_labels || [],
                                    datasets: [{
                                        data: scenVals,
                                        backgroundColor: ["#f59f5b", "#e85d8c", "#7c5cff"],
                                        hoverOffset: 6,
                                        borderColor: "#161324",
                                        borderWidth: 3,
                                    }],
                                },
                                options: {
                                    responsive: true,
                                    maintainAspectRatio: false,
                                    cutout: "68%",
                                    plugins: {
                                        legend: {
                                            position: "bottom",
                                            labels: {
                                                color: "#e2e8f0",
                                                boxWidth: 12,
                                                padding: 14,
                                            },
                                        },
                                        tooltip: {
                                            rtl: true,
                                            backgroundColor: "rgba(18, 15, 32, 0.96)",
                                            borderColor: "rgba(232, 93, 140, 0.4)",
                                            borderWidth: 1,
                                            padding: 12,
                                            callbacks: {
                                                label: function (ctxItem) {
                                                    var v = Number(ctxItem.parsed || 0);
                                                    var pct = scenTotal > 0 ? Math.round((v / scenTotal) * 100) : 0;
                                                    return " " + ctxItem.label + ": " + fmtFa(v) + " تومان (" + pct + "٪)";
                                                },
                                            },
                                        },
                                    },
                                },
                            });
                        }
                    }

                    // 8c. Partner Sub-Marketer Comparison Horizontal Bar Chart (crisp Persian names, zero clipping, min: 0)
                    var teamCanvas = document.getElementById("wdAffiliateTeamChart");
                    if (teamCanvas) {
                        var mLabels = Array.isArray(data.marketer_labels) ? data.marketer_labels : [];
                        var mVals = Array.isArray(data.marketer_values) ? data.marketer_values : [];
                        var pTeamVals = Array.isArray(data.partner_team_values) ? data.partner_team_values : [];
                        var mMeta = Array.isArray(data.marketer_meta) ? data.marketer_meta : [];
                        if (!data.has_team_data || !mLabels.length) {
                            showEmptyState(teamCanvas, "wdTeamEmpty");
                        } else {
                            new window.Chart(teamCanvas.getContext("2d"), {
                                type: "bar",
                                data: {
                                    labels: mLabels,
                                    datasets: [
                                        {
                                            label: "درآمد بازاریاب (۳۰٪)",
                                            data: mVals,
                                            backgroundColor: "rgba(56, 189, 248, 0.85)",
                                            borderRadius: 6,
                                            maxBarThickness: 22,
                                        },
                                        {
                                            label: "سهم شما (۲۰٪)",
                                            data: pTeamVals,
                                            backgroundColor: "rgba(16, 211, 150, 0.85)",
                                            borderRadius: 6,
                                            maxBarThickness: 22,
                                        },
                                    ],
                                },
                                options: {
                                    indexAxis: "y",
                                    responsive: true,
                                    maintainAspectRatio: false,
                                    plugins: {
                                        legend: {
                                            position: "top",
                                            labels: { color: "#e2e8f0", boxWidth: 12, padding: 14 },
                                        },
                                        tooltip: {
                                            rtl: true,
                                            backgroundColor: "rgba(18, 15, 32, 0.96)",
                                            borderColor: "rgba(56, 189, 248, 0.45)",
                                            borderWidth: 1,
                                            padding: 12,
                                            callbacks: {
                                                title: function (items) {
                                                    if (!items.length) return "";
                                                    var i = items[0].dataIndex;
                                                    var meta = mMeta[i];
                                                    if (!meta) return items[0].label;
                                                    var parts = [meta.name];
                                                    if (meta.code) parts.push("کد: " + meta.code);
                                                    if (meta.phone) parts.push(meta.phone);
                                                    return parts.join(" · ");
                                                },
                                                label: function (ctxItem) {
                                                    return " " + ctxItem.dataset.label + ": " + fmtFa(ctxItem.parsed.x) + " تومان";
                                                },
                                                afterBody: function (items) {
                                                    if (!items.length) return "";
                                                    var meta = mMeta[items[0].dataIndex];
                                                    return meta ? " تعداد فروش: " + fmtFa(meta.sales) + " سفارش" : "";
                                                },
                                            },
                                        },
                                    },
                                    scales: {
                                        x: {
                                            min: 0,
                                            beginAtZero: true,
                                            ticks: {
                                                color: "#9e99b0",
                                                precision: 0,
                                                callback: function (val) {
                                                    if (val < 0) return "";
                                                    return fmtFa(val);
                                                },
                                            },
                                            grid: { color: "rgba(255, 255, 255, 0.06)" },
                                        },
                                        y: {
                                            ticks: {
                                                color: "#f1f5f9",
                                                autoSkip: false,
                                                font: { weight: "600" },
                                            },
                                            grid: { display: false },
                                        },
                                    },
                                },
                            });
                        }
                    }
                })
                .catch(function () {});
        }
    });
})();
