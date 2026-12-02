/* Sakha site: stats, reviews, comments, likes, one-click install. Vanilla JS. */
(() => {
  "use strict";

  const $ = (sel) => document.querySelector(sel);
  const api = (path, opts) => fetch(path, opts).then(async (r) => {
    const data = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(data.error || `HTTP ${r.status}`);
    return data;
  });

  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));

  const stars = (n) => "★".repeat(n) + "☆".repeat(Math.max(0, 5 - n));

  /* ---------------------------------------------------------- meta */
  api("/api/meta").then((meta) => {
    $("#repo-link").href = meta.repo;
    $("#repo-link-2").href = meta.repo;
    const origin = location.origin.replace(/\/$/, "");
    const cmd = `powershell -c "irm ${origin}/install.ps1 | iex"`;
    document.querySelectorAll("#cmd-text, .card pre code").forEach((el) => {
      if (el.textContent.includes("SAKHA-SITE")) el.textContent = cmd;
    });
    const heroCmd = $("#cmd-text");
    if (heroCmd) heroCmd.textContent = cmd;
  }).catch(() => {});

  /* --------------------------------------------------------- stats */
  function loadStats() {
    api("/api/stats").then((s) => {
      $("#stat-reviews").textContent = s.reviews;
      $("#stat-comments").textContent = s.comments;
      $("#stat-likes").textContent = s.likes;
      $("#stat-rating").textContent = s.reviews ? `${s.average_rating.toFixed(1)} / 5` : "–";
    }).catch(() => {});
  }

  /* --------------------------------------------------------- likes */
  const liked = new Set(JSON.parse(localStorage.getItem("sakha-likes") || "[]"));

  function likeButton(kind, id, count) {
    const on = liked.has(`${kind}:${id}`);
    return `<button class="like${on ? " liked" : ""}" data-kind="${kind}" data-id="${id}">` +
           `<span class="heart">♥</span> <span class="n">${count}</span></button>`;
  }

  document.addEventListener("click", async (ev) => {
    const btn = ev.target.closest(".like");
    if (!btn) return;
    const kind = btn.dataset.kind;
    const id = btn.dataset.id;
    const key = `${kind}:${id}`;
    try {
      const res = await api(`/api/${kind === "review" ? "reviews" : "comments"}/${id}/like`,
                            { method: "POST" });
      btn.querySelector(".n").textContent = res.likes;
      if (res.counted) {
        liked.add(key);
        localStorage.setItem("sakha-likes", JSON.stringify([...liked]));
        btn.classList.add("liked");
      }
      loadStats();
    } catch (err) {
      btn.title = err.message;
    }
  });

  /* ------------------------------------------------------- reviews */
  let rating = 0;

  function paintStars(value) {
    document.querySelectorAll("#star-picker button").forEach((b) => {
      b.classList.toggle("on", Number(b.dataset.star) <= value);
    });
  }

  document.querySelectorAll("#star-picker button").forEach((b) => {
    b.addEventListener("click", () => {
      rating = Number(b.dataset.star);
      paintStars(rating);
    });
    b.addEventListener("mouseenter", () => paintStars(Number(b.dataset.star)));
  });
  const picker = $("#star-picker");
  if (picker) picker.addEventListener("mouseleave", () => paintStars(rating));

  function reviewCard(r) {
    return `<article class="item">
      <div class="top">
        <span class="who">${esc(r.name)}</span>
        <span class="score">${stars(r.rating)}</span>
        <span class="when">${esc(r.ago)}</span>
      </div>
      <p>${esc(r.text)}</p>
      ${likeButton("review", r.id, r.likes)}
    </article>`;
  }

  function loadReviews() {
    api("/api/reviews").then((d) => {
      $("#review-list").innerHTML = d.reviews.length
        ? d.reviews.map(reviewCard).join("")
        : `<p class="muted">Ekhono kono review nei — prothom ta tumi dao.</p>`;
    }).catch((e) => {
      $("#review-list").innerHTML = `<p class="muted">Reviews load holo na: ${esc(e.message)}</p>`;
    });
  }

  const reviewForm = $("#review-form");
  if (reviewForm) {
    reviewForm.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const msg = $("#review-msg");
      msg.className = "msg";
      msg.textContent = "posting…";
      const data = new FormData(reviewForm);
      try {
        const res = await api("/api/reviews", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            name: data.get("name") || "Anonymous",
            rating,
            text: data.get("text"),
          }),
        });
        msg.className = "msg ok";
        msg.textContent = "Dhonnobad! Review post hoye geche.";
        reviewForm.reset();
        rating = 0;
        paintStars(0);
        const list = $("#review-list");
        list.insertAdjacentHTML("afterbegin", reviewCard(res.review));
        loadStats();
      } catch (err) {
        msg.className = "msg err";
        msg.textContent = err.message;
      }
    });
  }

  /* ------------------------------------------------------ comments */
  function commentCard(c) {
    return `<article class="item">
      <div class="top">
        <span class="who">${esc(c.name)}</span>
        <span class="when">${esc(c.ago)}</span>
      </div>
      <p>${esc(c.text)}</p>
      ${likeButton("comment", c.id, c.likes)}
    </article>`;
  }

  function loadComments() {
    api("/api/comments").then((d) => {
      $("#comment-list").innerHTML = d.comments.length
        ? d.comments.map(commentCard).join("")
        : `<p class="muted">Ekhono kono comment nei — kichu jiggesh koro.</p>`;
    }).catch((e) => {
      $("#comment-list").innerHTML = `<p class="muted">Comments load holo na: ${esc(e.message)}</p>`;
    });
  }

  const commentForm = $("#comment-form");
  if (commentForm) {
    commentForm.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const msg = $("#comment-msg");
      msg.className = "msg";
      msg.textContent = "posting…";
      const data = new FormData(commentForm);
      try {
        const res = await api("/api/comments", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            name: data.get("name") || "Anonymous",
            text: data.get("text"),
          }),
        });
        msg.className = "msg ok";
        msg.textContent = "Comment post hoye geche.";
        commentForm.reset();
        $("#comment-list").insertAdjacentHTML("afterbegin", commentCard(res.comment));
        loadStats();
      } catch (err) {
        msg.className = "msg err";
        msg.textContent = err.message;
      }
    });
  }

  /* --------------------------------------------------------- install */
  const installBtn = $("#install-btn");
  if (installBtn) {
    installBtn.addEventListener("click", async () => {
      const cmd = $("#cmd-text").textContent;
      try {
        await navigator.clipboard.writeText(cmd);
        installBtn.textContent = "Command copied — paste in PowerShell";
        $("#install-note").textContent =
          "Windows key → type PowerShell → paste (Ctrl+V) → Enter. It installs itself and opens.";
      } catch {
        $("#install").scrollIntoView({ behavior: "smooth" });
        installBtn.textContent = "Copy the command below";
      }
      setTimeout(() => { installBtn.textContent = "One-click install"; }, 6000);
    });
  }

  const copyBtn = $("#copy-btn");
  if (copyBtn) {
    copyBtn.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText($("#cmd-text").textContent);
        copyBtn.textContent = "copied";
        setTimeout(() => { copyBtn.textContent = "copy"; }, 2000);
      } catch { /* ignore */ }
    });
  }

  /* ------------------------------------------------------------ go */
  loadStats();
  loadReviews();
  loadComments();
  setInterval(loadStats, 30000);
})();
