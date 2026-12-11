/* WinForward Affiliate Dashboard Charts & Copy Interactions */
document.addEventListener("DOMContentLoaded", function () {
    // 1. Copy 5-digit referral code buttons
    document.querySelectorAll("[data-copy-code]").forEach(function (btn) {
        btn.addEventListener("click", function () {
            const code = btn.getAttribute("data-copy-code") || "";
            if (!code) return;
            const done = function () {
                const orig = btn.innerHTML;
                btn.innerHTML = '<i class="bi bi-check2"></i> کپی شد';
                setTimeout(function () {
                    btn.innerHTML = orig;
                }, 1600);
            };
            if (navigator.clipboard && navigator.clipboard.writeText) {
                navigator.clipboard.writeText(code).then(done).catch(done);
            } else {
                const inp = document.createElement("input");
                inp.value = code;
                document.body.appendChild(inp);
                inp.select();
                document.execCommand("copy");
                document.body.removeChild(inp);
                done();
            }
        });
    });

    // 2. Charts (non-zero buckets, min: 0)
    const root = document.getElementById("wfAffiliateRoot");
    if (!root || typeof Chart === "undefined") return;
    const chartUrl = root.getAttribute("data-chart-url");
    const isPartner = root.getAttribute("data-is-partner") === "1";
    if (!chartUrl) return;

    fetch(chartUrl, { credentials: "same-origin" })
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (payload) {
            if (!payload) return;

            // A) Daily Trend Bar Chart
            const trendCanvas = document.getElementById("wfAffiliateTrendChart");
            const trendEmpty = document.getElementById("wfTrendEmpty");
            const tLabels = (payload.trend && payload.trend.labels) || [];
            const tValues = (payload.trend && payload.trend.values) || [];

            if (trendCanvas) {
                if (!tLabels.length) {
                    if (trendEmpty) trendEmpty.classList.remove("d-none");
                    trendCanvas.classList.add("d-none");
                } else {
                    new Chart(trendCanvas.getContext("2d"), {
                        type: "bar",
                        data: {
                            labels: tLabels,
                            datasets: [{
                                label: "درآمد پورسانت (تومان)",
                                data: tValues,
                                backgroundColor: "rgba(253, 86, 49, 0.82)",
                                borderColor: "#fd5631",
                                borderWidth: 1,
                                borderRadius: 8,
                                maxBarThickness: 38,
                            }],
                        },
                        options: {
                            responsive: true,
                            maintainAspectRatio: false,
                            plugins: {
                                legend: { display: false },
                                tooltip: {
                                    backgroundColor: "rgba(19,16,30,0.96)",
                                    callbacks: {
                                        label: function (ctx) {
                                            return " درآمد: " + Number(ctx.parsed.y || 0).toLocaleString("fa-IR") + " تومان";
                                        },
                                    },
                                },
                            },
                            scales: {
                                x: {
                                    grid: { color: "rgba(255,255,255,0.04)" },
                                    ticks: { color: "rgba(255,255,255,0.72)", font: { size: 11 } },
                                },
                                y: {
                                    beginAtZero: true,
                                    min: 0,
                                    grid: { color: "rgba(255,255,255,0.06)" },
                                    ticks: {
                                        color: "rgba(255,255,255,0.65)",
                                        callback: function (v) { return Number(v).toLocaleString("fa-IR"); },
                                    },
                                },
                            },
                        },
                    });
                }
            }

            // B) Partner Scenario Doughnut
            if (isPartner) {
                const scCanvas = document.getElementById("wfAffiliateScenarioChart");
                const scEmpty = document.getElementById("wfScenarioEmpty");
                const scVals = (payload.scenarios && payload.scenarios.values) || [];
                const scSum = scVals.reduce(function (a, b) { return a + Number(b || 0); }, 0);
                if (scCanvas) {
                    if (scSum <= 0) {
                        if (scEmpty) scEmpty.classList.remove("d-none");
                        scCanvas.classList.add("d-none");
                    } else {
                        new Chart(scCanvas.getContext("2d"), {
                            type: "doughnut",
                            data: {
                                labels: payload.scenarios.labels || [],
                                datasets: [{
                                    data: scVals,
                                    backgroundColor: ["#fd5631", "#5d3cf2", "#10d396"],
                                    borderColor: "#1f1b2d",
                                    borderWidth: 3,
                                }],
                            },
                            options: {
                                responsive: true,
                                maintainAspectRatio: false,
                                cutout: "66%",
                                plugins: {
                                    legend: {
                                        position: "bottom",
                                        labels: { color: "rgba(255,255,255,0.8)", boxWidth: 11, font: { size: 11 } },
                                    },
                                    tooltip: {
                                        backgroundColor: "rgba(19,16,30,0.96)",
                                        callbacks: {
                                            label: function (ctx) {
                                                return " " + ctx.label + ": " + Number(ctx.parsed || 0).toLocaleString("fa-IR") + " تومان";
                                            },
                                        },
                                    },
                                },
                            },
                        });
                    }
                }

                // C) Team Marketers Comparison Chart
                const tmCanvas = document.getElementById("wfAffiliateTeamChart");
                const tmEmpty = document.getElementById("wfTeamEmpty");
                const tmLabels = (payload.team && payload.team.labels) || [];
                if (tmCanvas) {
                    if (!tmLabels.length) {
                        if (tmEmpty) tmEmpty.classList.remove("d-none");
                        tmCanvas.classList.add("d-none");
                    } else {
                        new Chart(tmCanvas.getContext("2d"), {
                            type: "bar",
                            data: {
                                labels: tmLabels,
                                datasets: [
                                    {
                                        label: "درآمد بازاریاب (۳۰٪)",
                                        data: payload.team.marketer_values || [],
                                        backgroundColor: "#10d396",
                                        borderRadius: 6,
                                    },
                                    {
                                        label: "سهم شریک تجاری (۲۰٪)",
                                        data: payload.team.partner_values || [],
                                        backgroundColor: "#5d3cf2",
                                        borderRadius: 6,
                                    },
                                ],
                            },
                            options: {
                                responsive: true,
                                maintainAspectRatio: false,
                                plugins: {
                                    legend: {
                                        position: "top",
                                        labels: { color: "rgba(255,255,255,0.8)", boxWidth: 11, font: { size: 11 } },
                                    },
                                    tooltip: {
                                        backgroundColor: "rgba(19,16,30,0.96)",
                                        callbacks: {
                                            label: function (ctx) {
                                                return " " + ctx.dataset.label + ": " + Number(ctx.parsed.y || 0).toLocaleString("fa-IR") + " تومان";
                                            },
                                        },
                                    },
                                },
                                scales: {
                                    x: {
                                        grid: { color: "rgba(255,255,255,0.04)" },
                                        ticks: { color: "rgba(255,255,255,0.75)", font: { size: 11 } },
                                    },
                                    y: {
                                        beginAtZero: true,
                                        min: 0,
                                        grid: { color: "rgba(255,255,255,0.06)" },
                                        ticks: {
                                            color: "rgba(255,255,255,0.65)",
                                            callback: function (v) { return Number(v).toLocaleString("fa-IR"); },
                                        },
                                    },
                                },
                            },
                        });
                    }
                }
            }
        })
        .catch(function () {});
});
