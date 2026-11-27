const button = document.getElementById("capture");
const status = document.getElementById("status");

button.addEventListener("click", async () => {
  button.disabled = true;
  try {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (!tab?.id || new URL(tab.url).origin !== "https://mp.weixin.qq.com") {
      throw new Error("请先打开公众号文章。");
    }
    const [{ result }] = await chrome.scripting.executeScript({
      target: { tabId: tab.id },
      func: () => {
        if (location.origin !== "https://mp.weixin.qq.com") return null;
        const article = document.querySelector("#js_content, .rich_media_content");
        if (!article || !article.getClientRects().length) return null;
        const copy = article.cloneNode(true);
        copy.querySelectorAll("script, style, iframe, form").forEach(node => node.remove());
        const title = document.createElement("title");
        title.textContent = document.querySelector("#activity-name")?.textContent?.trim() || document.title;
        return { url: location.href, html: title.outerHTML + copy.outerHTML };
      },
    });
    if (!result) throw new Error("当前页没有显示文章正文，请打开能阅读全文的页面后重试。");
    if (new Blob([result.html]).size > 8 * 1024 * 1024) throw new Error("当前文章超过 8 MB。");
    await navigator.clipboard.writeText(JSON.stringify({ type: "praxis-wechat-article", ...result }));
    status.textContent = "已剪藏。回到 Praxis 学习资料，点「导入浏览器剪藏」。";
  } catch (error) {
    status.textContent = error.message;
  } finally {
    button.disabled = false;
  }
});
