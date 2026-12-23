#!/usr/bin/env python3
"""CLI converter for GEOVIA Surpac files (.str, .dtm, .mdl) -> open formats (.obj, .csv, .parquet)."""

from __future__ import annotations

import argparse
import csv
import pathlib
import sys

from pysrread import read_dtm, read_mdl, read_str


def export_dtm_obj(dtm_path: pathlib.Path, out_path: pathlib.Path, str_path: pathlib.Path | None = None) -> int:
    dtm = read_dtm(dtm_path, str_path=str_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as f:
        f.write(f"# Exported from {dtm_path.name} by pysrread\n")
        for x, y, z in dtm.points:
            f.write(f"v {x:.6f} {y:.6f} {z:.6f}\n")
        for i, j, k in dtm.triangles:
            f.write(f"f {i + 1} {j + 1} {k + 1}\n")
    print(f"[OK] {dtm_path.name}: {len(dtm.points)} verts, {len(dtm.triangles)} tris -> {out_path}")
    return 0


def export_str_csv(str_path: pathlib.Path, out_path: pathlib.Path) -> int:
    sf = read_str(str_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["string_id", "x", "y", "z", "descriptors"])
        for st in sf.strings:
            for (x, y, z), desc in zip(st.points, st.descriptors, strict=False):
                w.writerow([st.string_id, x, y, z, ";".join(desc)])
    print(f"[OK] {str_path.name}: {len(sf.strings)} strings, {len(sf.all_points)} pts -> {out_path}")
    return 0


def export_mdl_csv(mdl_path: pathlib.Path, out_path: pathlib.Path, max_blocks: int | None = None) -> int:
    mdl = read_mdl(mdl_path, max_blocks=max_blocks)
    stored_names = [a.name for a in mdl.attributes if not a.calculated]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["code", "depth", "x", "y", "z", "dx", "dy", "dz", *stored_names])
        for b in mdl.blocks:
            w.writerow([b.code, b.depth, b.x, b.y, b.z, b.dx, b.dy, b.dz, *[b.values.get(n, "") for n in stored_names]])
    print(
        f"[OK] {mdl_path.name} ({mdl.version}): {len(mdl.blocks):,} blocks, "
        f"{len(stored_names)} stored attrs (rem={mdl.eof_remainder_bytes} B) -> {out_path}"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Convert GEOVIA Surpac .str/.dtm/.mdl files to open formats")
    ap.add_argument("input", type=pathlib.Path, help="Input .str, .dtm, or .mdl file")
    ap.add_argument("-o", "--output", type=pathlib.Path, required=True, help="Output file (.obj or .csv)")
    ap.add_argument("--str", dest="str_path", type=pathlib.Path, default=None, help="Explicit sibling .str file for .dtm")
    ap.add_argument("--max-blocks", type=int, default=None, help="Optional block limit for .mdl export")
    args = ap.parse_args(argv)

    ext = args.input.suffix.lower()
    if ext == ".dtm":
        return export_dtm_obj(args.input, args.output, str_path=args.str_path)
    if ext == ".str":
        return export_str_csv(args.input, args.output)
    if ext == ".mdl":
        return export_mdl_csv(args.input, args.output, max_blocks=args.max_blocks)
    print(f"Unsupported extension: {ext}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
