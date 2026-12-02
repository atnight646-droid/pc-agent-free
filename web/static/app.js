/* Sakha site - minimal: one install button, one copy button.
   The full page (reviews, comments, likes) is archived in docs/full-page.html
   and can be brought back together with docs/full-app.js. */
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

  const installBtn = $("#install-btn");
  if (installBtn) {
    installBtn.addEventListener("click", async () => {
      const copied = await copyCommand();
      const note = $("#install-note");
      installBtn.textContent = copied ? "Copied - paste it in PowerShell" : "Command selected - press Ctrl+C";
      if (note) {
        note.textContent = "Windows key → type PowerShell → Ctrl+V → Enter. It installs itself and opens.";
      }
      setTimeout(() => {
        installBtn.textContent = "Install on this PC";
        if (note) note.textContent = "Windows 10 / 11 · free for everyone · MIT licence";
      }, 8000);
    });
  }

  const copyBtn = $("#copy-btn");
  if (copyBtn) {
    copyBtn.addEventListener("click", async () => {
      await copyCommand();
      copyBtn.textContent = "copied";
      setTimeout(() => { copyBtn.textContent = "copy"; }, 2000);
    });
  }
})();
