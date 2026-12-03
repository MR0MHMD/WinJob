/* WinJob Support v2 — WinDirect Enterprise Finance & 5-Range Switchable Sales Chart */
document.addEventListener("DOMContentLoaded", function () {
    const salesCanvas = document.getElementById("wdSalesRangeChart");
    if (salesCanvas && typeof Chart !== "undefined") {
        let ranges = {};
        try {
            ranges = JSON.parse(salesCanvas.dataset.ranges || "{}");
        } catch (e) {
            return;
        }

        const totalBadge = document.getElementById("wdRangeTotalVal");
        const emptyBox = document.getElementById("wdRangeEmpty");
        const ctx = salesCanvas.getContext("2d");
        const grad = ctx.createLinearGradient(0, 0, 0, 270);
        grad.addColorStop(0, "rgba(253, 86, 49, 0.36)");
        grad.addColorStop(1, "rgba(253, 86, 49, 0.0)");

        let chartInstance = null;

        function renderRange(rangeKey) {
            const data = ranges[rangeKey] || { labels: [], values: [], total: 0 };
            if (totalBadge) {
                totalBadge.textContent = Number(data.total || 0).toLocaleString("fa-IR") + " تومان";
            }
            const hasData = Array.isArray(data.labels) && data.labels.length > 0;
            if (emptyBox) emptyBox.classList.toggle("d-none", hasData);
            salesCanvas.classList.toggle("d-none", !hasData);

            if (chartInstance) {
                chartInstance.destroy();
                chartInstance = null;
            }
            if (!hasData) return;

            chartInstance = new Chart(ctx, {
                type: "line",
                data: {
                    labels: data.labels,
                    datasets: [{
                        label: "فروش وین دایرکت (تومان)",
                        data: data.values,
                        borderColor: "#fd5631",
                        backgroundColor: grad,
                        borderWidth: 2.5,
                        fill: true,
                        tension: 0.35,
                        pointRadius: 4.5,
                        pointHoverRadius: 7,
                        pointBackgroundColor: "#fd5631",
                        pointBorderColor: "#171325",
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
                            backgroundColor: "rgba(19, 16, 30, 0.96)",
                            titleColor: "#fff",
                            bodyColor: "#fff",
                            borderColor: "rgba(253,86,49,0.5)",
                            borderWidth: 1,
                            padding: 10,
                            callbacks: {
                                label: (c) => " فروش: " + Number(c.parsed.y || 0).toLocaleString("fa-IR") + " تومان",
                            },
                        },
                    },
                    scales: {
                        x: {
                            grid: { color: "rgba(255,255,255,0.04)" },
                            ticks: { color: "rgba(255,255,255,0.7)", font: { size: 11 } },
                        },
                        y: {
                            beginAtZero: true,
                            min: 0,
                            grid: { color: "rgba(255,255,255,0.06)" },
                            ticks: {
                                color: "rgba(255,255,255,0.62)",
                                font: { size: 11 },
                                callback: (v) => Number(v).toLocaleString("fa-IR"),
                            },
                        },
                    },
                },
            });
        }

        const buttons = document.querySelectorAll(".js-wd-range-btn");
        buttons.forEach(function (btn) {
            btn.addEventListener("click", function () {
                buttons.forEach((b) => b.classList.remove("is-primary"));
                btn.classList.add("is-primary");
                renderRange(btn.dataset.range);
            });
        });

        // Default initial range: pick first non-empty among 30d -> 6m -> all -> 7d -> 24h
        const preferred = ["30d", "6m", "all", "7d", "24h"];
        const initial = preferred.find((k) => ranges[k] && ranges[k].labels && ranges[k].labels.length > 0) || "30d";
        buttons.forEach((b) => b.classList.toggle("is-primary", b.dataset.range === initial));
        renderRange(initial);
    }

    // 2. Settlement Trend Stacked Chart (6 Months)
    const splitCanvas = document.getElementById("wdSplitTrendChart");
    if (splitCanvas && typeof Chart !== "undefined") {
        let labels = [], datasets = [];
        try {
            labels = JSON.parse(splitCanvas.dataset.labels || "[]");
            datasets = JSON.parse(splitCanvas.dataset.datasets || "[]");
        } catch (e) {
            return;
        }
        if (!labels.length) return;
        new Chart(splitCanvas.getContext("2d"), {
            type: "bar",
            data: { labels: labels, datasets: datasets },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                interaction: { mode: "index", intersect: false },
                plugins: {
                    legend: {
                        position: "top",
                        align: "end",
                        labels: { color: "rgba(255,255,255,0.8)", boxWidth: 10, usePointStyle: true, font: { size: 11 } },
                    },
                    tooltip: {
                        backgroundColor: "rgba(19, 16, 30, 0.96)",
                        titleColor: "#fff",
                        bodyColor: "rgba(255,255,255,0.9)",
                        borderColor: "rgba(253,86,49,0.45)",
                        borderWidth: 1,
                        callbacks: {
                            label: (c) => " " + c.dataset.label + ": " + Number(c.parsed.y || 0).toLocaleString("fa-IR") + " تومان",
                        },
                    },
                },
                scales: {
                    x: { stacked: true, grid: { color: "rgba(255,255,255,0.04)" }, ticks: { color: "rgba(255,255,255,0.68)" } },
                    y: {
                        stacked: true,
                        beginAtZero: true,
                        min: 0,
                        grid: { color: "rgba(255,255,255,0.06)" },
                        ticks: { color: "rgba(255,255,255,0.62)", callback: (v) => Number(v).toLocaleString("fa-IR") },
                    },
                },
            },
        });
    }
});
