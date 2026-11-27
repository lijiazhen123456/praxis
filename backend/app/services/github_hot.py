from datetime import UTC, datetime, timedelta
from time import monotonic

import httpx

from app.services import shared_cache

_cache = None


async def popular_repositories(refresh=False):
    global _cache
    shared = await shared_cache.read("github-hot")
    if shared and not refresh:
        return shared
    if _cache and monotonic() < _cache[0] and not refresh:
        return _cache[1]
    since = (datetime.now(UTC).date() - timedelta(days=30)).isoformat()
    try:
        async with httpx.AsyncClient(timeout=6) as client:
            response = await client.get(
                "https://api.github.com/search/repositories",
                params={
                    "q": f"created:>={since} is:public fork:false archived:false",
                    "sort": "stars",
                    "order": "desc",
                    "per_page": 5,
                },
                headers={"Accept": "application/vnd.github+json"},
            )
            response.raise_for_status()
        items = [
            {
                "name": repo["full_name"],
                "url": repo["html_url"],
                "description": repo.get("description"),
                "stars": repo["stargazers_count"],
                "forks": repo["forks_count"],
                "language": repo.get("language"),
                "topics": repo.get("topics", [])[:4],
                "license": (repo.get("license") or {}).get("spdx_id"),
                "pushed_at": repo.get("pushed_at"),
            }
            for repo in response.json()["items"]
            if repo["html_url"].startswith("https://github.com/")
        ]
        result = {"status": "ready", "since": since, "items": items}
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
        if shared and shared.get("items"):
            result = {**shared, "status": "stale"}
        elif _cache and _cache[1]["items"]:
            result = {**_cache[1], "status": "stale"}
        else:
            result = {"status": "unavailable", "since": since, "items": []}
    _cache = (monotonic() + (1800 if result["status"] == "ready" else 60), result)
    await shared_cache.write("github-hot", result, 1800 if result["status"] == "ready" else 60)
    return result
