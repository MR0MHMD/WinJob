/* WinJob Support Command Center v2 — Mobile Sidebar Toggle & Finance Charts */
document.addEventListener("DOMContentLoaded", function () {
    const sidebar = document.getElementById("spSidebar");
    const backdrop = document.getElementById("spBackdrop");
    const toggleBtn = document.getElementById("spSidebarToggle");
    const closeBtn = document.getElementById("spSidebarClose");

    function setDrawer(open) {
        if (!sidebar || !backdrop) return;
        sidebar.classList.toggle("open", open);
        backdrop.classList.toggle("show", open);
    }

    if (toggleBtn) toggleBtn.addEventListener("click", () => setDrawer(true));
    if (closeBtn) closeBtn.addEventListener("click", () => setDrawer(false));
    if (backdrop) backdrop.addEventListener("click", () => setDrawer(false));

    // Desktop Collapsible Sidebar (persisted in localStorage)
    const shell = document.getElementById("spShell");
    const desktopBtn = document.getElementById("spDesktopCollapse");
    const STORAGE_KEY = "wj_support_sidebar_collapsed";
    if (shell && localStorage.getItem(STORAGE_KEY) === "1") {
        shell.classList.add("is-collapsed");
    }
    if (desktopBtn && shell) {
        desktopBtn.addEventListener("click", function () {
            const collapsed = shell.classList.toggle("is-collapsed");
            localStorage.setItem(STORAGE_KEY, collapsed ? "1" : "0");
            window.dispatchEvent(new Event("resize"));
        });
    }


    // HQ / Finance 6-Month Chart
    const chartEl = document.getElementById("spRevenueChart");
    if (chartEl && typeof Chart !== "undefined") {
        let labels = [], datasets = [];
        try {
            labels = JSON.parse(chartEl.dataset.labels || "[]");
            datasets = JSON.parse(chartEl.dataset.datasets || "[]");
        } catch (e) {
            return;
        }
        new Chart(chartEl.getContext("2d"), {
            type: chartEl.dataset.chartType || "bar",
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
                        bodyColor: "rgba(255,255,255,0.88)",
                        borderColor: "rgba(253,86,49,0.45)",
                        borderWidth: 1,
                        callbacks: {
                            label: (c) => " " + c.dataset.label + ": " + Number(c.parsed.y || 0).toLocaleString("fa-IR") + " تومان",
                        },
                    },
                },
                scales: {
                    x: {
                        stacked: chartEl.dataset.stacked === "1",
                        grid: { color: "rgba(255,255,255,0.04)" },
                        ticks: { color: "rgba(255,255,255,0.65)", font: { size: 11 } },
                    },
                    y: {
                        stacked: chartEl.dataset.stacked === "1",
                        beginAtZero: true,
                        min: 0,
                        grid: { color: "rgba(255,255,255,0.06)" },
                        ticks: {
                            color: "rgba(255,255,255,0.6)",
                            font: { size: 11 },
                            callback: (v) => Number(v).toLocaleString("fa-IR"),
                        },
                    },
                },
            },
        });
    }
});
