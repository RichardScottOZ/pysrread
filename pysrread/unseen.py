"""Privacy-safe tracker and CLI scanner for unexpected / unseen structural features in Surpac files.

Run ``python -m pysrread.unseen <file_or_dir>`` to generate an anonymized structural
summary safe to paste into GitHub issues (never prints file paths, model names,
attribute names, coordinates, grades, or string contents).
"""

from __future__ import annotations

import argparse
import collections
import pathlib
import sys

from ._tracker import UnseenTracker

__all__ = ["UnseenTracker", "main"]


def _scan_one(path: pathlib.Path) -> dict[str, object]:
    from .readers import read_dtm, read_mdl, read_str

    ext = path.suffix.lower()
    if ext == ".mdl":
        mdl = read_mdl(path)
        type_counts = collections.Counter(
            "calc" if a.calculated else f"0x{a.type_code:02x}" for a in mdl.attributes
        )
        depths = sorted({b.depth for b in mdl.blocks})
        return {
            "ext": ".mdl",
            "version": mdl.version,
            "header_ints": mdl.header_ints,
            "n_attrs": len(mdl.attributes),
            "attr_types": dict(sorted(type_counts.items())),
            "n_blocks": len(mdl.blocks),
            "depth_range": (depths[0], depths[-1]) if depths else None,
            "n_strings": len(mdl.string_table),
            "has_footer": bool(mdl.footer_text),
            "eof_remainder_bytes": mdl.eof_remainder_bytes,
            "unseen_kinds": sorted({ev.split(":", 1)[0] for ev in mdl.unseen.events}),
        }
    if ext == ".dtm":
        dtm = read_dtm(path)
        return {
            "ext": ".dtm",
            "format": "binary" if dtm.is_binary else "ascii",
            "n_points": len(dtm.points),
            "n_triangles": len(dtm.triangles),
            "n_trisolations": len(dtm.trisolations),
            "unseen_kinds": sorted({ev.split(":", 1)[0] for ev in dtm.unseen.events}),
        }
    if ext == ".str":
        sf = read_str(path)
        return {
            "ext": ".str",
            "format": "binary" if sf.is_binary else "ascii",
            "n_strings": len(sf.strings),
            "n_points": len(sf.all_points),
            "unseen_kinds": sorted({ev.split(":", 1)[0] for ev in sf.unseen.events}),
        }
    return {"ext": ext, "skipped": True}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="python -m pysrread.unseen",
        description="Privacy-safe structural scanner for GEOVIA Surpac (.str, .dtm, .mdl) files.",
    )
    ap.add_argument("target", type=pathlib.Path, help="Surpac file or directory to scan")
    args = ap.parse_args(argv)

    paths = (
        [args.target]
        if args.target.is_file()
        else sorted(p for p in args.target.rglob("*") if p.suffix.lower() in {".str", ".dtm", ".mdl"})
    )
    if not paths:
        print("No .str, .dtm, or .mdl files found.", file=sys.stderr)
        return 1

    print(f"pysrread.unseen privacy-safe structural scan ({len(paths)} file(s))")
    print("Note: No filenames, model names, attribute names, coordinates, or grades are printed.\n")

    any_unseen = False
    for idx, p in enumerate(paths, 1):
        try:
            info = _scan_one(p)
        except Exception as exc:
            any_unseen = True
            print(f"[{idx:03d}] {p.suffix.lower()} ERROR: {type(exc).__name__}")
            continue
        if info.get("skipped"):
            continue
        if info.get("unseen_kinds") or info.get("eof_remainder_bytes", 0):
            any_unseen = True
        summary = " ".join(f"{k}={v}" for k, v in info.items() if k != "ext")
        print(f"[{idx:03d}] {info['ext']:4s} | {summary}")

    print("\nStatus:", "UNSEEN/REMAINDER DETECTED" if any_unseen else "CLEAN (0 unseen events, 0 B remainder)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
