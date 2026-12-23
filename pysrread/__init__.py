"""Clean-room, read-only pure-Python readers for GEOVIA Surpac formats (.str, .dtm, .mdl)."""

from __future__ import annotations

from .readers import (
    SurpacDtmFile,
    SurpacMdlAttribute,
    SurpacMdlBlock,
    SurpacMdlFile,
    SurpacStrFile,
    SurpacString,
    SurpacTrisolation,
    read_dtm,
    read_mdl,
    read_str,
)
from .unseen import UnseenTracker

__version__ = "0.1.0"
__all__ = [
    "__version__",
    "SurpacDtmFile",
    "SurpacMdlAttribute",
    "SurpacMdlBlock",
    "SurpacMdlFile",
    "SurpacStrFile",
    "SurpacString",
    "SurpacTrisolation",
    "UnseenTracker",
    "read_dtm",
    "read_mdl",
    "read_str",
]
