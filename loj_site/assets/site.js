(() => {
  // 畳んだ中を指すリンク（#…）で来たら、その折りたたみを開く
  const reveal = () => {
    if (!location.hash) return;
    let id;
    try { id = decodeURIComponent(location.hash.slice(1)); } catch { return; }
    const el = document.getElementById(id);
    if (!el) return;
    for (let d = el.closest("details"); d; d = d.parentElement.closest("details")) d.open = true;
    el.scrollIntoView();
  };
  reveal();
  window.addEventListener("hashchange", reveal);

  // 全文で、今読んでいる分類（編・章・節等）を帯に出す（docs/policy.md「編・章・節」）。
  // どの分類にいるかは生成器が見出しのdata-trailに書く（その見出しの所から今いる分類の見出しのid。空は分類の外）。
  // ここでは、上のバーの下を最後に過ぎた見出しを引き、そのidの見出しの文字をそのまま並べるだけにする
  const band = document.querySelector("[data-division-band]");
  if (band) {
    const trail = band.querySelector(".division-band-trail");
    let pop = band.querySelector("[popover]");
    if (pop && !("popover" in HTMLElement.prototype)) {   // ポップオーバーのないブラウザでは、一覧のボタンを出さない
      band.querySelector("[popovertarget]").remove();
      pop.remove();
      pop = null;
    }
    const isOpen = () => !!pop && pop.matches(":popover-open");
    const links = pop ? [...pop.querySelectorAll("a[href^='#']")] : [];
    const marks = [...document.querySelectorAll(".law-text [data-trail]")];
    const root = document.documentElement;
    const texts = [...document.querySelectorAll(".law-text")];
    let table = [];   // [文書の上端からの位置, 見出し]。位置の順
    let end = Infinity;   // 全文の終わりの位置。過ぎたら帯を出さない（出典等は分類の中でない）
    let shown;        // 今出している見出し（未定はundefined、帯を出さないときはnull）
    // 畳んだ<details>の中か。今のChromiumでは閉じた中身がdisplay:noneでなくcontent-visibility:hiddenになり、
    // getClientRectsでは見分けられないので、checkVisibilityのあるブラウザではそれによる
    const hidden = (el) => (el.checkVisibility ? !el.checkVisibility() : !el.getClientRects().length);
    const measure = () => {
      table = [];
      for (const el of marks) {
        if (hidden(el)) continue;
        table.push([el.getBoundingClientRect().top + window.scrollY, el]);
      }
      table.sort((a, b) => a[0] - b[0]);
      end = Math.max(...texts.map((t) => t.getBoundingClientRect().bottom + window.scrollY));
    };
    // 見出しを過ぎたとみなす線: バーと帯の下（scroll-padding-topと同じ）。リンクで飛んだ先の見出しは過ぎたものとする
    const line = () => parseFloat(getComputedStyle(root).scrollPaddingTop) + 2;
    const show = (el) => {
      if (el === shown) return;
      shown = el;
      const ids = el ? el.dataset.trail.split(" ").filter(Boolean) : [];
      const heads = ids.map((id) => document.getElementById(id)).filter(Boolean);
      trail.replaceChildren(...heads.map((h) => {
        const s = document.createElement("span");
        s.textContent = h.textContent;
        return s;
      }));
      band.hidden = !heads.length;
      if (!heads.length && isOpen()) pop.hidePopover();
      const inner = heads.length ? "#" + heads[heads.length - 1].id : null;
      for (const a of links) {
        if (a.getAttribute("href") === inner) a.setAttribute("aria-current", "location");
        else a.removeAttribute("aria-current");
      }
    };
    const update = () => {
      const y = window.scrollY + line();
      let lo = 0, hi = table.length;   // 位置がy以下の最後の見出しを二分探索で引く
      while (lo < hi) {
        const mid = (lo + hi) >> 1;
        if (table[mid][0] <= y) lo = mid + 1; else hi = mid;
      }
      show(lo && y < end ? table[lo - 1][1] : null);
    };
    let queued = false;
    const schedule = (remeasure) => {
      if (remeasure) table = null;
      if (queued) return;
      queued = true;
      requestAnimationFrame(() => {
        queued = false;
        if (!table) measure();
        update();
      });
    };
    root.classList.add("has-division-band");   // 帯の高さをscroll-padding-topに足す
    measure();
    update();
    window.addEventListener("scroll", () => schedule(false), { passive: true });
    window.addEventListener("resize", () => schedule(true));
    // <details>の開け閉め、字の読み込み等で位置が変わったら表を作り直す
    if ("ResizeObserver" in window) {
      const ro = new ResizeObserver(() => schedule(true));
      for (const t of texts) ro.observe(t);
    }
    document.addEventListener("toggle", () => schedule(true), true);
    for (const a of links) a.addEventListener("click", () => { if (isOpen()) pop.hidePopover(); });
    // 一覧を開いたら、今いる分類が見えるところまで一覧を送る
    if (pop) pop.addEventListener("toggle", (e) => {
      const a = e.newState === "open" && pop.querySelector("a[aria-current]");
      if (a) pop.scrollTop = a.offsetTop - pop.clientHeight / 2;
    });
  }

  // 作り直しが止まった・遅れたときの知らせ（docs/policy.md「今の版」）。
  // ページを作った時点でまだ施行されていなかった版（data-from）のうち、日本時間の今日までに施行日が来たものを並べる
  const pending = document.querySelector("[data-pending]");
  if (pending) {
    const parts = Object.fromEntries(new Intl.DateTimeFormat("en-US", {
      timeZone: "Asia/Tokyo", year: "numeric", month: "2-digit", day: "2-digit",
    }).formatToParts(new Date()).map((p) => [p.type, p.value]));
    const today = `${parts.year}-${parts.month}-${parts.day}`;
    const due = [...pending.querySelectorAll("[data-from]")].filter((li) => li.dataset.from <= today);
    for (const li of due) li.hidden = false;
    pending.hidden = !due.length;
    // 施行日が来たのがこのページの版だけなら、「その後に施行された改正」でなく、この版が施行されたことを見出しにする
    if (due.length && due.every((li) => "self" in li.dataset)) {
      for (const h of pending.querySelectorAll("[data-pending-head]")) h.hidden = h.dataset.pendingHead !== "self";
    }
  }

  // 共有: リンクをコピーする（docs/policy.md「リンクのコピー」）。
  // コピーできたら、ボタンの見た目をしばらく替え（data-copied）、読み上げにだけ文で知らせる。
  // できなければ、選んで写せるようにURLを出す（data-failed）
  for (const share of document.querySelectorAll("[data-share]")) {
    const out = share.querySelector(".copied");
    let timer;
    const reset = () => {
      clearTimeout(timer);
      for (const b of share.querySelectorAll("[data-copied]")) b.removeAttribute("data-copied");
      out.removeAttribute("data-failed");
      out.textContent = "";
    };
    for (const btn of share.querySelectorAll("[data-copy]")) {
      btn.addEventListener("click", async () => {
        let ok = true;
        try {
          await navigator.clipboard.writeText(btn.dataset.copy);
        } catch {
          ok = false;
        }
        reset();
        if (ok) {
          btn.setAttribute("data-copied", "");
          out.textContent = "コピーしました";
          timer = setTimeout(reset, 2000);
        } else {
          const url = document.createElement("span");
          url.className = "copy-url";
          url.textContent = btn.dataset.copy;
          out.setAttribute("data-failed", "");
          out.append("コピーできませんでした: ", url);
        }
      });
    }
  }

  // 日付で引く: その日に施行されていた版（施行日がその日以前で最後の版）へ移る。
  // その版の本文を収録していなければ（表の4つ目が施行日）、手前の版へ移らず、そう示す（docs/policy.md「本文のない版」）。
  // 文に出す日付は、ほかのページと同じ形（西暦に和暦を添える）のものを生成のときに埋め込む（data-first、data-end-text、表の4つ目）。
  // 効力が終わった日（data-end）以後は、最後の版へ移らず、効力がないことを示す。適用に特別の定めがある法令では、
  // 効力がないとは言わず、終わり方（data-end-state）を示す（docs/policy.md「効力のない法令」）
  const form = document.querySelector("[data-at]");
  if (form) {
    const table = JSON.parse(document.getElementById("at-table").textContent);
    const input = form.querySelector("input");
    const msg = form.querySelector(".at-msg");
    const go = (date, replace = false) => {
      if (form.dataset.end && date >= form.dataset.end) {
        msg.textContent = "この日には、この法令" + (form.dataset.endState ? "は" + form.dataset.endState : "の効力はありません") + "（" + form.dataset.endText + "）。";
        return false;
      }
      let found = null, gap = null;
      for (const [d, id, , absent] of table) if (d <= date) { found = id; gap = absent || null; }
      if (!found) {
        msg.textContent = "この日には、まだ法令が施行されていません（最初の版は" + form.dataset.first + "施行）。";
        return false;
      }
      if (gap) {
        msg.textContent = "この日の条文は掲載していません（" + gap + "施行の改正の本文を収録していません）。";
        return false;
      }
      const to = form.dataset.base + found + "/";
      if (replace) location.replace(to); else location.href = to;
      return true;
    };
    const q = new URLSearchParams(location.search).get("date");
    if (q && /^\d{4}-\d{2}-\d{2}$/.test(q)) { input.value = q; go(q, true); }
    form.addEventListener("submit", (e) => {
      e.preventDefault();
      if (input.value) go(input.value);
    });
  }
})();
