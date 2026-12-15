
// Aura Design local shortcut v1
(() => {
  if (location.protocol !== "http:" ||
      !["localhost", "127.0.0.1"].includes(location.hostname)) return;
  function adjustShortcut() {
    for (const link of document.querySelectorAll('.app-sidebar a[target="_blank"]')) {
      if (link.textContent.includes("Aura Design") &&
          link.hostname.endsWith(".ts.net") && link.port === "9443") {
        link.href = "http://localhost:5050/";
      }
    }
  }
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", adjustShortcut);
  } else {
    adjustShortcut();
  }
})();
