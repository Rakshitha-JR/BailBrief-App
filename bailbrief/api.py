"""Same-origin HTTP interface for BailBrief search and document lookup."""

from atexit import register
from contextlib import ExitStack
from hashlib import sha256
import json
from pathlib import Path
import re

from flask import Flask, request
from werkzeug.exceptions import BadRequest, RequestEntityTooLarge, UnsupportedMediaType

from .config import Config
from .generation import Explainer, Settings, answer_response
from .retrieval import Retriever


PDF_LIMIT = 1_048_576
API_ERRORS = {"invalid_input": 400, "case_not_found": 404, "temporarily_unavailable": 503}


def load_pdf_index(path: Path) -> dict[str, list[str]]:
    if not path.is_file():
        return {}
    if path.stat().st_size > 150_000:
        raise ValueError("Invalid PDF fingerprint index.")
    index = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(index, dict) or any(
        not re.fullmatch(r"[a-f0-9]{64}", fingerprint)
        or not isinstance(case_ids, list) or not case_ids
        or any(not isinstance(case_id, str) or not re.fullmatch(r"[0-9]{4}", case_id) for case_id in case_ids)
        for fingerprint, case_ids in index.items()
    ):
        raise ValueError("Invalid PDF fingerprint index.")
    return index


def create_app(config: dict | None = None, *, explainer: Explainer | None = None) -> Flask:
    app = Flask(__name__)
    app.config.from_object(Config)
    app.config.from_prefixed_env(prefix="BAILBRIEF")
    if config:
        app.config.update(config)
    app.logger.setLevel(app.config["LOG_LEVEL"])
    bundle = Path(app.config["BUNDLE_DIR"])
    model = Path(app.config["MODEL_DIR"])
    pdf_index = load_pdf_index(Path(app.config["PDF_INDEX"]))
    if app.config["REQUIRE_ASSETS"] and not (
        pdf_index and (bundle / "manifest.json").is_file() and (bundle / "cases.sqlite3").is_file()
        and (bundle / "chroma/chroma.sqlite3").is_file() and (model / "model_optimized.onnx").is_file()
    ):
        raise RuntimeError("BailBrief deployment assets are missing.")
    if explainer is None:
        resources = ExitStack()
        settings = Settings.from_env()
        retriever = resources.enter_context(Retriever(bundle, model, threads=1))
        explainer = resources.enter_context(Explainer(retriever, settings, evidence_only=True))
        register(resources.close)

    @app.before_request
    def protect_api():
        if request.path.startswith("/api/") and request.headers.get("Sec-Fetch-Site") == "cross-site":
            return {"status": "declined", "message": "Open BailBrief to submit a request."}, 403

    @app.after_request
    def browser_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self' https://cdn.jsdelivr.net; "
            "font-src 'self' https://fonts.gstatic.com; style-src 'self' https://fonts.googleapis.com; "
            "img-src 'self' data:; object-src 'none'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'"
        )
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.errorhandler(RequestEntityTooLarge)
    def too_large(_error):
        return {"status": "invalid_input", "message": "The request exceeds the upload or question limit."}, 413

    @app.errorhandler(BadRequest)
    @app.errorhandler(UnsupportedMediaType)
    def invalid_request(error):
        return {"status": "invalid_input", "message": "The request format is invalid."}, error.code

    @app.get("/")
    def index():
        return app.send_static_file("index.html")

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.post("/api/answer")
    def answer():
        request.max_content_length = 16_384
        body = request.get_json()
        if not isinstance(body, dict) or "question" not in body or body.keys() - {"question", "case_id"}:
            return answer_response("invalid_input", "Include a question and, optionally, a dataset case ID."), 400
        case_id = body.get("case_id")
        if case_id is not None and (not isinstance(case_id, str) or not re.fullmatch(r"[0-9]{4}", case_id)):
            return answer_response("invalid_input", "Enter a four-digit dataset case ID."), 400
        result = explainer.explain(body["question"], case_id=case_id)
        return result, API_ERRORS.get(result["status"], 200)

    @app.post("/api/pdf")
    def identify_pdf():
        if not pdf_index:
            return {"status": "temporarily_unavailable", "message": "PDF lookup is temporarily unavailable."}, 503
        if request.mimetype != "multipart/form-data":
            return {"status": "invalid_input", "message": "Upload one PDF in the pdf form field."}, 415
        files = request.files.getlist("pdf")
        if len(files) != 1 or len(request.files) != 1 or request.form:
            return {"status": "invalid_input", "message": "Upload one PDF."}, 400
        with files[0].stream as upload:
            header = upload.read(5)
            if header != b"%PDF-":
                return {"status": "invalid_input", "message": "Choose a valid PDF."}, 415
            fingerprint = sha256(header)
            size = len(header)
            while block := upload.read(65536):
                size += len(block)
                if size > PDF_LIMIT:
                    raise RequestEntityTooLarge()
                fingerprint.update(block)
        case_ids = pdf_index.get(fingerprint.hexdigest())
        if case_ids is None:
            return {"status": "case_not_found", "message": "This PDF does not match a judgment in the dataset."}, 404
        if len(case_ids) != 1:
            return {"status": "clarification_needed", "message": "This PDF matches more than one dataset case. Enter the case ID you want.",
                    "case_ids": case_ids}
        case_id = case_ids[0]
        return {"status": "ok", "case_id": case_id, "message": f"Matched dataset case {case_id}."}

    return app
