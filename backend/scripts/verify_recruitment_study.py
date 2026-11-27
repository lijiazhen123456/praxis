"""Explicit local smoke: fetch public jobs and make two potentially paid AI calls.

Does not change personal experience, bookmarks, curricula or learning progress.
Run from backend with .venv/Scripts/python -m scripts.verify_recruitment_study.
"""

import json
import time
from uuid import uuid4

import httpx

from app.config import get_settings


def main():
    settings = get_settings()
    headers = {"Authorization": "Bearer " + settings.local_access_token.get_secret_value()}
    with httpx.Client(
        base_url="http://127.0.0.1:8000/api/v1", headers=headers, timeout=60
    ) as client:

        def get(path):
            response = client.get(path)
            response.raise_for_status()
            return response.json()

        def post(path, body):
            response = client.post(path, json=body)
            response.raise_for_status()
            return response.json()

        base = f"/workspaces/{get('/me')['workspaces'][0]['id']}"

        def wait(path, run_id):
            for _ in range(180):
                runs = get(base + path)
                run = next(item for item in runs if item["id"] == run_id)
                if run["status"] not in {"queued", "running"}:
                    return run
                time.sleep(1)
            raise AssertionError("worker timeout")

        run = post(base + "/recruitment/refresh", {"request_id": str(uuid4())})
        run = wait("/recruitment/refreshes", run["id"])
        print(json.dumps({"refresh": run["status"], "sources": run["results"]}))
        jobs = get(base + "/recruitment/jobs?sector=securities")["items"]
        assert jobs, "no securities jobs fetched"
        job = next((item for item in jobs if "AI" in item["title"]), jobs[0])
        path = f"/recruitment/jobs/{job['id']}"
        run = post(
            base + path + "/analyze",
            {"request_id": str(uuid4()), "allow_external": True},
        )
        run = wait(path + "/analyses", run["id"])
        print(json.dumps({"job_analysis": run["status"], "run_id": run["id"]}))
        assert run["status"] == "ready", run.get("error_message")
        weekly = post(base + "/travel/weekly/refresh", {})
        print(json.dumps({"weekly": weekly["status"], "items": len(weekly["items"])}))
        assert weekly["items"]
        run = post(
            base + "/travel/expressions",
            {
                "request_id": str(uuid4()),
                "allow_external": True,
                "scene": "smoke-check-in",
                "context": "酒店前台办理入住，保留原意。",
                "answer": "I want check in. I have a booking.",
            },
        )
        run = wait("/travel/expressions?scene=smoke-check-in", run["id"])
        print(json.dumps({"text_correction": run["status"], "run_id": run["id"]}))
        assert run["status"] == "ready", run.get("error_message")
        print(json.dumps({"review_queue": len(get(base + "/learning-plans/review-queue"))}))


if __name__ == "__main__":
    main()
