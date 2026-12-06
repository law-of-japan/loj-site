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

  // 共有: リンクをコピーする
  for (const btn of document.querySelectorAll("[data-copy]")) {
    btn.addEventListener("click", async () => {
      const out = btn.closest("[data-share]").querySelector(".copied");
      try {
        await navigator.clipboard.writeText(btn.dataset.copy);
        out.textContent = "コピーしました: " + btn.dataset.copy;
      } catch {
        out.textContent = btn.dataset.copy;
      }
    });
  }

  // 日付で引く: その日に施行されていた版（施行日がその日以前で最後の版）へ移る。
  // 文に出す日付は、ほかのページと同じ形（西暦に和暦を添える）のものを生成のときに埋め込む（data-first）
  const form = document.querySelector("[data-at]");
  if (form) {
    const table = JSON.parse(document.getElementById("at-table").textContent);
    const input = form.querySelector("input");
    const msg = form.querySelector(".at-msg");
    const go = (date, replace = false) => {
      let found = null;
      for (const [d, id] of table) if (d <= date) found = id;
      if (!found) {
        msg.textContent = "この日には、まだ法令が施行されていません（最初の版は" + form.dataset.first + "施行）。";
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
