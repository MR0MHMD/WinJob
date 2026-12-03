/* WinJob 360° Super-Platform Homepage v2.2 — Count-Up Counters, Live Constellation & Testimonials Switcher */
(() => {
    "use strict";

    const root = document.querySelector(".sh-root");
    if (!root) return;

    const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const isCoarsePointer = window.matchMedia("(pointer: coarse)").matches;

    // 1. Staggered Scroll Reveal
    if (!reduceMotion && "IntersectionObserver" in window) {
        root.classList.add("sh-motion");
        const revObs = new IntersectionObserver(
            (entries) => {
                let idx = 0;
                entries.forEach((entry) => {
                    if (!entry.isIntersecting) return;
                    const el = entry.target;
                    el.style.transitionDelay = `${Math.min(idx * 60, 200)}ms`;
                    el.classList.add("sh-in");
                    revObs.unobserve(el);
                    idx += 1;
                });
            },
            { threshold: 0.08, rootMargin: "0px 0px 30px 0px" }
        );
        root.querySelectorAll("[data-sh-reveal]").forEach((el) => revObs.observe(el));
    }

    // 2. Smooth 0 -> Real DB Value Count-Up Animation (5 Stats Cards)
    const countEls = Array.from(root.querySelectorAll("[data-sh-count-to]"));
    if (countEls.length) {
        const animateCount = (el) => {
            const target = Math.max(0, parseInt(el.getAttribute("data-sh-count-to") || "0", 10) || 0);
            const suffix = el.getAttribute("data-sh-suffix") || "";
            if (reduceMotion || target === 0) {
                el.textContent = target.toLocaleString("fa-IR") + suffix;
                return;
            }
            const duration = 1250;
            const startTs = performance.now();
            const step = (now) => {
                const t = Math.min(1, (now - startTs) / duration);
                // Ease-out cubic
                const eased = 1 - Math.pow(1 - t, 3);
                const val = Math.round(target * eased);
                el.textContent = val.toLocaleString("fa-IR") + suffix;
                if (t < 1) {
                    requestAnimationFrame(step);
                } else {
                    el.textContent = target.toLocaleString("fa-IR") + suffix;
                }
            };
            requestAnimationFrame(step);
        };

        if ("IntersectionObserver" in window) {
            const countObs = new IntersectionObserver(
                (entries) => {
                    entries.forEach((entry) => {
                        if (!entry.isIntersecting) return;
                        animateCount(entry.target);
                        countObs.unobserve(entry.target);
                    });
                },
                { threshold: 0.25 }
            );
            countEls.forEach((el) => countObs.observe(el));
        } else {
            countEls.forEach(animateCount);
        }
    }

    // 3. Desktop-only Spotlight Glow
    if (!reduceMotion && !isCoarsePointer) {
        root.querySelectorAll("[data-sh-spot]").forEach((card) => {
            card.addEventListener("pointermove", (e) => {
                const rect = card.getBoundingClientRect();
                card.style.setProperty("--mx", `${e.clientX - rect.left}px`);
                card.style.setProperty("--my", `${e.clientY - rect.top}px`);
            });
        });
    }

    // 4. Live Cycling Hero Constellation Satellites & Ticker (Active on BOTH Mobile & Desktop!)
    const sats = Array.from(root.querySelectorAll("[data-sh-sat]"));
    const tickerEl = document.getElementById("shConstTickerText");
    if (sats.length && !reduceMotion) {
        let cur = 0;
        const applySat = (idx) => {
            sats.forEach((s, i) => s.classList.toggle("is-highlighted", i === idx));
            if (tickerEl) {
                tickerEl.textContent = sats[idx].getAttribute("data-sh-ticker") || "";
            }
        };
        applySat(0);
        setInterval(() => {
            cur = (cur + 1) % sats.length;
            applySat(cur);
        }, 2600);
    }

    // 5. Revolutionary Interactive Brand Testimonials Switcher
    const testiStage = document.getElementById("shTestiStage");
    const testiTabs = Array.from(root.querySelectorAll("[data-sh-testi-tab]"));
    if (testiStage && testiTabs.length) {
        const logoImg = document.getElementById("shTestiLogo");
        const nameEl = document.getElementById("shTestiName");
        const roleEl = document.getElementById("shTestiRole");
        const metricEl = document.getElementById("shTestiMetric");
        const quoteEl = document.getElementById("shTestiQuote");

        const selectTab = (btn) => {
            testiTabs.forEach((t) => {
                const active = t === btn;
                t.classList.toggle("is-active", active);
                t.setAttribute("aria-selected", String(active));
            });

            const updateContent = () => {
                if (logoImg) {
                    logoImg.src = btn.getAttribute("data-logo") || "";
                    logoImg.alt = btn.getAttribute("data-name") || "";
                }
                if (nameEl) nameEl.textContent = btn.getAttribute("data-name") || "";
                if (roleEl) roleEl.textContent = btn.getAttribute("data-role") || "";
                if (metricEl) metricEl.textContent = btn.getAttribute("data-metric") || "";
                if (quoteEl) quoteEl.textContent = "«" + (btn.getAttribute("data-text") || "") + "»";
            };

            if (!reduceMotion) {
                testiStage.classList.add("is-switching");
                setTimeout(() => {
                    updateContent();
                    testiStage.classList.remove("is-switching");
                }, 150);
            } else {
                updateContent();
            }
        };

        testiTabs.forEach((btn) => {
            btn.addEventListener("click", () => selectTab(btn));
        });
    }
})();
