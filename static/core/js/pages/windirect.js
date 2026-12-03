/* انیمیشن‌های قوی، Spotlight تعقیب ماوس، افکت 3D Tilt و چرخه زنده وین دایرکت */
(() => {
    "use strict";

    const shells = document.querySelectorAll(".wd-shell");
    if (!shells.length) return;

    const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    // 1. Staggered Scroll Reveal
    if (!reduceMotion && "IntersectionObserver" in window) {
        shells.forEach((shell) => shell.classList.add("wd-motion-ready"));
        const observer = new IntersectionObserver(
            (entries) => {
                let batchIndex = 0;
                entries.forEach((entry) => {
                    if (!entry.isIntersecting) return;
                    const el = entry.target;
                    el.style.transitionDelay = `${Math.min(batchIndex * 70, 280)}ms`;
                    el.classList.add("wd-visible");
                    observer.unobserve(el);
                    batchIndex += 1;
                });
            },
            { threshold: 0.08, rootMargin: "0px 0px 40px 0px" }
        );
        document.querySelectorAll(".wd-shell [data-wd-reveal]").forEach((item) => observer.observe(item));
    }

    // 2. Mouse-Tracking Spotlight Glow on Cards
    if (!reduceMotion) {
        document.querySelectorAll("[data-wd-spot]").forEach((card) => {
            card.addEventListener("pointermove", (e) => {
                const rect = card.getBoundingClientRect();
                const x = e.clientX - rect.left;
                const y = e.clientY - rect.top;
                card.style.setProperty("--mx", `${x}px`);
                card.style.setProperty("--my", `${y}px`);
            });
        });

        // 3. Subtle 3D Perspective Tilt on Hero Stage Window
        document.querySelectorAll("[data-wd-tilt]").forEach((stage) => {
            const win = stage.querySelector(".wd-stage-window");
            if (!win) return;
            stage.addEventListener("pointermove", (e) => {
                const rect = stage.getBoundingClientRect();
                const nx = (e.clientX - rect.left) / rect.width - 0.5;
                const ny = (e.clientY - rect.top) / rect.height - 0.5;
                win.style.transform = `rotateY(${nx * 8}deg) rotateX(${-ny * 8}deg) translateZ(6px)`;
            });
            stage.addEventListener("pointerleave", () => {
                win.style.transform = "";
            });
        });
    }

    // 4. Auto-Cycling Live Engine Step Highlight in Hero Stage
    const liveStage = document.querySelector("[data-wd-live-cycle]");
    if (liveStage && !reduceMotion) {
        const steps = Array.from(liveStage.querySelectorAll("[data-wd-cycle-step]"));
        const statusEl = liveStage.querySelector("[data-wd-cycle-status]");
        const statusTexts = [
            "کامنت جدید زیر ریلز دریافت و در صف پردازش قرار گرفت",
            "کلیدواژه «قیمت» تطبیق یافت · پاسخ عمومی کامنت ارسال شد",
            "کارت ویترین محصول + دکمه فرم سفارش در دایرکت ارسال شد",
        ];
        let activeIdx = 0;
        if (steps.length) {
            setInterval(() => {
                activeIdx = (activeIdx + 1) % steps.length;
                steps.forEach((step, idx) => step.classList.toggle("is-active", idx === activeIdx));
                if (statusEl && statusTexts[activeIdx]) {
                    statusEl.textContent = statusTexts[activeIdx];
                }
            }, 2600);
        }
    }

    // 5. Interactive 4-Scenario Live Demo Simulator
    const demo = document.querySelector("[data-wd-demo]");
    if (!demo) return;

    const examples = {
        showcase: {
            triggerLabel: "کامنت مخاطب زیر ریلز",
            comment: "سلام، قیمت و عکس‌های این مدل رو می‌فرستید؟",
            condition: "قانون «قیمت» فعال شد · ارسال ویترین محصول",
            replyLabel: "پاسخ خودکار وین دایرکت در DM",
            response: "سلام دوست عزیز! کارت محصول همراه با قیمت، رنگ‌بندی و دکمه خرید مستقیم براتون ارسال شد.",
            actionText: "مشاهده ویترین و ثبت سفارش",
        },
        form: {
            triggerLabel: "پیام مخاطب در دایرکت",
            comment: "می‌خوام سفارش عمده ثبت کنم، چطور هماهنگ کنیم؟",
            condition: "قانون «سفارش» فعال شد · شروع فرم‌ساز تعاملی",
            replyLabel: "فرم هوشمند دریافت اطلاعات در DM",
            response: "حتماً! برای ثبت سریع سفارش، لطفاً نام و شماره تماستان را اینجا بفرستید تا همکاران ما تماس بگیرند.",
            actionText: "ورودی فرم ذخیره شد در داشبورد",
        },
        link: {
            triggerLabel: "کامنت زیر پست آموزشی",
            comment: "لینک دانلود فایل و دوره رو برام می‌فرستید؟",
            condition: "قانون «لینک» فعال شد · پاسخ کامنت + دایرکت",
            replyLabel: "ارسال لینک اختصاصی در DM",
            response: "سلام! لینک مستقیم دسترسی به فایل آموزشی براتون آماده شد؛ هر زمان آماده بودید روی دکمه زیر بزنید.",
            actionText: "دریافت فوری لینک دوره",
        },
        consult: {
            triggerLabel: "کامنت زیر ریلز معرفی خدمات",
            comment: "برای انتخاب پلن مناسب پیجم مشاوره می‌خوام.",
            condition: "قانون «مشاوره» فعال شد · هدایت به کارشناس",
            replyLabel: "پاسخ هوشمند وین دایرکت در DM",
            response: "خوشحالیم که همراه ما هستید! بفرمایید پیج شما در چه حوزه‌ای فعالیت می‌کند تا بهترین پیشنهاد را ارائه دهیم.",
            actionText: "شروع گفت‌وگوی هدفمند",
        },
    };

    const thread = demo.querySelector("[data-wd-thread]");
    const triggerEl = demo.querySelector("[data-wd-trigger-label]");
    const commentEl = demo.querySelector("[data-wd-comment]");
    const conditionEl = demo.querySelector("[data-wd-condition]");
    const replyEl = demo.querySelector("[data-wd-reply-label]");
    const responseEl = demo.querySelector("[data-wd-response]");
    const actionTextEl = demo.querySelector("[data-wd-action-text]");

    demo.querySelectorAll("[data-wd-variant]").forEach((button) => {
        button.addEventListener("click", () => {
            const key = button.getAttribute("data-wd-variant");
            const example = examples[key];
            if (!example) return;

            demo.querySelectorAll("[data-wd-variant]").forEach((tab) => {
                const active = tab === button;
                tab.classList.toggle("is-active", active);
                tab.setAttribute("aria-pressed", String(active));
            });

            const applyContent = () => {
                if (triggerEl) triggerEl.textContent = example.triggerLabel;
                if (commentEl) commentEl.textContent = example.comment;
                if (conditionEl) conditionEl.textContent = example.condition;
                if (replyEl) replyEl.textContent = example.replyLabel;
                if (responseEl) responseEl.textContent = example.response;
                if (actionTextEl) actionTextEl.textContent = example.actionText;
            };

            if (thread && !reduceMotion) {
                thread.classList.add("is-switching");
                setTimeout(() => {
                    applyContent();
                    thread.classList.remove("is-switching");
                }, 140);
            } else {
                applyContent();
            }
        });
    });
})();
