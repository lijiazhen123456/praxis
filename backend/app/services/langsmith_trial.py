"""Opt-in metadata-only trial for the knowledge LangGraph workflow."""

import logging
import os
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from dotenv import dotenv_values

logger = logging.getLogger(__name__)


@contextmanager
def workflow_trial(source_count):
    config = {**dotenv_values(Path(__file__).resolve().parents[2] / ".env"), **os.environ}
    started_at = datetime.now(UTC)
    result = {}
    steps = []

    def record(state):
        steps.extend(
            {k: step[k] for k in ("node", "started_at", "elapsed_ms") if k in step}
            for step in state["trace"]
        )
        result.update(
            nodes=[step["node"] for step in state["trace"]],
            calls=len(state["calls"]),
            cited_sources=len(state.get("answer", {}).get("citation_numbers", [])),
        )

    try:
        yield record
    except Exception as exc:
        result["error_type"] = type(exc).__name__
        raise
    finally:
        if config.get("PRAXIS_LANGSMITH_TRIAL", "").lower() == "true":
            if not config.get("LANGSMITH_API_KEY"):
                logger.warning("LangSmith trial disabled: API key missing")
            else:
                try:
                    from langsmith import Client

                    client = Client(api_key=config["LANGSMITH_API_KEY"], timeout_ms=3000)
                    run_id = uuid4()
                    client.create_run(
                        name="praxis.knowledge-workflow",
                        run_type="chain",
                        inputs={"source_count": source_count},
                        id=run_id,
                        start_time=started_at,
                        trace_id=run_id,
                        project_name=config.get("LANGSMITH_PROJECT", "praxis-trial"),
                    )
                    client.update_run(run_id, outputs=result, end_time=datetime.now(UTC))
                    for step in steps:
                        child_id = uuid4()
                        client.create_run(
                            name=step["node"],
                            run_type="chain",
                            inputs={},
                            id=child_id,
                            parent_run_id=run_id,
                            trace_id=run_id,
                            start_time=datetime.fromisoformat(step["started_at"])
                            if step.get("started_at")
                            else datetime.now(UTC),
                            project_name=config.get("LANGSMITH_PROJECT", "praxis-trial"),
                        )
                        client.update_run(
                            child_id,
                            outputs={"completed": True},
                            end_time=(
                                datetime.fromisoformat(step["started_at"])
                                + timedelta(milliseconds=step.get("elapsed_ms", 0))
                            )
                            if step.get("started_at")
                            else datetime.now(UTC),
                        )
                    client.flush()
                except Exception:
                    logger.warning("LangSmith trial export failed; business result preserved")
