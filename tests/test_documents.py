"""Uploads, privacy and the page itself."""

import asyncio
import html
import re
from pathlib import Path

import pytest

from app.database import connect
from app.documents.samples import SAMPLES
from app.limits import get_visitor

ROOT = Path(__file__).parents[1]
PAGE = (ROOT / "app/static/index.html").read_text()


def upload(client, data, name="My notes.pdf"):
    return client.post("/api/documents", files={"file": (name, data, "application/pdf")})


def run(query, *values):
    async def execute():
        async with connect() as db:
            cursor = await db.execute(query, values)
            return await cursor.fetchall() if cursor.description else None

    return asyncio.run(execute())


def ask(client, document_id):
    question = {"document_id": document_id, "text": "Where is the key?"}
    return client.post("/api/questions", json=question)


def test_an_upload_can_be_asked_and_deleted(client, model, make_pdf):
    document = upload(client, make_pdf("Hello.", "The key is under the red stone.")).json()
    assert (document["title"], document["pages"]) == ("My notes", 2)
    model.replies = ["Under the red stone [1]."]
    assert "red stone [1]" in ask(client, document["id"]).text

    client.delete(f"/api/documents/{document['id']}")
    assert ask(client, document["id"]).status_code == 404
    assert run("SELECT id FROM passages WHERE document_id = %s", document["id"]) == []


def test_uploads_of_other_people_are_not_listed(client, make_pdf):
    upload(client, make_pdf("Secret"))
    assert [item["title"] for item in client.get("/api/documents").json()] == [
        sample["title"] for sample in SAMPLES
    ]


def test_uploads_disappear_after_a_day(client, make_pdf):
    old = upload(client, make_pdf("Old")).json()["id"]
    run("UPDATE documents SET created_at = now() - interval '25 hours' WHERE id = %s", old)
    assert ask(client, old).status_code == 404  # Even before it is really deleted
    upload(client, make_pdf("New"))
    assert run("SELECT id FROM documents WHERE id = %s", old) == []


def test_samples_cannot_be_deleted(client):
    client.delete(f"/api/documents/{SAMPLES[0]['id']}")
    assert run("SELECT id FROM documents WHERE id = %s", SAMPLES[0]["id"])


def test_rejects_wrong_and_large_files(client):
    assert upload(client, b"hello").json()["detail"] == "This is not a PDF file."
    assert "limit is 4 MB" in upload(client, b"%PDF-" + b"x" * 4_000_001).json()["detail"]


def test_uploads_are_limited(client):
    client.settings.uploads_per_visitor = 1
    assert upload(client, b"hello").status_code == 400
    assert upload(client, b"hello").status_code == 429  # A failed try also counts.


def test_the_address_of_a_visitor_is_not_stored():
    class Request:
        headers = {"x-real-ip": "203.0.113.7"}
        client = None

    code = get_visitor(Request())
    assert "203" not in code[:3] or len(code) == 20
    assert code == get_visitor(Request())


def test_the_page_and_its_files_exist(client):
    response = client.get("/")
    assert "default-src 'self'" in response.headers["content-security-policy"]
    for path in re.findall(r'(?:href|src)="(/static/[^"]+)"', response.text):
        assert client.get(path).status_code == 200, path
    for sample in SAMPLES:
        assert client.get(f"/static/samples/{sample['file']}.pdf").content.startswith(b"%PDF-")


SNIPPETS = re.findall(r'<pre data-source="([^"]+)"><code>(.*?)</code></pre>', PAGE, re.S)


@pytest.mark.parametrize(("path", "code"), SNIPPETS)
def test_code_on_the_page_is_the_real_code(path, code):
    def lines(text):
        return "\n".join(line.strip() for line in text.splitlines())

    assert lines(html.unescape(code)) in lines((ROOT / path).read_text())
