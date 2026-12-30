const send = async (body) => {
  try { return (await fetch("http://127.0.0.1:8765/", { method: "POST", body })).ok; }
  catch (e) { return false; }
};
const badge = (text) => browser.browserAction.setBadgeText({ text });

browser.runtime.onInstalled.addListener(() => {
  browser.contextMenus.create({ id: "file", title: "تحميل عبر Powerful Download", contexts: ["link", "image", "audio", "video"] });
  browser.contextMenus.create({ id: "video", title: "تحميل فيديو الصفحة عبر Powerful Download", contexts: ["page", "video"] });
});

browser.contextMenus.onClicked.addListener(async (info) => {
  const body = info.menuItemId === "video" ? "video " + info.pageUrl : info.linkUrl || info.srcUrl;
  badge((await send(body)) ? "OK" : "X");
});

// الضغط على أيقونة الإضافة يوقف الالتقاط التلقائي أو يشغله
browser.browserAction.onClicked.addListener(async () => {
  const { off } = await browser.storage.local.get("off");
  await browser.storage.local.set({ off: !off });
  badge(off ? "ON" : "OFF");
});

browser.downloads.onCreated.addListener(async (item) => {
  const url = item.finalUrl || item.url;
  const { off } = await browser.storage.local.get("off");
  if (off || item.byExtensionId || item.incognito || item.state !== "in_progress" || !/^https?:/.test(url)) return;
  // لا نلغي تحميل المتصفح إلا بعد أن يستلمه البرنامج
  if (await send("auto " + url)) {
    await browser.downloads.cancel(item.id);
    await browser.downloads.erase({ id: item.id });
    badge("OK");
  }
});

browser.runtime.onMessage.addListener((message, sender, reply) => {
  if (!sender.tab) return;
  send("video " + sender.tab.url).then((ok) => { badge(ok ? "OK" : "X"); reply(ok); });
  return true;
});
