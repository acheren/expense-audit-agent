"""CORD v2 direct file download, SHA-256 verification, and sealed split enforcement."""

from .cord import (
    CORD_OFFICIAL_FILES,
    DEFAULT_DATA_DIR,
    DEFAULT_MANIFEST_PATH,
    CordDatasetLoader,
    CordSample,
    SealedSplitAccessError,
    detect_image_mime,
    download_and_seal_cord_v2,
    sha256_file,
)

__all__ = [
    "CORD_OFFICIAL_FILES",
    "DEFAULT_DATA_DIR",
    "DEFAULT_MANIFEST_PATH",
    "CordDatasetLoader",
    "CordSample",
    "SealedSplitAccessError",
    "detect_image_mime",
    "download_and_seal_cord_v2",
    "sha256_file",
]
