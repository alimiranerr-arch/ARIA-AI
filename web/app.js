(() => {
  const button = document.getElementById("startButton");
  const toast = document.getElementById("toast");
  if (!button || !toast) return;
  let hideTimer;
  button.addEventListener("click", () => {
    toast.textContent = "ARIA'nın web temeli hazır. Yapay zekâ bağlantısı henüz geliştirilmedi.";
    toast.classList.add("visible");
    window.clearTimeout(hideTimer);
    hideTimer = window.setTimeout(() => toast.classList.remove("visible"), 4200);
  });
})();