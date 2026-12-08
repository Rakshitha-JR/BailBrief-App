"""Build the runtime index from the pinned public dataset during deployment."""

import argparse
from collections import Counter
from contextlib import closing
from hashlib import file_digest
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from zipfile import ZipFile

from .build_index import artifact_hashes, build_index
from .catalog import CATALOG_NAME, EVIDENCE_FIELDS, open_catalog
from .chunking import build_chunks
from .embeddings import prepare_model
from .generation import validate_case_reference
from .ingestion import (
    EXPECTED_IDS,
    case_redactor,
    clean_dataset,
    digest,
    load_records,
    normalize_record,
    reference_name_pattern,
    validate_record,
)


REVISION = "c03ff2a3e3eed2f577ed69d99f8ed1e10d097569"
SOURCE_URL = f"https://huggingface.co/datasets/SnehaDeshmukh/IndianBailJudgments-1200/resolve/{REVISION}/"
JSON_FILE = "indian_bail_judgments.json"
CSV_FILE = "indian_bail_judgments.csv"
PDF_ARCHIVE = "IndianBailJudgments-1200_PDFS.zip"
SOURCE_SHA256 = {
    JSON_FILE: "a229fc91cfe632de6788909cf04b13ae6f57f6dc9453637f082a233e9da17770",
    CSV_FILE: "44875a990bf3f79ceda5ed44cfc4b2329f13c4f593b061173272b12fc48f15ab",
    PDF_ARCHIVE: "169b0bcf453d4345049c1b34c220d55e8ecda23c84b9f2d6a4d1bfcbf35b2d99",
}
PDF_INDEX = "pdf-index.json"


def get_source(name: str, destination: Path, local: Path | None = None) -> None:
    if local is None:
        with urlopen(SOURCE_URL + name + "?download=true", timeout=90) as response, destination.open("wb") as writer:
            shutil.copyfileobj(response, writer, 65536)
    else:
        shutil.copyfile(local, destination)
    if digest(destination) != SOURCE_SHA256[name]:
        raise ValueError(f"The source file {name} did not match its published checksum.")


def read_manifest(bundle: Path) -> dict:
    manifest = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
    if (
        manifest["artifact_sha256"] != artifact_hashes(bundle)
        or manifest["verification"]["cases_verified"] != len(EXPECTED_IDS)
        or manifest["verification"]["vectors_verified"] != manifest["spec"]["chunks_expected"]
        or manifest["spec"]["source_sha256"] != {name: SOURCE_SHA256[name] for name in (JSON_FILE, CSV_FILE)}
    ):
        raise ValueError("The deployment bundle failed verification.")
    return manifest


def audit_catalog(bundle: Path, staging: Path, data: Path, manifest: dict) -> dict[str, str]:
    sanitized = staging / "sanitized.jsonl"
    if digest(sanitized) != manifest["spec"]["input_sha256"][sanitized.name]:
        raise ValueError("The sanitized catalog differs from the verified build.")
    raw, _ = load_records(data / JSON_FILE, data / CSV_FILE)
    normalized = {case_id: normalize_record(record, Counter()) for case_id, record in raw.items()}
    references = reference_name_pattern(normalized.values())
    case_files = {}
    with sanitized.open(encoding="utf-8") as rows, closing(open_catalog(bundle / CATALOG_NAME)) as catalog:
        if catalog.execute("SELECT count(*) FROM cases").fetchone()[0] != len(EXPECTED_IDS):
            raise ValueError("The catalog has unexpected case coverage.")
        for line in rows:
            clean = json.loads(line)
            case_id = clean["case_id"]
            validate_record(clean, raw[case_id], case_redactor(normalized[case_id]), references)
            case = catalog.execute("SELECT * FROM cases WHERE case_id = ?", (case_id,)).fetchone()
            reference = {field: clean[field] for field in ("case_id", "source_filename", "court", "date")}
            validate_case_reference(reference)
            if (
                case is None or any(case[field] != value for field, value in reference.items())
                or json.loads(case["fields_json"]) != {field: clean[field] for field in EVIDENCE_FIELDS}
            ):
                raise ValueError(f"The catalog differs from the reviewed record for case {case_id}.")
            case_files[case_id] = clean["source_filename"]
    if case_files.keys() != EXPECTED_IDS:
        raise ValueError("The reviewed cases differ from the dataset.")
    return case_files


def fingerprint_pdfs(archive: Path, case_files: dict[str, str]) -> dict[str, list[str]]:
    fingerprints = {}
    with ZipFile(archive) as source:
        members = {Path(entry.filename).name: entry for entry in source.infolist() if not entry.is_dir()}
        for case_id, filename in case_files.items():
            entry = members[filename]
            if entry.file_size > 1_048_576:
                raise ValueError(f"The original PDF for case {case_id} exceeds the upload limit.")
            with source.open(entry) as stream:
                if stream.read(5) != b"%PDF-":
                    raise ValueError(f"The original file for case {case_id} is not a PDF.")
                stream.seek(0)
                fingerprint = file_digest(stream, "sha256").hexdigest()
            fingerprints.setdefault(fingerprint, []).append(case_id)
    return fingerprints


def prepare(destination: Path, data: Path | None = None, pdf_archive: Path | None = None, model: Path | None = None) -> None:
    destination = destination.resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        read_manifest(destination / "bundle")
        prepare_model(destination / "model")
        index_path = destination / PDF_INDEX
        if digest(index_path) != (destination / "pdf-index.sha256").read_text(encoding="ascii"):
            raise ValueError("The PDF index differs from the verified build.")
        print("Reused verified BailBrief deployment assets.")
        return
    with TemporaryDirectory(prefix="render-build-", dir=destination.parent) as temporary:
        scratch = Path(temporary)
        source = scratch / "source"
        source.mkdir()
        for name in (JSON_FILE, CSV_FILE):
            get_source(name, source / name, data / name if data else None)
        get_source(PDF_ARCHIVE, scratch / PDF_ARCHIVE, pdf_archive)
        runtime = scratch / "runtime"
        runtime.mkdir()
        staging = scratch / "staging"
        model_dir = runtime / "model"
        if model is not None:
            shutil.copytree(model, model_dir)
        prepare_model(model_dir)
        clean_dataset(source, staging)
        build_chunks(staging, source, model_dir / "tokenizer.json")
        bundle = runtime / "bundle"
        report = build_index(staging, bundle, model_dir, batch_size=24, threads=2)
        cases = audit_catalog(bundle, staging, source, read_manifest(bundle))
        fingerprints = fingerprint_pdfs(scratch / PDF_ARCHIVE, cases)
        index_path = runtime / PDF_INDEX
        index_path.write_text(json.dumps(fingerprints, sort_keys=True), encoding="utf-8")
        (runtime / "pdf-index.sha256").write_text(digest(index_path), encoding="ascii")
        (runtime / ".bundle.lock").unlink(missing_ok=True)
        runtime.replace(destination)
    print(f"Verified {len(cases)} cases, {report['verification']['vectors_verified']} vectors "
          f"and {len(fingerprints)} PDF fingerprints.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--destination", type=Path, default=Path("artifacts/render-v1"))
    parser.add_argument("--data-dir", type=Path, help="Optional copy of the original dataset files.")
    parser.add_argument("--pdf-archive", type=Path, help="Optional copy of the original PDF ZIP.")
    parser.add_argument("--model-dir", type=Path, help="Optional copy of the pinned model files.")
    args = parser.parse_args()
    prepare(args.destination, args.data_dir, args.pdf_archive, args.model_dir)


if __name__ == "__main__":
    main()
