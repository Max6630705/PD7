// زر عائم يظهر فوق الفيديو
const button = document.createElement("button");
const LABEL = "⬇ تحميل عبر Powerful Download";
button.textContent = LABEL;
button.style.cssText = "position:fixed;z-index:2147483647;display:none;background:#4a5563;color:#fff;border:0;border-radius:6px;padding:8px 14px;font:14px Segoe UI,sans-serif;cursor:pointer;direction:rtl";
let closed = "";

button.addEventListener("click", (event) => {
  event.stopPropagation();
  chrome.runtime.sendMessage("download", (ok) => {
    button.textContent = ok ? "✓ أُرسل إلى Powerful Download" : "✖ Powerful Download غير مشغل";
    setTimeout(() => { closed = location.href; button.style.display = "none"; button.textContent = LABEL; }, 2500);
  });
});

setInterval(() => {
  const video = [...document.querySelectorAll("video")].find((v) => {
    const r = v.getBoundingClientRect();
    return r.width > 250 && r.height > 140 && r.bottom > 50 && r.top < innerHeight;
  });
  if (!video || closed === location.href) { button.style.display = "none"; return; }
  // في وضع ملء الشاشة لا نعرض الزر
  if (document.fullscreenElement) { button.style.display = "none"; return; }
  if (!button.isConnected) document.documentElement.appendChild(button);
  const r = video.getBoundingClientRect();
  button.style.top = Math.max(r.top + 10, 10) + "px";
  button.style.left = Math.max(r.left + 10, 10) + "px";
  button.style.display = "block";
}, 1000);
