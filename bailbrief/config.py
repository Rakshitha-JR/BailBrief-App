"""Flask settings shared by local and hosted instances."""


class Config:
    LOG_LEVEL = "INFO"
    BUNDLE_DIR = "artifacts/bundle"
    MODEL_DIR = "artifacts/models/bge-small-en-v1.5"
    PDF_INDEX = "artifacts/pdf-index.json"
    REQUIRE_ASSETS = False
    MAX_CONTENT_LENGTH = 1100000
    MAX_FORM_MEMORY_SIZE = 131072
    MAX_FORM_PARTS = 2
