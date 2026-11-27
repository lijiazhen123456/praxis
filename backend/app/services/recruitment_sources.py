"""Bounded public official recruitment connectors. No login or challenge bypass."""

import hashlib
import json
import re
import ssl
from datetime import UTC, datetime
from html import unescape
from time import monotonic
from urllib.parse import urlsplit

import httpx
from bs4 import BeautifulSoup

PRIORITY_BANKS = (
    ("icbc", "工商银行", "https://job.icbc.com.cn/"),
    ("abc", "农业银行", "https://career.abchina.com.cn/"),
    ("boc", "中国银行", "https://www.boc.cn/aboutboc/bi4/index.html"),
    ("ccb", "建设银行", "https://job.ccb.com/"),
    ("spdb", "浦发银行", "https://job.spdb.com.cn/socialJob"),
    ("bocom", "交通银行", "https://job.bankcomm.com/queryPosition.do"),
    ("psbc", "邮储银行", "https://www.psbc.com/cn/gyyc/rczp/"),
    ("cmb", "招商银行", "https://career.cmbchina.com/"),
)

SOURCES = {
    **{
        key: {
            "label": f"{company} · 官网招聘",
            "company": company,
            "url": url,
            "sector": "bank",
            "mode": "public" if key == "spdb" else "manual",
            "priority_bank": True,
        }
        for key, company, url in PRIORITY_BANKS
    },
    "baidu": {
        "label": "百度 · 官网社会招聘",
        "sector": "tech",
        "company": "百度",
        "url": "https://talent.baidu.com/jobs/social-list",
        "mode": "public",
    },
    "citics": {
        "label": "中信证券 · 总部社会招聘",
        "sector": "securities",
        "company": "中信证券",
        "url": "https://careers.citics.com/social/headquarters",
        "mode": "public",
    },
    "hongde": {
        "label": "泓德基金 · 官网招聘",
        "sector": "fund",
        "company": "泓德基金",
        "url": "https://www.hongdefund.com/aboutus/job/index.html",
        "mode": "public",
    },
    "monzo": {
        "label": "Monzo 银行 · 国际岗位",
        "sector": "bank",
        "company": "Monzo",
        "url": "https://monzo.com/careers",
        "mode": "public",
    },
    "stripe": {
        "label": "Stripe · 国际金融科技岗位",
        "sector": "fintech",
        "company": "Stripe",
        "url": "https://stripe.com/jobs",
        "mode": "public",
    },
    "boss": {
        "label": "BOSS直聘 · 原文导入",
        "sector": "fintech",
        "company": "用户填写",
        "url": "https://www.zhipin.com/",
        "mode": "manual",
    },
}
TECH = re.compile(
    r"技术|开发|工程|算法|量化|科技|数据|运维|信息|安全|engineer|developer|data|machine|security|infrastructure|technical|research|platform|solutions",
    re.I,
)
MAX_BYTES = 8 * 1024 * 1024


class SourceUnavailable(ValueError):
    pass


def clean(value, maximum=18000):
    return BeautifulSoup(unescape(value or ""), "html.parser").get_text("\n", strip=True)[:maximum]


def timestamp(value):
    if not value:
        return None
    try:
        result = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return result.replace(tzinfo=UTC) if result.tzinfo is None else result.astimezone(UTC)
    except ValueError:
        return None


def expiry(value):
    if value and re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(value)):
        from datetime import time
        from zoneinfo import ZoneInfo

        try:
            return datetime.combine(
                datetime.fromisoformat(str(value)).date(),
                time.max,
                tzinfo=ZoneInfo("Asia/Shanghai"),
            ).astimezone(UTC)
        except ValueError:
            return None
    return timestamp(value)


def safe_url(value):
    parts = urlsplit(value)
    if (
        parts.scheme not in {"http", "https"}
        or not parts.hostname
        or parts.username
        or parts.password
    ):
        raise ValueError("需要有效的公开HTTP(S)原文链接")
    if len(value) > 1200:
        raise ValueError("链接过长")
    return value


def read(client, url, **kwargs):
    with client.stream("POST" if kwargs else "GET", url, **kwargs) as response:
        response.raise_for_status()
        data = bytearray()
        for block in response.iter_bytes():
            data.extend(block)
            if len(data) > MAX_BYTES:
                raise SourceUnavailable("来源内容超过8MB上限")
        return bytes(data)


def greenhouse(client, board):
    import json

    body = json.loads(
        read(client, f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true")
    )
    if not isinstance(body.get("jobs"), list):
        raise SourceUnavailable("官网岗位结构变化")
    result = []
    for job in body["jobs"]:
        if not TECH.search(job.get("title", "")):
            continue
        result.append(
            {
                "external_id": str(job["id"]),
                "title": job["title"][:200],
                "company": SOURCES[board]["company"],
                "sector": SOURCES[board]["sector"],
                "location": (job.get("location", {}).get("name") or "未注明")[:200],
                "url": safe_url(job["absolute_url"]),
                "content": clean(job.get("content", "")),
                "published_at": timestamp(job.get("first_published") or job.get("updated_at")),
                "date_kind": "published" if job.get("first_published") else "updated",
                "expires_at": None,
            }
        )
        if len(result) >= 100:
            break
    return result


def citics(client):
    import json

    data = json.loads(
        read(
            client,
            "https://global-kong.citics.com/api/v1/recruit/getPositionList",
            data={
                "sysNo": "CSE001",
                "recruitType": "05",
                "deptype": "Headquarter",
                "positionName": "",
                "pageSize": 50,
                "pageNo": 1,
            },
        )
    )
    if data.get("errorCode") != 0 or not isinstance(data.get("positionList"), list):
        raise SourceUnavailable("证券官网公开查询暂不可用")
    result = []
    for job in data["positionList"][:50]:
        title = job.get("positionName", "")
        if not title or not TECH.search(title):
            continue
        text = clean(
            "\n".join(
                [
                    job.get("deptName", ""),
                    job.get("positionDesc", ""),
                    job.get("positionRequirement", ""),
                ]
            )
        )
        result.append(
            {
                "external_id": str(job["positionNo"]),
                "title": title[:200],
                "company": "中信证券",
                "sector": "securities",
                "location": (job.get("workplace") or "未注明")[:200],
                "url": SOURCES["citics"]["url"],
                "content": text,
                "published_at": None,
                "date_kind": "unknown",
                "expires_at": expiry(job.get("reqendDate")),
            }
        )
    return result


def hongde(client):
    soup = BeautifulSoup(read(client, SOURCES["hongde"]["url"]), "html.parser")
    result = []
    for link in soup.select("a[onclick]"):
        ids = re.findall(r"'([a-f0-9]{32})'", link.get("onclick", ""))
        if not ids or not link.get("onclick", "").startswith("showContentDetail"):
            continue
        title = link.get_text(" ", strip=True)
        if not TECH.search(title):
            continue
        detail = soup.find(id=ids[0])
        if not detail:
            continue
        row = link.find_parent("tr")
        cells = row.find_all("td") if row else []
        result.append(
            {
                "external_id": ids[0],
                "title": title[:200],
                "company": "泓德基金",
                "sector": "fund",
                "location": cells[-1].get_text(" ", strip=True)[:200]
                if len(cells) >= 4
                else "未注明",
                "url": SOURCES["hongde"]["url"] + "#" + ids[0],
                "content": clean(str(detail)),
                "published_at": None,
                "date_kind": "unknown",
                "expires_at": expiry(cells[2].get_text(strip=True)) if len(cells) >= 4 else None,
            }
        )
    if not result:
        raise SourceUnavailable("基金官网结构变化或没有可提取技术岗位，请查看原文")
    return result[:50]


def baidu(client):
    html = read(client, SOURCES["baidu"]["url"]).decode("utf-8")
    _, marker, payload = html.partition('"listDetailData":')
    if not marker:
        raise SourceUnavailable("未找到官网岗位列表")
    posts, _ = json.JSONDecoder().raw_decode(payload.lstrip())
    jobs = []
    for post in posts:
        title = post["name"].strip()
        key = post["postId"]
        if not title or not TECH.search(title) or not re.fullmatch(r"[0-9a-f-]{36}", key):
            continue
        content = clean(post.get("workContent", "") + "\n" + post.get("serviceCondition", ""))
        if not content:
            continue
        published = timestamp(post.get("publishDate"))
        jobs.append(
            {
                "external_id": key,
                "title": title,
                "location": post.get("workPlace", "")[:120],
                "company": "百度",
                "sector": "tech",
                "url": f"https://talent.baidu.com/jobs/detail/SOCIAL/{key}",
                "content": content,
                "published_at": published,
                "date_kind": "published" if published else "unknown",
                "expires_at": None,
            }
        )
    return jobs


def spdb(client):
    source = SOURCES["spdb"]["url"]
    root = "https://job.spdb.com.cn"
    deadline = monotonic() + 45
    soup = BeautifulSoup(read(client, source), "html.parser")
    form = soup.select_one("form#socialJobForm")
    if not form or form.get("action") != "socialJobJsonList":
        raise SourceUnavailable("浦发公开查询结构变化")
    fields = {item["name"]: item.get("value", "") for item in form.select("input[name]")}
    fields.update(jobTime="", flagFlush="true")
    headers = {"X-Requested-With": "XMLHttpRequest", "Referer": source}
    jobs = {}
    complete = False
    for page in range(1, 31):
        if monotonic() >= deadline:
            break
        try:
            data = json.loads(
                read(
                    client,
                    root + "/socialJobJsonList",
                    data={**fields, "pageNo": str(page)},
                    headers=headers,
                )
            )
            rows = data["rows"]
            total = int(data["totalRowCount"])
            page_size = int(data["rowsDisplayed"])
            if (
                not isinstance(rows, list)
                or page_size < 1
                or (not rows and total > (page - 1) * page_size)
            ):
                raise SourceUnavailable("浦发官网分页未返回岗位")
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            if not jobs:
                raise
            break
        for row in rows:
            key = str(row.get("openningJobId", ""))
            title = clean(row.get("positionName", ""), 200)
            if not key.isdigit() or not title:
                continue
            location = clean(row.get("prmLocArea") or "未注明", 200)
            department = clean(row.get("deptDescr") or "未注明", 200)
            published = timestamp(row.get("desiredStartDt"))
            jobs[key] = {
                "external_id": key,
                "title": title,
                "location": location,
                "company": "浦发银行",
                "sector": "bank",
                "url": f"{root}/jobDetail?jobId={key}&type=1",
                "content": (
                    f"所属机构：{department}\n工作地点：{location}\n"
                    "岗位职责与任职要求请查看官网详情。"
                ),
                "published_at": published,
                "date_kind": "published" if published else "unknown",
                "expires_at": None,
            }
        if page * page_size >= total:
            complete = bool(not total or jobs) and len(jobs) >= total
            break
    if not jobs and not complete:
        raise SourceUnavailable("未能读取浦发公开岗位")
    return list(jobs.values()), complete


def fetch_source(key, transport=None):
    if key not in SOURCES:
        raise ValueError("source not allowed")
    if SOURCES[key]["mode"] != "public":
        return [], {"status": "manual", "message": "动态/受限来源，请打开原站并导入岗位正文"}
    try:
        verify = True
        if key == "spdb":
            # Allow only the initial legacy server handshake for this fixed host.
            # Certificate and hostname verification remain enabled.
            verify = ssl.create_default_context()
            verify.options |= (
                getattr(ssl, "OP_LEGACY_SERVER_CONNECT", 0x4) | ssl.OP_NO_RENEGOTIATION
            )
        complete = True
        with httpx.Client(
            timeout=httpx.Timeout(15, connect=6),
            follow_redirects=False,
            transport=transport,
            verify=verify,
            headers={"User-Agent": "Praxis-Recruitment/1.0 (user-triggered public jobs)"},
        ) as client:
            if key == "spdb":
                jobs, complete = spdb(client)
            else:
                jobs = (
                    greenhouse(client, key)
                    if key in {"monzo", "stripe"}
                    else citics(client)
                    if key == "citics"
                    else baidu(client)
                    if key == "baidu"
                    else hongde(client)
                )
        for job in jobs:
            job["content_hash"] = hashlib.sha256(
                (job["title"] + job["content"]).encode()
            ).hexdigest()
        return jobs, {
            "status": "ready",
            "count": len(jobs),
            "message": "公开官网查询完成"
            if complete
            else "已保存成功读取的部分岗位；官网剩余分页未完成，旧岗位保留",
        }
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
        status = getattr(getattr(error, "response", None), "status_code", None)
        return [], {
            "status": "limited" if status in {403, 429} else "unavailable",
            "count": 0,
            "message": f"来源暂不可用{(' HTTP ' + str(status)) if status else ''}"
            + "；保留上次成功数据",
        }
