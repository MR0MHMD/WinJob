(function () {
  "use strict";

  const progressFill = document.getElementById("wjReadingProgress");
  const sideProgressPct = document.getElementById("wjSideProgressPct");
  const sideProgressBar = document.getElementById("wjSideProgressBar");
  const articleBody = document.getElementById("wjArticleBody");

  if (articleBody && (progressFill || sideProgressPct || sideProgressBar)) {
    const updateProgress = () => {
      const rect = articleBody.getBoundingClientRect();
      const total = Math.max(1, articleBody.offsetHeight - window.innerHeight * 0.55);
      const passed = Math.min(total, Math.max(0, -rect.top + 120));
      const pct = Math.round((passed / total) * 100);
      if (progressFill) progressFill.style.width = `${pct}%`;
      if (sideProgressBar) sideProgressBar.style.width = `${pct}%`;
      if (sideProgressPct) sideProgressPct.textContent = `${pct}٪`;
    };
    window.addEventListener("scroll", updateProgress, { passive: true });
    window.addEventListener("resize", updateProgress, { passive: true });
    updateProgress();
  }

  const scrollTopBtn = document.getElementById("wjScrollTopBtn");
  scrollTopBtn?.addEventListener("click", () => {
    window.scrollTo({ top: 0, behavior: "smooth" });
  });

  const tocCard = document.getElementById("wjTocCard");
  const tocList = document.getElementById("wjTocList");
  if (articleBody && tocCard && tocList) {
    const headings = Array.from(articleBody.querySelectorAll("h2, h3"));
    if (headings.length >= 2) {
      tocCard.classList.remove("d-none");
      const links = [];
      headings.forEach((h, idx) => {
        if (!h.id) h.id = `sec-${idx + 1}`;
        const a = document.createElement("a");
        a.href = `#${h.id}`;
        a.textContent = h.textContent.trim();
        a.className = `wj-toc-link ${h.tagName.toLowerCase() === "h3" ? "is-h3" : ""}`;
        tocList.appendChild(a);
        links.push({ id: h.id, el: a });
      });

      if ("IntersectionObserver" in window) {
        const obs = new IntersectionObserver(
          (entries) => {
            entries.forEach((entry) => {
              if (entry.isIntersecting) {
                links.forEach((item) => item.el.classList.toggle("is-active", item.id === entry.target.id));
              }
            });
          },
          { rootMargin: "-90px 0px -65% 0px", threshold: 0 }
        );
        headings.forEach((h) => obs.observe(h));
      }
    }
  }

  if (articleBody) {
    articleBody.querySelectorAll("pre").forEach((pre) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "wj-code-copy-btn";
      btn.textContent = "کپی";
      btn.addEventListener("click", () => {
        const code = pre.querySelector("code");
        const text = (code ? code.innerText : pre.innerText).trim();
        navigator.clipboard?.writeText(text).then(() => {
          btn.textContent = "کپی شد ✓";
          setTimeout(() => (btn.textContent = "کپی"), 1600);
        });
      });
      pre.appendChild(btn);
    });
  }

  const lightbox = document.getElementById("wjLightbox");
  const lightboxImg = document.getElementById("wjLightboxImg");
  const lightboxCaption = document.getElementById("wjLightboxCaption");
  const lightboxClose = document.getElementById("wjLightboxClose");
  if (articleBody && lightbox && lightboxImg) {
    const closeBox = () => {
      lightbox.classList.remove("is-open");
      lightbox.setAttribute("aria-hidden", "true");
    };
    articleBody.querySelectorAll("img").forEach((img) => {
      img.addEventListener("click", () => {
        lightboxImg.src = img.src;
        lightboxImg.alt = img.alt || "";
        if (lightboxCaption) lightboxCaption.textContent = img.alt || "";
        lightbox.classList.add("is-open");
        lightbox.setAttribute("aria-hidden", "false");
      });
    });
    lightboxClose?.addEventListener("click", closeBox);
    lightbox.addEventListener("click", (e) => {
      if (e.target === lightbox) closeBox();
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") closeBox();
    });
  }

  document.querySelectorAll("[data-copy-link]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const url = btn.getAttribute("data-copy-link") || window.location.href;
      navigator.clipboard?.writeText(url).then(() => {
        const icon = btn.querySelector("i");
        if (icon) icon.className = "bi bi-check2";
        setTimeout(() => {
          if (icon) icon.className = "bi bi-link-45deg";
        }, 1800);
      });
    });
  });

  const commentsSection = document.getElementById("comments");
  const commentForm = document.getElementById("wjCommentForm");
  const commentList = document.getElementById("wjCommentsList");
  const replyBanner = document.getElementById("wjReplyBanner");
  const replyTargetName = document.getElementById("wjReplyTargetName");
  const cancelReplyBtn = document.getElementById("wjCancelReplyBtn");
  const statusEl = document.getElementById("wjCommentStatus");
  const submitBtn = document.getElementById("wjCommentSubmitBtn");

  if (commentsSection && commentForm && commentList) {
    const urlTpl = commentsSection.getAttribute("data-comment-url-tpl") || "";
    let activeParentId = 0;

    const escapeHtml = (str) =>
      String(str || "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");

    const resetReply = () => {
      activeParentId = 0;
      replyBanner?.classList.add("d-none");
    };

    cancelReplyBtn?.addEventListener("click", resetReply);

    commentList.addEventListener("click", (e) => {
      const btn = e.target.closest(".wj-comment-reply-btn");
      if (!btn) return;
      activeParentId = parseInt(btn.getAttribute("data-reply-id") || "0", 10) || 0;
      if (replyTargetName) replyTargetName.textContent = btn.getAttribute("data-reply-name") || "";
      replyBanner?.classList.remove("d-none");
      commentForm.scrollIntoView({ behavior: "smooth", block: "center" });
      commentForm.querySelector("textarea")?.focus();
    });

    commentForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const textarea = commentForm.querySelector("textarea");
      const textVal = (textarea?.value || "").trim();
      if (textVal.length < 3) {
        if (statusEl) {
          statusEl.textContent = "لطفاً حداقل ۳ کاراکتر بنویسید.";
          statusEl.className = "wj-comment-status is-err";
        }
        return;
      }

      const targetUrl = urlTpl.replace(/\/0$/, `/${activeParentId}`);
      const fd = new FormData(commentForm);
      if (submitBtn) submitBtn.disabled = true;
      if (statusEl) {
        statusEl.textContent = "در حال ثبت دیدگاه...";
        statusEl.className = "wj-comment-status";
      }

      try {
        const res = await fetch(targetUrl, {
          method: "POST",
          body: fd,
          headers: { "X-Requested-With": "XMLHttpRequest" },
        });
        const data = await res.json();
        if (!res.ok || !data.ok) {
          throw new Error(data.message || "خطا در ثبت دیدگاه.");
        }

        const c = data.comment;
        const avatarHtml = c.avatar_url
          ? `<img src="${escapeHtml(c.avatar_url)}" alt="${escapeHtml(c.display_name)}" />`
          : `<i class="bi bi-person-fill"></i>`;
        const safeBody = escapeHtml(c.content).replace(/\n/g, "<br>");

        document.getElementById("wjCommentsEmpty")?.remove();

        if (c.parent_id) {
          const repliesWrap = commentList.querySelector(`[data-replies-for="${c.parent_id}"]`);
          if (repliesWrap) {
            const div = document.createElement("div");
            div.className = "wj-reply-item";
            div.innerHTML = `
              <div class="wj-comment-author">
                <span class="wj-comment-avatar is-sm">${avatarHtml}</span>
                <div><strong>${escapeHtml(c.display_name)}</strong><time>${escapeHtml(c.created_at)}</time></div>
              </div>
              <p class="wj-comment-body">${safeBody}</p>`;
            repliesWrap.appendChild(div);
          }
        } else {
          const item = document.createElement("div");
          item.className = "wj-comment-item";
          item.setAttribute("data-comment-id", String(c.id));
          item.innerHTML = `
            <div class="wj-comment-header">
              <div class="wj-comment-author">
                <span class="wj-comment-avatar">${avatarHtml}</span>
                <div><strong>${escapeHtml(c.display_name)}</strong><time>${escapeHtml(c.created_at)}</time></div>
              </div>
              <button type="button" class="wj-comment-reply-btn" data-reply-id="${c.id}" data-reply-name="${escapeHtml(c.display_name)}">
                <i class="bi bi-reply-fill"></i> پاسخ
              </button>
            </div>
            <p class="wj-comment-body">${safeBody}</p>
            <div class="wj-comment-replies" data-replies-for="${c.id}"></div>`;
          commentList.prepend(item);
        }

        const countTop = document.getElementById("wjCommentCountTop");
        const countHead = document.getElementById("wjCommentCountHead");
        const countSide = document.getElementById("wjCommentCountSide");
        if (countTop) countTop.textContent = String(data.comments_count);
        if (countHead) countHead.textContent = String(data.comments_count);
        if (countSide) countSide.textContent = String(data.comments_count);

        if (textarea) textarea.value = "";
        resetReply();
        if (statusEl) {
          statusEl.textContent = data.message || "دیدگاه شما منتشر شد.";
          statusEl.className = "wj-comment-status is-ok";
        }
      } catch (err) {
        if (statusEl) {
          statusEl.textContent = err.message || "خطا در ارتباط با سرور.";
          statusEl.className = "wj-comment-status is-err";
        }
      } finally {
        if (submitBtn) submitBtn.disabled = false;
      }
    });
  }
})();
