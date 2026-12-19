"""Small logging helper so every module logs consistently."""
from __future__ import annotations

import logging

from claims_intake.config import get_settings

_CONFIGURED = False


def get_logger(name: str) -> logging.Logger:
    global _CONFIGURED
    if not _CONFIGURED:
        logging.basicConfig(
            level=get_settings().log_level,
            format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
            datefmt="%H:%M:%S",
        )
        # quiet noisy third-party libraries (HTTP request spam, HF token nags, etc.)
        for noisy in ("httpx", "httpcore", "urllib3", "sentence_transformers",
                      "transformers", "filelock"):
            logging.getLogger(noisy).setLevel(logging.WARNING)
        logging.getLogger("huggingface_hub").setLevel(logging.ERROR)
        _CONFIGURED = True
    return logging.getLogger(name)
