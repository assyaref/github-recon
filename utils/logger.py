"""File logger with automatic credential redaction."""
from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler

from core.security import redact

_CONFIGURED = False


class RedactFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = redact(str(record.msg))
        if record.args:
            record.args = tuple(redact(str(a)) for a in record.args)
        return True


def get_logger(name: str) -> logging.Logger:
    global _CONFIGURED
    root = logging.getLogger("recon")
    if not _CONFIGURED:
        _CONFIGURED = True
        root.setLevel(logging.INFO)
        root.propagate = False
        try:
            from config.settings import LOG_DIR
            LOG_DIR.mkdir(parents=True, exist_ok=True)
            handler: logging.Handler = RotatingFileHandler(LOG_DIR / "recon.log", maxBytes=1_000_000,
                                                           backupCount=3, encoding="utf-8")
        except OSError:
            handler = logging.NullHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        handler.addFilter(RedactFilter())
        root.addHandler(handler)
    return root.getChild(name)
