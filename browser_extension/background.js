const send = async (body) => {
  try { return (await fetch("http://127.0.0.1:8765/", { method: "POST", body })).ok; }
  catch (e) { return false; }
};
const badge = (text) => chrome.action.setBadgeText({ text });

chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.create({ id: "file", title: "تحميل عبر Powerful Download", contexts: ["link", "image", "audio", "video"] });
  chrome.contextMenus.create({ id: "video", title: "تحميل فيديو الصفحة عبر Powerful Download", contexts: ["page", "video"] });
});

chrome.contextMenus.onClicked.addListener(async (info) => {
  const body = info.menuItemId === "video" ? "video " + info.pageUrl : info.linkUrl || info.srcUrl;
  badge((await send(body)) ? "OK" : "X");
});

// الضغط على أيقونة الإضافة يوقف الالتقاط التلقائي أو يشغله
chrome.action.onClicked.addListener(async () => {
  const { off } = await chrome.storage.local.get("off");
  await chrome.storage.local.set({ off: !off });
  badge(off ? "ON" : "OFF");
});

chrome.downloads.onCreated.addListener(async (item) => {
  const url = item.finalUrl || item.url;
  const { off } = await chrome.storage.local.get("off");
  if (off || item.byExtensionId || item.incognito || item.state !== "in_progress" || !/^https?:/.test(url)) return;
  // لا نلغي تحميل المتصفح إلا بعد أن يستلمه البرنامج
  if (await send("auto " + url)) {
    await chrome.downloads.cancel(item.id);
    await chrome.downloads.erase({ id: item.id });
    badge("OK");
  }
});

chrome.runtime.onMessage.addListener((message, sender, reply) => {
  if (!sender.tab) return;
  send("video " + sender.tab.url).then((ok) => { badge(ok ? "OK" : "X"); reply(ok); });
  return true;
});
