"""Compare read-only adapters with identical synthetic evidence and a model stub."""

import asyncio
import json
from time import perf_counter
from typing import TypedDict

from langchain_core.runnables import RunnableLambda
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from workflows import Workflow, step
from workflows.events import Event, StartEvent, StopEvent


class State(TypedDict, total=False):
    evidence: dict
    answer: dict


class EvidenceEvent(Event):
    evidence: dict


def compare(framework):
    counts = {"reads": 0, "model_attempts": 0}

    def read(_):
        counts["reads"] += 1
        return {"evidence": {"planned_minutes": 60, "actual_minutes": 30}}

    def advise(state):
        counts["model_attempts"] += 1
        if counts["model_attempts"] == 1:
            raise RuntimeError("injected model failure")
        evidence = state["evidence"]
        return {
            "answer": {
                "remaining_minutes": evidence["planned_minutes"] - evidence["actual_minutes"],
                "cited_fields": sorted(evidence),
            }
        }

    if framework == "LangChain Core":
        chain = RunnableLambda(read) | RunnableLambda(advise)

        def run(resume=False):
            return chain.invoke({})

    elif framework == "LangGraph":
        graph = StateGraph(State)
        graph.add_node("read", read)
        graph.add_node("advise", advise)
        graph.add_edge(START, "read")
        graph.add_edge("read", "advise")
        graph.add_edge("advise", END)
        compiled = graph.compile(checkpointer=InMemorySaver())
        config = {"configurable": {"thread_id": "comparison"}}

        def run(resume=False):
            return compiled.invoke(None if resume else {}, config, durability="sync")

    else:

        class LlamaWorkflow(Workflow):
            @step
            async def read(self, ev: StartEvent) -> EvidenceEvent:
                return EvidenceEvent(**read({}))

            @step
            async def advise(self, ev: EvidenceEvent) -> StopEvent:
                return StopEvent(result=advise({"evidence": ev.evidence}))

        async def restart():
            try:
                await asyncio.wait_for(LlamaWorkflow().run(), timeout=5)
            except RuntimeError as exc:
                if str(exc) != "injected model failure":
                    raise
            else:
                raise AssertionError("expected injected model failure")
            return await asyncio.wait_for(LlamaWorkflow().run(), timeout=5)

    started = perf_counter()
    if framework == "LlamaIndex Workflows":
        answer = asyncio.run(restart())["answer"]
    else:
        try:
            run()
        except RuntimeError as exc:
            if str(exc) != "injected model failure":
                raise
        else:
            raise AssertionError("expected injected failure")
        answer = run(resume=True)["answer"]
    assert answer == {
        "remaining_minutes": 30,
        "cited_fields": ["actual_minutes", "planned_minutes"],
    }
    return {
        "framework": framework,
        **counts,
        **answer,
        "external_calls": 0,
        "external_cost": 0,
        "elapsed_ms": round((perf_counter() - started) * 1000),
    }


if __name__ == "__main__":
    for name in ("LangChain Core", "LangGraph", "LlamaIndex Workflows"):
        print(json.dumps(compare(name)))
