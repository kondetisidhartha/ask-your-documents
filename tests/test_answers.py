"""The checks, and the way from a question to the answer on the page."""

import json

import pytest

from app.answers.checks import UnsupportedAnswerError, check_answer, tidy_sources
from app.documents.samples import SAMPLES

HANDBOOK = SAMPLES[0]
PASSAGES = [
    {"page": 4, "text": "You have 29 days of holiday and 1,200 euros for learning."},
    {"page": 6, "text": "Work starts at 9:30."},
]


def test_other_ways_to_name_sources_are_understood():
    assert tidy_sources("A [1, 2]. B [Passage 1]. C [1 and 2].") == "A [1][2]. B [1]. C [1][2]."


def test_a_supported_answer_is_accepted():
    assert check_answer("29 days [1], and 1200 euros [1].", "?", PASSAGES) == [1]
    assert check_answer("Yes, 5 friends can start at 9:30 [2].", "Can 5 friends?", PASSAGES) == [2]


def test_a_number_can_be_a_word_in_the_document():
    passages = [{"page": 8, "text": "Place a bowl for at least one litre under the spout."}]
    assert check_answer("Use a bowl of 1 litre [1].", "?", passages) == [1]
    with pytest.raises(UnsupportedAnswerError, match="number 2"):
        check_answer("Use a bowl of 2 litres [1].", "?", passages)


@pytest.mark.parametrize(
    ("answer", "problem"),
    [
        ("You have 29 days.", "names no passage"),
        ("You have 29 days [3].", "Only the passages 1 to 2"),
        ("You have 29 days [0].", "Only the passages"),
        ("You have 30 days [1].", "number 30"),
        ("No, [1].", "name the rule"),
        ("You have 29 days [2].", "number 29"),  # True, but the named passage does not say it.
    ],
)
def test_an_unsupported_answer_is_rejected(answer, problem):
    with pytest.raises(UnsupportedAnswerError, match=problem):
        check_answer(answer, "?", PASSAGES)


def ask(client, text, document=HANDBOOK["id"]):
    response = client.post("/api/questions", json={"document_id": str(document), "text": text})
    if response.status_code != 200:
        return response
    first, second = map(json.loads, response.text.splitlines())
    return first["passages"], second["answer"], second["is_saved"]


def test_answers_with_the_page(client, model):
    model.replies = ["You get 29 days [1]."]
    passages, answer, is_saved = ask(client, "How many days of paid holiday do I have?")
    assert passages[0]["page"] == 4
    assert answer == {"status": "answered", "text": "You get 29 days [1].", "sources": [1]}
    assert not is_saved
    assert "29 days of paid holiday" in model.requests[0]


def test_a_wrong_number_is_sent_back_once(client, model):
    model.replies = ["You get 30 days [1].", "You get 29 days [1]."]
    assert (
        ask(client, "How many days of paid holiday do I have?")[1]["text"] == "You get 29 days [1]."
    )
    assert "number 30 is not in the passages" in model.requests[1]


def test_an_answer_that_stays_wrong_is_not_shown(client, model):
    model.replies = ["You get 30 days [1]."] * 2
    passages, answer, _ = ask(client, "How many days of paid holiday do I have?")
    assert answer["status"] == "unsupported"
    assert "30" not in answer["text"]
    assert passages


def test_says_when_the_document_has_no_answer(client, model):
    model.replies = ["NOT_FOUND"]
    assert ask(client, "Who is the chief executive?")[1]["status"] == "not_found"


@pytest.mark.parametrize("status", [401, 429, 500])
def test_still_shows_passages_without_the_model(client, model, status):
    model.replies = [status]
    passages, answer, _ = ask(client, "How many days of paid holiday do I have?")
    assert answer["status"] == "unavailable"
    assert "secret" not in answer["text"]
    assert passages[0]["page"] == 4


def test_only_example_questions_are_saved(client, model):
    example = HANDBOOK["questions"][0]
    model.replies = ["You can stay for 20 days [1].", "Other [1].", "Other [1]."]
    assert ask(client, example)[2] is False
    assert ask(client, example)[1:] == (
        {"status": "answered", "text": "You can stay for 20 days [1].", "sources": [1]},
        True,
    )
    for _ in range(2):
        assert ask(client, "My own private question")[2] is False


def test_questions_are_limited_but_saved_answers_are_free(client, model):
    client.settings.questions_per_visitor = 1
    model.replies = ["NOT_FOUND"] * 5
    example = HANDBOOK["questions"][3]
    ask(client, example)
    blocked = ask(client, "Another question")
    assert blocked.status_code == 429
    assert "limit of 1 questions" in blocked.json()["detail"]
    assert ask(client, example)[2] is True


def test_all_visitors_share_a_second_limit(client, model):
    client.settings.questions_per_day = 0
    assert "This demo has reached" in ask(client, "Any question").json()["detail"]
    assert model.requests == []


@pytest.mark.parametrize("text", ["", "  a ", "x" * 301, "a\x00bc"])
def test_rejects_unusable_questions(client, text):
    assert ask(client, text).status_code == 422


def test_an_unknown_document_is_explained(client):
    response = ask(client, "Any question", "00000000-0000-0000-0000-000000000000")
    assert response.status_code == 404


def test_the_second_model_helps_when_the_first_reaches_its_limit(client, model, llm):
    llm.models = ["large", "small"]
    model.replies = [429, "You get 29 days [1]."]
    assert ask(client, "How many days of paid holiday do I have?")[1]["status"] == "answered"
    assert '"small"' in model.requests[1]
