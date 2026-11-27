"""Optional dedicated reranker; preserves original source identities and locators."""

import httpx

from app.config import get_settings
from app.services.common import fail


def rerank(query, items):
    settings = get_settings()
    url, model, key = settings.rerank_base_url, settings.rerank_model, settings.rerank_api_key
    if not url or not model or not key or not items:
        return items
    with httpx.Client(timeout=20, follow_redirects=False) as client:
        response = client.post(
            url.rstrip("/") + "/rerank",
            headers={"Authorization": "Bearer " + key.get_secret_value()},
            json={
                "model": model,
                "query": query,
                "documents": [item["content"] for item in items],
                "top_n": len(items),
            },
        )
        response.raise_for_status()
    results = response.json().get("results", [])
    indices = [result.get("index") for result in results if isinstance(result, dict)]
    if (
        len(indices) != len(items)
        or any(type(index) is not int for index in indices)
        or set(indices) != set(range(len(items)))
    ):
        fail("RERANK_INVALID", "重排结果未覆盖全部候选", 502)
    return [items[index] for index in indices]
