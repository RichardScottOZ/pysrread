"""Clean-room, read-only pure-Python readers for GEOVIA Surpac formats (.str, .dtm, .mdl)."""

from __future__ import annotations

from ._tracker import UnseenTracker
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
