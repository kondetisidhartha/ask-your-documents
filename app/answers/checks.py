"""Checks an answer with ordinary code before anybody sees it."""

import re

NUMBER = re.compile(r"\d+(?:[.,:]\d+)*")
NUMBER_WORDS = "one two three four five six seven eight nine ten eleven twelve".split()


class UnsupportedAnswerError(Exception):
    """The message is sent back to the model, so that it can correct the answer."""


def tidy_sources(answer: str) -> str:
    """Models also write [1, 2] or [Passage 1]. Turn both into the form [1][2]."""

    def rewrite(match: re.Match) -> str:
        return "".join(f"[{number}]" for number in re.findall(r"\d+", match[0]))

    return re.sub(
        r"\[(?:passages?\s*)?\d+(?:\s*(?:,|and)\s*(?:passage\s*)?\d+)*\]",
        rewrite,
        answer,
        flags=re.I,
    )


def check_answer(answer: str, question: str, passages: list[dict]) -> list[int]:
    """Returns the numbers of the passages that the answer uses."""
    used = sorted({int(number) for number in re.findall(r"\[(\d+)\]", answer)})
    if not used:
        raise UnsupportedAnswerError(
            "Your answer names no passage. Write the number of the passage after each fact, "
            "like [1]."
        )
    if used[0] < 1 or used[-1] > len(passages):
        raise UnsupportedAnswerError(f"Only the passages 1 to {len(passages)} exist.")

    words = re.sub(r"\[\d+\]", "", answer)
    if re.fullmatch(r"\W*(yes|no)\W*", words, re.I):
        raise UnsupportedAnswerError("Do not only say yes or no. Also name the rule.")

    evidence = question + " " + " ".join(passages[number - 1]["text"] for number in used)
    known = {plain(number) for number in NUMBER.findall(evidence)}
    # The document may say "one litre" where the answer says "1 litre".
    evidence_words = set(re.findall(r"[a-z]+", evidence.lower()))
    known |= {str(n) for n, word in enumerate(NUMBER_WORDS, start=1) if word in evidence_words}
    for number in NUMBER.findall(words):
        if plain(number) not in known:
            raise UnsupportedAnswerError(
                f"The number {number} is not in the passages that you named. Do not calculate."
            )
    return used


def plain(number: str) -> str:
    """1,200 and 1200 are the same number."""
    return re.sub(r",(?=\d{3}\b)", "", number)
