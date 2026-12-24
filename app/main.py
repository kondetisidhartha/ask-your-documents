"""Connects the parts of the app."""

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .answers.router import router as answers_router
from .documents.router import router as documents_router
from .errors import AppError

STATIC = Path(__file__).parent / "static"

app = FastAPI(title="Ask Your Documents")
app.include_router(documents_router)
app.include_router(answers_router)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/", include_in_schema=False)
async def show_page() -> FileResponse:
    return FileResponse(STATIC / "index.html")


@app.exception_handler(AppError)
async def show_problem(_: Request, problem: AppError) -> JSONResponse:
    return JSONResponse({"detail": str(problem)}, problem.status)


@app.middleware("http")
async def add_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path == "/":
        # Only files of this site may run, so text from a document can never become code.
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
        )
    return response
