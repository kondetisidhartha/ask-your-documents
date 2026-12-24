"""A real PostgreSQL database in a temporary folder. Only the language model is faked."""

import asyncio

import httpx
import pgserver
import pytest
from fastapi.testclient import TestClient
from fpdf import FPDF
from openai import AsyncOpenAI
from pydantic import SecretStr

from app.answers.llm import LLM, get_llm
from app.config import Settings, get_settings
from app.main import app
from app.setup import create_tables, load_samples


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(scope="session")
def database_url(tmp_path_factory):
    server = pgserver.get_server(tmp_path_factory.mktemp("database"))
    yield server.get_uri()
    server.cleanup()


@pytest.fixture(scope="session")
def settings(database_url):
    return Settings(_env_file=None, database_url=SecretStr(database_url))


@pytest.fixture(scope="session", autouse=True)
def database(settings):
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("app.database.get_settings", lambda: settings)
        asyncio.run(prepare())
        yield


async def prepare():
    await create_tables()
    await load_samples()


class FakeLLM:
    """Gives the prepared replies and remembers what it was asked."""

    def __init__(self):
        self.replies, self.requests = [], []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request.read().decode())
        reply = self.replies.pop(0)
        if isinstance(reply, int):
            return httpx.Response(reply, json={"error": {"message": "secret detail"}})
        message = {"role": "assistant", "content": reply}
        return httpx.Response(200, json={"choices": [{"index": 0, "message": message}]})


@pytest.fixture
def model():
    return FakeLLM()


@pytest.fixture
def llm(model):
    http_client = httpx.AsyncClient(transport=httpx.MockTransport(model))
    client = AsyncOpenAI(
        base_url="http://llm.test/v1", api_key="x", max_retries=0, http_client=http_client
    )
    return LLM(client, ["fake"])


@pytest.fixture
def client(settings, llm):
    copy = settings.model_copy()
    app.dependency_overrides = {get_settings: lambda: copy, get_llm: lambda: llm}
    # Every test is a new visitor, so the daily limits start again.
    client = TestClient(app, headers={"x-real-ip": str(id(copy))})
    client.settings = copy
    yield client
    app.dependency_overrides = {}


@pytest.fixture
def make_pdf():
    def make(*pages: str, password: str | None = None) -> bytes:
        pdf = FPDF()
        pdf.set_font("Helvetica", size=12)
        for text in pages:
            pdf.add_page()
            pdf.multi_cell(0, 7, text)
        if password:
            pdf.set_encryption(owner_password="owner", user_password=password)
        return bytes(pdf.output())

    return make
