"""Measures how well the search and the answers work: uv run python -m evals.run

With --search, only the search is measured, which needs no language model.
"""

import asyncio
import json
import re
import sys
import time
from pathlib import Path

from app.answers.answer import write_answer
from app.answers.llm import get_llm
from app.config import get_settings
from app.database import connect
from app.documents.samples import SAMPLES
from app.search.find import find_passages

HERE = Path(__file__).parent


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


async def measure_answers() -> dict:
    llm = get_llm(get_settings())
    counts = {"answerable": 0, "correct": 0, "unanswerable": 0, "refused": 0, "wrong": 0}
    started = time.monotonic()
    for case in QUESTIONS:
        async with connect() as db:
            passages = await find_passages(db, case["document"], case["question"])
        answer = await write_answer(case["question"], passages, llm)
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
            print(f"  {answer.status}: {case['question']} -> {answer.text}", flush=True)
    counts["seconds_per_question"] = round((time.monotonic() - started) / len(QUESTIONS), 1)
    print(counts)
    return counts | {"model": llm.models[0]}


async def main() -> None:
    results = {"search": await measure_search()}
    if "--search" not in sys.argv:
        results["answers"] = await measure_answers()
        target = HERE.parent / "app" / "static" / "results.json"
        target.write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    asyncio.run(main())
