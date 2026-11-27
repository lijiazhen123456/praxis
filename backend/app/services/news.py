import asyncio
from datetime import UTC
from email.utils import parsedate_to_datetime
from time import monotonic
from urllib.parse import urlsplit
from xml.etree import ElementTree

import httpx
from bs4 import BeautifulSoup

from app.services import shared_cache

FEEDS = (
    ("economy", "经济与金融", "美联储", "https://www.federalreserve.gov/feeds/press_all.xml"),
    ("ai", "AI 与模型", "OpenAI", "https://openai.com/news/rss.xml"),
    ("engineering", "开发工具", "GitHub", "https://github.blog/changelog/feed/"),
    ("data", "数据库", "PostgreSQL", "https://www.postgresql.org/news.rss"),
    ("growth", "工程与成长", "GitHub Engineering", "https://github.blog/engineering/feed/"),
)
MAX_FEED_BYTES = 2_000_000
CACHE_SECONDS = 900
_cache = {}


class FeedTree(ElementTree.TreeBuilder):
    def doctype(self, name, pubid, system):
        raise ValueError("Unexpected XML declaration")


def parse_feed(content: bytes):
    parser = ElementTree.XMLParser(target=FeedTree())
    items = {}
    for item in ElementTree.fromstring(content, parser=parser).findall("./channel/item"):
        title = " ".join((item.findtext("title") or "").split())
        link = (item.findtext("link") or "").strip()
        try:
            url = urlsplit(link)
            published = parsedate_to_datetime(item.findtext("pubDate") or "")
        except (ValueError, OverflowError):
            continue
        if not title or url.scheme != "https" or not url.hostname or published.tzinfo is None:
            continue
        items[link] = {
            "title": title[:300],
            "url": link,
            "published_at": published.astimezone(UTC),
        }
    return sorted(items.values(), key=lambda item: item["published_at"], reverse=True)[:6]


async def _topic(client, key, label, source, url, refresh=False):
    shared = await shared_cache.read("news:" + key)
    if shared and not refresh:
        return shared
    cached = _cache.get(key)
    if cached and monotonic() < cached[0] and not refresh:
        return cached[1]
    result = {"key": key, "label": label, "source": source, "items": [], "status": "unavailable"}
    try:
        async with asyncio.timeout(5), client.stream("GET", url) as response:
            response.raise_for_status()
            content = bytearray()
            async for block in response.aiter_bytes(chunk_size=65536):
                content.extend(block)
                if len(content) > MAX_FEED_BYTES:
                    raise ValueError("Feed too large")
        result.update(items=parse_feed(bytes(content)), status="ready")
    except (httpx.HTTPError, TimeoutError, ValueError, ElementTree.ParseError):
        if shared and shared.get("items"):
            result.update(items=shared["items"], status="stale")
        elif cached and cached[1]["items"]:
            result.update(items=cached[1]["items"], status="stale")
    ttl = CACHE_SECONDS if result["status"] == "ready" else 60
    _cache[key] = (monotonic() + ttl, result)
    await shared_cache.write("news:" + key, result, ttl)
    return result


async def latest_news(refresh=False):
    async with httpx.AsyncClient(follow_redirects=True, max_redirects=3) as client:
        return await asyncio.gather(*(_topic(client, *feed, refresh=refresh) for feed in FEEDS))


async def article_text(url: str) -> str:
    allowed_hosts = {urlsplit(feed[3]).hostname for feed in FEEDS}
    parsed = urlsplit(url)
    if (
        parsed.scheme != "https"
        or parsed.netloc not in allowed_hosts
        or parsed.query
        or parsed.fragment
        or not parsed.path.startswith(
            ("/index/", "/news/", "/about/news/", "/newsevents/", "/changelog/", "/engineering/")
        )
    ):
        raise ValueError("该链接不属于已支持的新闻来源")
    async with asyncio.timeout(12), httpx.AsyncClient(follow_redirects=False) as client:
        async with client.stream("GET", url) as response:
            response.raise_for_status()
            if "text/html" not in response.headers.get("content-type", "").lower():
                raise ValueError("来源未返回网页正文")
            body = bytearray()
            async for block in response.aiter_bytes(chunk_size=65536):
                body.extend(block)
                if len(body) > 4_000_000:
                    raise ValueError("来源页面过大")
    soup = BeautifulSoup(bytes(body), "html.parser")
    article = soup.select_one("article") or soup.select_one("main, #article")
    if article is None:
        raise ValueError("未找到来源正文")
    for node in article.select("script, style, nav, footer, aside, noscript, button"):
        node.decompose()
    blocks = article.select("h1, h2, h3, p, li, blockquote, pre, tr")
    block_ids = {id(block) for block in blocks}
    text = "\n\n".join(
        block.get_text(" ", strip=True)
        for block in blocks
        if block.get_text(strip=True)
        and not any(id(parent) in block_ids for parent in block.parents)
    )
    if len(text) < 180:
        raise ValueError("正文内容不足，来源可能限制访问")
    if len(text) > 31000:
        raise ValueError("正文超出当前分析容量，请打开原文分段提问")
    return text
