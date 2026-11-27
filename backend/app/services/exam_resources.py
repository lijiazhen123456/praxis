"""Search public indexes and return bounded excerpts for review and import."""

import os
import re
import subprocess
from html import unescape
from time import monotonic
from urllib.parse import urljoin, urlsplit
from xml.etree import ElementTree

import httpx
from bs4 import BeautifulSoup

from app.services.news import FeedTree


def clean(value):
    return " ".join(BeautifulSoup(unescape(value or ""), "html.parser").get_text(" ").split())


def search(query):
    items = []
    try:
        with httpx.Client(timeout=7, follow_redirects=False) as client:
            with client.stream(
                "GET", "https://cn.bing.com/search", params={"q": query, "format": "rss"}
            ) as response:
                response.raise_for_status()
                data = bytearray()
                for block in response.iter_bytes():
                    data.extend(block)
                    if len(data) > 300000:
                        raise ValueError("Search feed too large")
        tree = ElementTree.fromstring(data, parser=ElementTree.XMLParser(target=FeedTree()))
        seen = set()
        for entry in tree.findall("./channel/item"):
            url = (entry.findtext("link") or "").strip()
            parsed = urlsplit(url)
            title = clean(entry.findtext("title"))[:240]
            excerpt = clean(entry.findtext("description"))[:600]
            if (
                parsed.scheme == "https"
                and parsed.hostname
                and title
                and excerpt
                and url not in seen
            ):
                seen.add(url)
                items.append({"url": url, "title": title, "excerpt": excerpt})
        return {"status": "ready", "items": items[:8]}
    except (httpx.HTTPError, ElementTree.ParseError, ValueError):
        return {"status": "unavailable", "items": []}


IMAGE_TYPES = {"image/png", "image/jpeg", "image/webp"}
IMAGE_LIMIT = 4 * 1024 * 1024


def image_text(data, timeout=10):
    from app.services.common import fail

    if not (
        data.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff"))
        or data.startswith(b"RIFF")
        and data[8:12] == b"WEBP"
    ):
        fail("OCR_FORMAT", "请使用 PNG、JPEG 或 WebP 图片")
    try:
        result = subprocess.run(
            ["tesseract", "stdin", "stdout", "-l", os.getenv("PDF_OCR_LANG", "chi_sim+eng")],
            input=data,
            check=True,
            capture_output=True,
            timeout=timeout,
        )
    except (OSError, subprocess.SubprocessError):
        fail("IMAGE_OCR_FAILED", "图片识别失败，可裁剪为清晰的小图后重试")
    return re.sub(
        r"(?<=[\u3400-\u9fff]) +(?=[\u3400-\u9fff])",
        "",
        result.stdout.decode("utf-8", errors="replace"),
    ).strip()


def markdown_table(table):
    rows = []
    has_header = False
    for row in table.find_all("tr"):
        if row.find_parent("table") is not table:
            continue
        cells = row.find_all(("th", "td"), recursive=False)
        if cells:
            if not rows:
                has_header = any(cell.name == "th" for cell in cells)
            rows.append(
                [
                    " ".join(cell.stripped_strings)
                    .replace("\n", " ")
                    .replace("\\", "\\\\")
                    .replace("|", "\\|")
                    for cell in cells
                ]
            )
    if not rows:
        return ""
    width = max(map(len, rows))
    header = rows.pop(0) if has_header else [f"列 {index + 1}" for index in range(width)]

    def line(cells):
        return "| " + " | ".join([*cells, *([""] * (width - len(cells)))]) + " |"

    return "\n".join([line(header), line(["---"] * width), *(line(row) for row in rows)])


def article_markdown(html, url, read_image=None):
    from app.services.common import fail

    host = (urlsplit(url).hostname or "").casefold()
    soup = BeautifulSoup(html, "html.parser")
    article_title = soup.select_one("#activity-name, .rich_media_title")
    social_title = soup.find("meta", property="og:title")
    title = (
        clean(
            article_title.get_text()
            if article_title
            else social_title.get("content", "")
            if social_title
            else soup.title.get_text()
            if soup.title
            else host
        )[:140]
        or "网页资料"
    )
    article = (
        soup.select_one("#js_content, .rich_media_content")
        or soup.select_one("article")
        or soup.select_one("main, [role=main]")
    )
    if host == "mp.weixin.qq.com" and not article:
        if "完成验证后即可继续访问" in soup.get_text(" ", strip=True):
            fail(
                "WEB_VERIFICATION",
                "微信向服务器返回了验证页。请在能打开正文的浏览器用 Praxis 公众号剪藏，"
                "再点导入浏览器剪藏",
            )
        fail("WEB_EMPTY", "服务端没有收到公众号正文。可上传文章截图识别文字，或导入保存的 HTML")
    article = article or soup.body or soup
    for tag in article.select(
        "script,style,iframe,nav,header,footer,aside,form,noscript,a.headerlink"
    ):
        tag.decompose()
    for tag in article.find_all("br"):
        tag.replace_with("\n")
    blocks = {"h1", "h2", "h3", "h4", "h5", "h6", "p", "li", "pre", "table", "section"}
    lines = []
    for tag in article.find_all(list(blocks)):
        if tag.name == "section" and tag.find(list(blocks)):
            continue
        if tag.find_parent(["li", "pre", "table"]):
            continue
        if tag.name == "table":
            value = markdown_table(tag)
            if value:
                lines.append(value)
            continue
        parts = []
        for value in tag.strings:
            if value == "\n":
                parts.append("\n")
            elif value.strip():
                parts.append(value.strip())
        value = "  \n".join(" ".join(line.split()) for line in " ".join(parts).splitlines()).strip()
        if not value:
            continue
        if tag.name.startswith("h"):
            value = "#" * int(tag.name[1]) + " " + value
        elif tag.name == "li":
            value = "- " + value
        elif tag.name == "pre":
            value = "    " + tag.get_text().strip().replace("\n", "\n    ")
        lines.append(value)
    body = "\n\n".join(lines) or article.get_text("\n", strip=True)
    images = list(
        dict.fromkeys(
            urljoin(url, item.get("data-src") or item.get("src"))
            for item in article.find_all("img")
            if item.get("data-src") or item.get("src")
        )
    )
    recognized = []
    skipped = 0
    if read_image and images:
        from app.errors import AppError

        for index, source in enumerate(images[:8], 1):
            try:
                value = read_image(source)
            except (AppError, ValueError):
                value = ""
            if value:
                recognized.append(f"### 正文图片 {index}（OCR）\n\n{value}")
            else:
                skipped += 1
        skipped += max(0, len(images) - 8)
    if len(body.strip()) < 30 and not recognized:
        fail("WEB_EMPTY", "页面没有可提取的正文或图片文字，可上传文章截图识别")
    if recognized:
        body += "\n\n## 正文图片识别\n\n" + "\n\n".join(recognized)
    if skipped:
        body += f"\n\n> {skipped} 张正文图片未提取出文字，可上传相应截图补充。"
    return title, f"# {title}\n\n原始链接：{url}\n\n{body[:160000]}\n"


def article_with_ocr(html, url):
    deadline = monotonic() + 18

    def read_image(source):
        remaining = deadline - monotonic()
        if remaining <= 0:
            return ""
        content, _, _ = fetch_public_content(source, image=True, deadline=deadline)
        return image_text(content, timeout=max(0.1, min(8, deadline - monotonic())))

    return article_markdown(html, url, read_image)


def fetch_public_markdown(url):
    html, url, kind = fetch_public_content(url)
    if kind in {"text/html", "application/xhtml+xml"}:
        return article_with_ocr(html, url)
    from app.services.common import fail

    if len(html.strip()) < 30:
        fail("WEB_EMPTY", "没有提取到可读正文。可打开网页复制正文后导入")
    return urlsplit(
        url
    ).hostname, f"# {urlsplit(url).hostname}\n\n原始链接：{url}\n\n{html[:160000]}\n"


# Each request resolves and connects to the same public address; redirects are checked again.
def fetch_public_content(url, *, image=False, deadline=None):
    import http.client
    import ipaddress
    import socket

    from app.services.common import fail

    deadline = deadline or monotonic() + 18
    for _ in range(4):
        try:
            parts = urlsplit(url)
            if (
                parts.scheme not in {"http", "https"}
                or not parts.hostname
                or parts.username is not None
                or parts.password is not None
            ):
                fail("WEB_URL", "请输入无需登录的 HTTP 或 HTTPS 网页链接")
            port = 443 if parts.scheme == "https" else 80
            if parts.port not in {None, port}:
                fail("WEB_PORT", "网页链接只允许标准 HTTP 和 HTTPS 端口")
            host = parts.hostname.encode("idna").decode()
            if image and (
                parts.scheme != "https" or host not in {"mmbiz.qpic.cn", "mmbiz.qlogo.cn"}
            ):
                fail("WEB_IMAGE_HOST", "自动图片识别支持公众号图片，可上传其他图片截图")
            addresses = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
            ips = [ipaddress.ip_address(address[4][0]) for address in addresses]
            if not ips or any(not ip.is_global or ip.is_multicast or ip.is_reserved for ip in ips):
                fail("WEB_ADDRESS", "只支持公网网页")
            endpoint = addresses[0][4]
            remaining = deadline - monotonic()
            if remaining <= 0:
                raise TimeoutError
            cls = http.client.HTTPSConnection if port == 443 else http.client.HTTPConnection
            client = cls(host, port, timeout=min(5, remaining))
            client._create_connection = lambda _address, timeout, source_address=None: (
                socket.create_connection(
                    (endpoint[0], port),
                    timeout,
                    source_address,
                )
            )
            try:
                target = (parts.path or "/") + ("?" + parts.query if parts.query else "")
                accept = (
                    "image/png,image/jpeg,image/webp"
                    if image
                    else "text/html,text/plain,text/markdown"
                )
                client.request(
                    "GET",
                    target,
                    headers={
                        "User-Agent": "Praxis Learning/1.0",
                        "Accept": accept,
                        "Accept-Encoding": "identity",
                    },
                )
                response = client.getresponse()
                if response.status in {301, 302, 303, 307, 308} and response.getheader("Location"):
                    url = urljoin(url, response.getheader("Location"))
                    continue
                if response.status != 200:
                    fail("WEB_UNAVAILABLE", f"原网页返回 HTTP {response.status}，可手动粘贴正文")
                kind = response.headers.get_content_type()
                if kind not in (
                    IMAGE_TYPES
                    if image
                    else {"text/html", "application/xhtml+xml", "text/plain", "text/markdown"}
                ):
                    fail("WEB_FORMAT", "请提供网页链接；PDF、Word 等文件请下载后上传")
                if response.getheader("Content-Encoding", "identity").lower() != "identity":
                    fail("WEB_FORMAT", "网页响应格式不受支持，可手动粘贴正文")
                data = bytearray()
                while block := response.read1(65536):
                    data.extend(block)
                    if len(data) > (IMAGE_LIMIT if image else 2 * 1024 * 1024):
                        fail("WEB_SIZE", "网页超过 2 MB，可粘贴需要学习的正文")
                    if monotonic() > deadline:
                        raise TimeoutError
            finally:
                client.close()
            body = (
                bytes(data)
                if image
                else data.decode(
                    response.headers.get_content_charset() or "utf-8", errors="replace"
                )
            )
            return body, url, kind
        except (OSError, ValueError, http.client.HTTPException, LookupError):
            fail("WEB_UNAVAILABLE", "网页无法读取或响应超时，可手动粘贴正文")
    fail("WEB_REDIRECT", "网页重定向次数过多")
