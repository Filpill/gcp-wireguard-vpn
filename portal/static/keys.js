// Vim-style keys for the device list:
//   ↑ / k  previous device     ↓ / j  next device     Esc / q  close
// Selecting a device just follows its link (?d=<name>).
(() => {
  const links = [...document.querySelectorAll("#devices a")];
  if (!links.length) return;

  const current = links.findIndex((a) => a.getAttribute("aria-current") === "true");

  document.addEventListener("keydown", (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.target.closest("input, textarea, select")) return;

    let next = null;
    if (e.key === "ArrowDown" || e.key === "j") next = current < 0 ? 0 : Math.min(current + 1, links.length - 1);
    if (e.key === "ArrowUp" || e.key === "k") next = current < 0 ? links.length - 1 : Math.max(current - 1, 0);

    if (next !== null && next !== current) {
      e.preventDefault();
      window.location.href = links[next].href;
    } else if ((e.key === "Escape" || e.key === "q") && current >= 0) {
      e.preventDefault();
      window.location.href = "./";
    }
  });
})();

// Waybar clock (local time). Empty until JS runs, and hidden while empty.
(() => {
  const clock = document.getElementById("clock");
  if (!clock) return;
  const tick = () => {
    clock.textContent = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  };
  tick();
  setInterval(tick, 30000);
})();
