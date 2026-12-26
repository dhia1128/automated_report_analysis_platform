"""Routes FastAPI."""
import logging
import re
import secrets
import threading
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, File, HTTPException, Request, Response, UploadFile
from fastapi.staticfiles import StaticFiles

from . import config, llm, memory, pdf, tools
from .models import init_db
from .schema import AnalysisOut, AnswerOut, QuestionIn

PUBLIC_ID_PATTERN = r"^[A-Za-z0-9_-]{12,32}$"


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="Analyseur de données tabulaires", lifespan=lifespan)


class RateLimiter:
    def __init__(self, limit: int, window: float = 60.0):
        self.limit = limit
        self.window = window
        self.hits: dict[str, deque] = defaultdict(deque)
        self.lock = threading.Lock()

    def check(self, key: str) -> bool:
        now = time.monotonic()
        with self.lock:
            bucket = self.hits[key]
            while bucket and now - bucket[0] > self.window:
                bucket.popleft()
            if len(bucket) >= self.limit:
                return False
            bucket.append(now)
            return True


limiter = RateLimiter(config.RATE_LIMIT_PER_MINUTE)


def _client_key(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def require_auth(request: Request) -> None:
    if not config.APP_API_KEY:
        return
    key = request.headers.get("x-api-key", "").strip()
    if not key:
        auth = request.headers.get("authorization", "")
        if auth.lower().startswith("bearer "):
            key = auth[7:].strip()
    if not secrets.compare_digest(key, config.APP_API_KEY):
        raise HTTPException(401, "Clé API requise")


def require_llm_quota(request: Request) -> None:
    if not limiter.check(_client_key(request)):
        raise HTTPException(429, "Trop de requêtes, réessayez plus tard")


def _call_llm(func, *args, **kwargs) -> str:
    try:
        return func(*args, **kwargs)
    except Exception:
        logging.exception("Erreur LLM")
        raise HTTPException(502, "L'appel au LLM a échoué")


def _find(public_id: str) -> dict:
    if not _valid_public_id(public_id):
        raise HTTPException(404, "Analyse introuvable")
    analysis = memory.get_analysis(public_id)
    if analysis is None:
        raise HTTPException(404, "Analyse introuvable")
    return analysis


def _valid_public_id(public_id: str) -> bool:
    return bool(re.fullmatch(PUBLIC_ID_PATTERN, public_id))


def _safe_filename(name: str, default: str = "data.csv") -> str:
    cleaned = "".join(c for c in name if c.isalnum() or c in "._- ").strip()
    cleaned = cleaned[:120] or default
    return cleaned


def _tool_runner(blob: bytes | None):
    if not blob:
        return None
    try:
        df = tools.from_parquet(blob)
    except Exception:
        logging.exception("Jeu de données illisible")
        return None
    return lambda name, args: tools.run_tool(df, name, args)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
        "script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'"
    )
    return response


@app.post("/analyses", response_model=AnalysisOut, dependencies=[Depends(require_llm_quota)])
def create_analysis(file: UploadFile = File(...), _: None = Depends(require_auth)):
    raw = file.file.read(config.MAX_BYTES + 1)
    if len(raw) > config.MAX_BYTES:
        raise HTTPException(413, "Fichier supérieur à 5 Mo")
    name = _safe_filename(file.filename or "data.csv")
    try:
        df = tools.read_table(raw, name)
    except tools.LoadError as exc:
        raise HTTPException(400, str(exc))
    if df.empty:
        raise HTTPException(400, "Le fichier ne contient aucune ligne")
    if len(df) > config.MAX_ROWS:
        raise HTTPException(413, f"Fichier trop volumineux ({config.MAX_ROWS} lignes maximum)")
    if len(df.columns) > config.MAX_COLS:
        raise HTTPException(413, f"Trop de colonnes ({config.MAX_COLS} maximum)")
    profile = tools.profile_data(df)
    blob = tools.to_parquet(df)
    report = _call_llm(llm.write_report, profile, tool_runner=_tool_runner(blob))
    public_id = memory.save_analysis(name, profile, report)
    memory.save_dataset(public_id, blob)
    return AnalysisOut(id=public_id, filename=name, profile=profile, report=report)


@app.get("/analyses/{analysis_id}", response_model=AnalysisOut, dependencies=[Depends(require_auth)])
def read_analysis(analysis_id: str):
    analysis = _find(analysis_id)
    return AnalysisOut(
        id=analysis["id"],
        filename=analysis["filename"],
        profile=analysis["profile"],
        report=analysis["report"],
    )


@app.get("/analyses/{analysis_id}/report.pdf", dependencies=[Depends(require_auth)])
def export_report(analysis_id: str):
    analysis = _find(analysis_id)
    try:
        content = pdf.render_report_pdf(
            analysis["filename"], analysis["profile"], analysis["report"]
        )
    except Exception:
        logging.exception("Erreur export PDF")
        raise HTTPException(500, "L'export PDF a échoué")
    safe_name = "".join(c if c.isalnum() or c in "._-" else "_" for c in analysis["filename"])
    headers = {"Content-Disposition": f'attachment; filename="rapport_{analysis_id[:8]}_{safe_name}.pdf"'}
    return Response(content, media_type="application/pdf", headers=headers)


@app.post(
    "/analyses/{analysis_id}/questions",
    response_model=AnswerOut,
    dependencies=[Depends(require_llm_quota), Depends(require_auth)],
)
def ask(analysis_id: str, body: QuestionIn):
    analysis = _find(analysis_id)
    runner = _tool_runner(memory.get_dataset(analysis_id))
    answer = _call_llm(llm.answer_question, analysis["profile"],
                       memory.get_history(analysis_id), body.question,
                       tool_runner=runner)
    memory.add_exchange(analysis_id, body.question, answer)
    return AnswerOut(answer=answer)


DIST_DIR = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if DIST_DIR.is_dir():
    app.mount("/", StaticFiles(directory=DIST_DIR, html=True), name="frontend")
