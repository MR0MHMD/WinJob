/* WinDirect Dashboard — AJAX 3-Line Chart (Post / Story / Direct) with 24h / 7d / 14d / 30d */
(function () {
    "use strict";

    document.addEventListener("DOMContentLoaded", function () {
        var canvas = document.getElementById("wdActivityLineChart");
        var wrap = document.getElementById("wdChartCanvasWrap");
        var initialEl = document.getElementById("wdDashInitialChart");
        var rangeGroup = document.getElementById("wdChartRangeGroup");
        if (!canvas || !initialEl || !window.Chart) return;

        var chartUrl = rangeGroup ? (rangeGroup.dataset.chartUrl || "") : "";
        var chartInstance = null;

        function fmtFa(num) {
            return (Number(num) || 0).toLocaleString("fa-IR");
        }

        function updateSummary(sum) {
            if (!sum) return;
            var set = function (id, val) {
                var el = document.getElementById(id);
                if (el) el.textContent = val;
            };
            set("wdChartTotal", fmtFa(sum.total));
            set("wdChartPostTotal", fmtFa(sum.post_total));
            set("wdChartStoryTotal", fmtFa(sum.story_total));
            set("wdChartDirectTotal", fmtFa(sum.direct_total));
            set("wdChartRate", (sum.success_rate != null ? sum.success_rate : 100) + "٪");
            set("wdChartPeak", sum.peak_label || "—");
        }

        function renderLineChart(payload) {
            updateSummary(payload.summary);
            var ctx = canvas.getContext("2d");

            if (chartInstance) {
                chartInstance.destroy();
                chartInstance = null;
            }

            var gradPost = ctx.createLinearGradient(0, 0, 0, 270);
            gradPost.addColorStop(0, "rgba(124, 92, 255, 0.30)");
            gradPost.addColorStop(1, "rgba(124, 92, 255, 0.01)");

            var gradStory = ctx.createLinearGradient(0, 0, 0, 270);
            gradStory.addColorStop(0, "rgba(245, 159, 91, 0.28)");
            gradStory.addColorStop(1, "rgba(245, 159, 91, 0.01)");

            var gradDirect = ctx.createLinearGradient(0, 0, 0, 270);
            gradDirect.addColorStop(0, "rgba(232, 93, 140, 0.30)");
            gradDirect.addColorStop(1, "rgba(232, 93, 140, 0.01)");

            chartInstance = new window.Chart(ctx, {
                type: "line",
                data: {
                    labels: payload.labels || [],
                    datasets: [
                        {
                            label: "کامنت پست",
                            data: payload.post || [],
                            borderColor: "#7c5cff",
                            backgroundColor: gradPost,
                            borderWidth: 2.6,
                            fill: true,
                            tension: 0.38,
                            pointRadius: 3.5,
                            pointHoverRadius: 6,
                            pointBackgroundColor: "#7c5cff",
                            pointBorderColor: "#141122",
                            pointBorderWidth: 2,
                        },
                        {
                            label: "ریپلای استوری",
                            data: payload.story || [],
                            borderColor: "#f59f5b",
                            backgroundColor: gradStory,
                            borderWidth: 2.6,
                            fill: true,
                            tension: 0.38,
                            pointRadius: 3.5,
                            pointHoverRadius: 6,
                            pointBackgroundColor: "#f59f5b",
                            pointBorderColor: "#141122",
                            pointBorderWidth: 2,
                        },
                        {
                            label: "پیام دایرکت",
                            data: payload.direct || [],
                            borderColor: "#e85d8c",
                            backgroundColor: gradDirect,
                            borderWidth: 2.6,
                            fill: true,
                            tension: 0.38,
                            pointRadius: 3.5,
                            pointHoverRadius: 6,
                            pointBackgroundColor: "#e85d8c",
                            pointBorderColor: "#141122",
                            pointBorderWidth: 2,
                        },
                    ],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    interaction: { mode: "index", intersect: false },
                    plugins: {
                        legend: {
                            position: "top",
                            align: "end",
                            labels: {
                                color: "#d4cfe3",
                                usePointStyle: true,
                                pointStyle: "circle",
                                padding: 14,
                                font: { family: "IRANSans, Vazirmatn, sans-serif", size: 11 },
                            },
                        },
                        tooltip: {
                            rtl: true,
                            backgroundColor: "rgba(18, 15, 31, 0.95)",
                            borderColor: "rgba(232, 93, 140, 0.45)",
                            borderWidth: 1,
                            padding: 12,
                            titleFont: { family: "IRANSans, Vazirmatn, sans-serif", size: 12, weight: "bold" },
                            bodyFont: { family: "IRANSans, Vazirmatn, sans-serif", size: 11 },
                        },
                    },
                    scales: {
                        x: {
                            grid: { display: false },
                            ticks: {
                                color: "#b1acc0",
                                maxRotation: 0,
                                autoSkip: true,
                                maxTicksLimit: 10,
                                font: { family: "IRANSans, Vazirmatn, sans-serif", size: 10 },
                            },
                        },
                        y: {
                            beginAtZero: true,
                            grid: { color: "rgba(255,255,255,0.06)", drawBorder: false },
                            ticks: {
                                precision: 0,
                                color: "#9691a4",
                                font: { family: "IRANSans, Vazirmatn, sans-serif", size: 10 },
                            },
                        },
                    },
                },
            });
        }

        // Initial render
        try {
            renderLineChart(JSON.parse(initialEl.textContent || "{}"));
        } catch (_e) {}

        // Live AJAX range switching
        if (rangeGroup && chartUrl) {
            rangeGroup.addEventListener("click", function (evt) {
                var btn = evt.target.closest("[data-range]");
                if (!btn) return;
                var range = btn.getAttribute("data-range") || "7d";
                rangeGroup.querySelectorAll("[data-range]").forEach(function (b) {
                    b.classList.toggle("is-active", b === btn);
                });
                if (wrap) wrap.classList.add("is-loading");

                fetch(chartUrl + "?range=" + encodeURIComponent(range), {
                    headers: { "X-Requested-With": "XMLHttpRequest" },
                })
                    .then(function (r) { return r.json(); })
                    .then(function (data) { renderLineChart(data); })
                    .catch(function () {})
                    .finally(function () {
                        if (wrap) wrap.classList.remove("is-loading");
                    });
            });
        }

        // Subscription Donut Chart
        var donutCanvas = document.getElementById("wdDashSubDonut");
        if (donutCanvas && window.Chart) {
            var remPct = Math.max(0, Math.min(100, parseFloat(donutCanvas.getAttribute("data-remaining-pct") || "0") || 0));
            var usedPct = Math.max(0, 100 - remPct);
            new window.Chart(donutCanvas.getContext("2d"), {
                type: "doughnut",
                data: {
                    labels: ["باقیمانده", "سپری‌شده"],
                    datasets: [{
                        data: remPct > 0 ? [remPct, usedPct] : [0, 100],
                        backgroundColor: ["#e85d8c", "rgba(255, 255, 255, 0.09)"],
                        borderWidth: 0,
                        hoverOffset: 3,
                    }],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    cutout: "74%",
                    plugins: {
                        legend: { display: false },
                        tooltip: {
                            rtl: true,
                            callbacks: {
                                label: function (ctx) {
                                    return ctx.label + ": " + ctx.parsed + "٪";
                                },
                            },
                        },
                    },
                },
            });
        }

    });
})();
