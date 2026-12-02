/* Sakha site - one install button (a real download), plus a copy fallback. */
(() => {
  "use strict";

  const $ = (sel) => document.querySelector(sel);
  const origin = location.origin.replace(/\/$/, "");
  const cmd = `powershell -c "irm ${origin}/install.ps1 | iex"`;

  const cmdText = $("#cmd-text");
  if (cmdText) cmdText.textContent = cmd;

  fetch("/api/meta")
    .then((r) => r.json())
    .then((meta) => {
      const link = $("#repo-link");
      if (link && meta.repo) link.href = meta.repo;
    })
    .catch(() => {});

  async function copyCommand() {
    try {
      await navigator.clipboard.writeText(cmd);
      return true;
    } catch {
      const box = $("#cmd-text");
      if (box) {
        const range = document.createRange();
        range.selectNodeContents(box);
        const sel = window.getSelection();
        sel.removeAllRanges();
        sel.addRange(range);
      }
      return false;
    }
  }

  const copyBtn = $("#copy-btn");
  if (copyBtn) {
    copyBtn.addEventListener("click", async () => {
      await copyCommand();
      copyBtn.textContent = "copied";
      setTimeout(() => { copyBtn.textContent = "copy"; }, 2000);
    });
  }

  const installBtn = $("#install-btn");
  if (installBtn) {
    installBtn.addEventListener("click", () => {
      const note = $("#install-note");
      if (note) {
        note.textContent = "Downloading SakhaSetup.exe — double-click it when it lands.";
        setTimeout(() => {
          note.textContent = "Windows 10 / 11 · one file · free for everyone · MIT licence";
        }, 6000);
      }
    });
  }
})();
