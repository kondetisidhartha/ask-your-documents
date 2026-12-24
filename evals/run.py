"""Measures how well the search and the answers work: uv run python -m evals.run

With --search, only the search is measured, which needs no language model.
"""

import asyncio
import json
import re
import sys
import time
from pathlib import Path

from app.answers.answer import Answer, write_answer
from app.answers.llm import LLM, get_llm
from app.config import get_settings
from app.database import connect
from app.documents.samples import SAMPLES
from app.search.find import find_passages

HERE = Path(__file__).parent
WAIT_SECONDS, MAX_WAITS = 15, 12  # Free plans only allow a few questions per minute.


def load(name: str) -> list[dict]:
    cases = json.loads((HERE / name).read_text())
    return [
        case | {"document": sample["id"]} for sample in SAMPLES for case in cases[sample["file"]]
    ]


QUESTIONS = load("questions.json")  # Most of them use other words than the document.
TERMS = load("terms.json")  # Exact words, as people type them into a search box.


async def measure_search() -> dict:
    """How often is the right page the first result, or among the results?"""
    results = {}
    async with connect() as db:
        for name, cases in (("questions", QUESTIONS), ("terms", TERMS)):
            cases = [case for case in cases if case["page"]]
            results[name] = {"total": len(cases)}
            for mode in ("words", "meaning", "both"):
                first = found = 0
                for case in cases:
                    passages = await find_passages(db, case["document"], case["question"], mode)
                    pages = [passage["page"] for passage in passages]
                    first += pages[:1] == [case["page"]]
                    found += case["page"] in pages
                results[name][mode] = {"first": first, "found": found}
                print(f"{name:10}{mode:8} first {first}, found {found} of {len(cases)}")
    return results


async def ask_patiently(question: str, passages: list[dict], llm: LLM) -> tuple[Answer, float]:
    """Waits when the limit is reached, because that says nothing about the quality."""
    for _ in range(MAX_WAITS):
        started = time.monotonic()
        answer = await write_answer(question, passages, llm)
        if answer.status != "unavailable":
            return answer, time.monotonic() - started
        await asyncio.sleep(WAIT_SECONDS)
    raise SystemExit(f"{llm.models[0]} is not available, so nothing was saved.")


async def measure_answers(llm: LLM) -> dict:
    model = llm.models[0]
    counts = {"answerable": 0, "correct": 0, "unanswerable": 0, "refused": 0, "wrong": 0}
    seconds = 0.0
    for case in QUESTIONS:
        async with connect() as db:
            passages = await find_passages(db, case["document"], case["question"])
        answer, duration = await ask_patiently(case["question"], passages, llm)
        seconds += duration
        if case["page"]:
            counts["answerable"] += 1
            is_good = answer.status == "answered" and bool(
                re.search(case["answer"], answer.text, re.I)
            )
            counts["correct"] += is_good
            # An answer that is shown although it is wrong is worse than no answer.
            counts["wrong"] += answer.status == "answered" and not is_good
        else:
            counts["unanswerable"] += 1
            is_good = answer.status != "answered"
            counts["refused"] += is_good
            counts["wrong"] += not is_good
        if not is_good:
            print(f"  {model} {answer.status}: {case['question']} -> {answer.text}", flush=True)
    counts["seconds_per_question"] = round(seconds / len(QUESTIONS), 1)
    print(model, counts, flush=True)
    return counts | {"model": model}


async def main() -> None:
    results = {"search": await measure_search()}
    if "--search" not in sys.argv:
        llm = get_llm(get_settings())
        # Each model has its own limit, so they can be measured at the same time.
        results["answers"] = await asyncio.gather(
            *(measure_answers(LLM(llm.client, [model])) for model in llm.models)
        )
        target = HERE.parent / "app" / "static" / "results.json"
        target.write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    asyncio.run(main())
