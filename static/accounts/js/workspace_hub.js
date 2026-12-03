/* WinJob 360° Workspace Hub v2 — Spotlight, Count-Up KPIs & Financial Chart */
document.addEventListener("DOMContentLoaded", function () {
    // 1. Subtle GPU Mouse-Follow Spotlight on Bento Product Cards
    document.querySelectorAll(".wj-prod-card").forEach(function (card) {
        card.addEventListener("pointermove", function (e) {
            const rect = card.getBoundingClientRect();
            card.style.setProperty("--mx", (e.clientX - rect.left) + "px");
            card.style.setProperty("--my", (e.clientY - rect.top) + "px");
        });
    });

    // 2. Smooth Persian Count-Up for KPI Values
    document.querySelectorAll(".js-hub-count").forEach(function (el) {
        const target = parseInt(el.dataset.target || "0", 10) || 0;
        const suffix = el.dataset.suffix || "";
        if (target === 0) {
            el.textContent = "۰" + suffix;
            return;
        }
        const duration = 900;
        const start = performance.now();
        function step(now) {
            const p = Math.min((now - start) / duration, 1);
            const eased = 1 - Math.pow(1 - p, 3);
            el.textContent = Math.floor(eased * target).toLocaleString("fa-IR") + suffix;
            if (p < 1) requestAnimationFrame(step);
            else el.textContent = target.toLocaleString("fa-IR") + suffix;
        }
        requestAnimationFrame(step);
    });

    // 3. Chart.js 6-Month Financial Flow Area Chart
    const canvas = document.getElementById("wjHubFinanceChart");
    if (!canvas || typeof Chart === "undefined") return;

    let labels = [], expenses = [], incomes = [];
    try {
        labels = JSON.parse(canvas.dataset.labels || "[]");
        expenses = JSON.parse(canvas.dataset.expenses || "[]");
        incomes = JSON.parse(canvas.dataset.incomes || "[]");
    } catch (e) {
        return;
    }

    const ctx = canvas.getContext("2d");
    const gradExp = ctx.createLinearGradient(0, 0, 0, 250);
    gradExp.addColorStop(0, "rgba(253, 86, 49, 0.38)");
    gradExp.addColorStop(1, "rgba(253, 86, 49, 0.0)");

    const gradInc = ctx.createLinearGradient(0, 0, 0, 250);
    gradInc.addColorStop(0, "rgba(16, 211, 150, 0.34)");
    gradInc.addColorStop(1, "rgba(16, 211, 150, 0.0)");

    new Chart(ctx, {
        type: "line",
        data: {
            labels: labels,
            datasets: [
                {
                    label: "هزینه‌کرد",
                    data: expenses,
                    borderColor: "#fd5631",
                    backgroundColor: gradExp,
                    borderWidth: 2.5,
                    fill: true,
                    tension: 0.4,
                    pointRadius: 4,
                    pointHoverRadius: 6,
                    pointBackgroundColor: "#fd5631",
                    pointBorderColor: "#171325",
                    pointBorderWidth: 2,
                },
                {
                    label: "واریز و درآمد",
                    data: incomes,
                    borderColor: "#10d396",
                    backgroundColor: gradInc,
                    borderWidth: 2.5,
                    fill: true,
                    tension: 0.4,
                    pointRadius: 4,
                    pointHoverRadius: 6,
                    pointBackgroundColor: "#10d396",
                    pointBorderColor: "#171325",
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
                        color: "rgba(255,255,255,0.8)",
                        boxWidth: 10,
                        usePointStyle: true,
                        font: { family: "inherit", size: 12, weight: "700" },
                    },
                },
                tooltip: {
                    backgroundColor: "rgba(23, 19, 37, 0.96)",
                    titleColor: "#ffffff",
                    bodyColor: "rgba(255,255,255,0.88)",
                    borderColor: "rgba(253, 86, 49, 0.45)",
                    borderWidth: 1,
                    padding: 11,
                    callbacks: {
                        label: function (context) {
                            const val = Number(context.parsed.y || 0).toLocaleString("fa-IR");
                            return " " + context.dataset.label + ": " + val + " تومان";
                        },
                    },
                },
            },
            scales: {
                x: {
                    grid: { color: "rgba(255,255,255,0.04)" },
                    ticks: { color: "rgba(255,255,255,0.65)", font: { size: 11 } },
                },
                y: {
                    beginAtZero: true,
                    min: 0,
                    grid: { color: "rgba(255,255,255,0.06)" },
                    ticks: {
                        color: "rgba(255,255,255,0.6)",
                        font: { size: 11 },
                        callback: function (value) {
                            return Number(value).toLocaleString("fa-IR");
                        },
                    },
                },
            },
        },
    });
});
