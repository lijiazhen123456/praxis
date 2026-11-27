"""Local paid-provider smoke test: one harmless chat; no secret/content logging."""

import json
from uuid import uuid4

import httpx

from app.config import get_settings


def main():
    settings = get_settings()
    headers = {"Authorization": "Bearer " + settings.local_access_token.get_secret_value()}
    with httpx.Client(
        base_url="http://127.0.0.1:8000/api/v1", headers=headers, timeout=90
    ) as client:
        me = client.get("/me")
        me.raise_for_status()
        workspace = me.json()["workspaces"][0]["id"]
        base = f"/workspaces/{workspace}/ai/chat"
        request_id = str(uuid4())
        response = client.post(
            base,
            json={
                "request_id": request_id,
                "allow_external": True,
                "stream": True,
                "messages": [{"role": "user", "content": "Reply exactly OK."}],
            },
        )
        response.raise_for_status()
        run_id = response.json()["id"]
        snapshots = []
        with client.stream("GET", base + f"/{run_id}/events") as stream:
            stream.raise_for_status()
            assert "text/event-stream" in stream.headers["content-type"]
            for line in stream.iter_lines():
                if line.startswith("data: "):
                    state = json.loads(line[6:])
                    snapshots.append(state)
                    if state.get("status") not in {"queued", "running"}:
                        break
        final = snapshots[-1]
        print(
            json.dumps(
                {
                    "run_id": run_id,
                    "status": final["status"],
                    "snapshots": len(snapshots),
                    "content_chars": len((final.get("result") or {}).get("content", "")),
                    "error_message": final.get("error_message"),
                },
                ensure_ascii=False,
            )
        )
        assert final["status"] == "ready"


if __name__ == "__main__":
    main()
