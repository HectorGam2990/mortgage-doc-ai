"""Web app. Files stay in memory and disappear when the server stops."""

import io
import uuid
from collections import OrderedDict
from pathlib import Path
from threading import Lock

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from .engines import ExtractionError, choose_engine
from .pipeline import ProcessedCase, build_workbook, process_case
from .reader import UnreadableDocument, render_page
from .samples import build_cases

STATIC = Path(__file__).parent / "static"
MAX_FILES = 12
MAX_BYTES = 10 * 1024 * 1024
MAX_CASES = 20

app = FastAPI(title="Mortgage Doc AI")
app.mount("/static", StaticFiles(directory=STATIC), name="static")
_cases: OrderedDict[str, ProcessedCase] = OrderedDict()
_lock = Lock()


def _run(files: list[tuple[str, bytes]]) -> dict:
    try:
        case = process_case(files, choose_engine())
    except UnreadableDocument as error:
        raise HTTPException(422, str(error)) from error
    except ExtractionError as error:
        raise HTTPException(502, str(error)) from error
    case_id = uuid.uuid4().hex
    with _lock:
        _cases[case_id] = case
        while len(_cases) > MAX_CASES:
            _cases.popitem(last=False)
    return {"id": case_id, "report": case.report.model_dump(mode="json")}


def _get(case_id: str) -> ProcessedCase:
    if case_id not in _cases:
        raise HTTPException(404, "Case not found.")
    return _cases[case_id]


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


@app.get("/api/engine")
def engine() -> dict:
    return {"engine": choose_engine().name}


@app.post("/api/cases")
def create_case(files: list[UploadFile]) -> dict:
    if len(files) > MAX_FILES:
        raise HTTPException(413, f"Upload up to {MAX_FILES} files at a time.")
    received = []
    for file in files:
        data = file.file.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise HTTPException(413, f"{file.filename} is larger than 10 MB.")
        received.append((Path(file.filename or "document.pdf").name, data))
    return _run(received)


@app.post("/api/samples/{name}")
def create_sample(name: str) -> dict:
    samples = build_cases()
    if name not in samples:
        raise HTTPException(404, "Sample not found.")
    return _run(samples[name])


@app.get("/api/cases/{case_id}/documents/{doc}/pages/{page}.png")
def page_image(case_id: str, doc: int, page: int) -> Response:
    case = _get(case_id)
    if not (0 <= doc < len(case.files) and 1 <= page <= len(case.pages[doc])):
        raise HTTPException(404, "Page not found.")
    image = render_page(case.files[doc], case.pages[doc][page - 1], page)
    return Response(image, media_type="image/png", headers={"Cache-Control": "no-store"})


@app.get("/api/cases/{case_id}/report.xlsx")
def workbook(case_id: str) -> Response:
    out = io.BytesIO()
    build_workbook(_get(case_id).report).save(out)
    return Response(
        out.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="report.xlsx"'},
    )
