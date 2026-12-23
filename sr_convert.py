#!/usr/bin/env python3
"""CLI converter for GEOVIA Surpac files (.str, .dtm, .mdl) -> open formats
(.obj, .csv, .parquet, .vtp, .vtu, .geoh5).
"""

from __future__ import annotations

import argparse
import csv
import pathlib
import sys
from typing import Any

import numpy as np

from pysrread import read_dtm, read_mdl, read_str


def _require(pkg: str) -> Any:
    try:
        return __import__(pkg)
    except ImportError as exc:
        raise RuntimeError(f"Export format requires optional package {pkg!r} (pip install {pkg})") from exc


def export_dtm(dtm_path: pathlib.Path, out_path: pathlib.Path, str_path: pathlib.Path | None = None) -> int:
    dtm = read_dtm(dtm_path, str_path=str_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    oext = out_path.suffix.lower()

    if oext == ".obj":
        with out_path.open("w", encoding="utf-8") as f:
            f.write(f"# Exported from {dtm_path.name} by pysrread\n")
            for x, y, z in dtm.points:
                f.write(f"v {x:.6f} {y:.6f} {z:.6f}\n")
            for i, j, k in dtm.triangles:
                f.write(f"f {i + 1} {j + 1} {k + 1}\n")
    elif oext == ".vtp":
        pv = _require("pyvista")
        pts = np.asarray(dtm.points, dtype=np.float64)
        tris = np.asarray(dtm.triangles, dtype=np.int64)
        faces = np.hstack([np.full((len(tris), 1), 3, dtype=np.int64), tris]).ravel()
        mesh = pv.PolyData(pts, faces)
        mesh.save(str(out_path))
    elif oext == ".geoh5":
        from geoh5py.objects import Surface
        from geoh5py.workspace import Workspace

        if out_path.exists():
            out_path.unlink()
        with Workspace.create(str(out_path)) as ws:
            Surface.create(
                ws,
                name=dtm_path.stem,
                vertices=np.asarray(dtm.points, dtype=np.float64),
                cells=np.asarray(dtm.triangles, dtype=np.uint32),
            )
    else:
        raise ValueError(f"Unsupported .dtm output format {oext!r} (expected .obj, .vtp, .geoh5)")

    print(f"[OK] {dtm_path.name}: {len(dtm.points):,} verts, {len(dtm.triangles):,} tris -> {out_path}")
    return 0


def export_str(str_path: pathlib.Path, out_path: pathlib.Path) -> int:
    sf = read_str(str_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    oext = out_path.suffix.lower()

    if oext == ".csv":
        with out_path.open("w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["string_id", "x", "y", "z", "descriptors"])
            for st in sf.strings:
                for (x, y, z), desc in zip(st.points, st.descriptors, strict=False):
                    w.writerow([st.string_id, x, y, z, ";".join(desc)])
    elif oext == ".parquet":
        pa = _require("pyarrow")
        pq = __import__("pyarrow.parquet", fromlist=["write_table"])
        rows_sid, rows_x, rows_y, rows_z, rows_d = [], [], [], [], []
        for st in sf.strings:
            for (x, y, z), desc in zip(st.points, st.descriptors, strict=False):
                rows_sid.append(st.string_id)
                rows_x.append(x)
                rows_y.append(y)
                rows_z.append(z)
                rows_d.append(";".join(desc))
        tbl = pa.table(
            {"string_id": rows_sid, "x": rows_x, "y": rows_y, "z": rows_z, "descriptors": rows_d}
        )
        pq.write_table(tbl, str(out_path))
    elif oext == ".vtp":
        pv = _require("pyvista")
        pts = []
        lines = []
        sids = []
        offset = 0
        for st in sf.strings:
            if len(st.points) < 2:
                continue
            pts.extend(st.points)
            n = len(st.points)
            lines.append(n)
            lines.extend(range(offset, offset + n))
            sids.append(st.string_id)
            offset += n
        poly = pv.PolyData(np.asarray(pts, dtype=np.float64), lines=np.asarray(lines, dtype=np.int64))
        poly.cell_data["string_id"] = np.asarray(sids, dtype=np.int32)
        poly.save(str(out_path))
    elif oext == ".geoh5":
        from geoh5py.objects import Curve
        from geoh5py.workspace import Workspace

        if out_path.exists():
            out_path.unlink()
        pts = []
        cells = []
        offset = 0
        for st in sf.strings:
            if len(st.points) < 2:
                continue
            pts.extend(st.points)
            for k in range(len(st.points) - 1):
                cells.append((offset + k, offset + k + 1))
            offset += len(st.points)
        with Workspace.create(str(out_path)) as ws:
            Curve.create(
                ws,
                name=str_path.stem,
                vertices=np.asarray(pts, dtype=np.float64),
                cells=np.asarray(cells, dtype=np.uint32),
            )
    else:
        raise ValueError(f"Unsupported .str output format {oext!r} (expected .csv, .parquet, .vtp, .geoh5)")

    print(f"[OK] {str_path.name}: {len(sf.strings):,} strings, {len(sf.all_points):,} pts -> {out_path}")
    return 0


def export_mdl(mdl_path: pathlib.Path, out_path: pathlib.Path, max_blocks: int | None = None) -> int:
    mdl = read_mdl(mdl_path, max_blocks=max_blocks)
    stored = [a for a in mdl.attributes if not a.calculated]
    stored_names = [a.name for a in stored]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    oext = out_path.suffix.lower()

    if oext == ".csv":
        with out_path.open("w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["code", "depth", "x", "y", "z", "dx", "dy", "dz", *stored_names])
            for b in mdl.blocks:
                w.writerow([b.code, b.depth, b.x, b.y, b.z, b.dx, b.dy, b.dz, *[b.values.get(n, "") for n in stored_names]])
    elif oext == ".parquet":
        pa = _require("pyarrow")
        pq = __import__("pyarrow.parquet", fromlist=["write_table"])
        cols: dict[str, Any] = {
            "code": np.array([b.code for b in mdl.blocks], dtype=np.uint64),
            "depth": np.array([b.depth for b in mdl.blocks], dtype=np.uint8),
            "x": np.array([b.x for b in mdl.blocks], dtype=np.float64),
            "y": np.array([b.y for b in mdl.blocks], dtype=np.float64),
            "z": np.array([b.z for b in mdl.blocks], dtype=np.float64),
            "dx": np.array([b.dx for b in mdl.blocks], dtype=np.float64),
            "dy": np.array([b.dy for b in mdl.blocks], dtype=np.float64),
            "dz": np.array([b.dz for b in mdl.blocks], dtype=np.float64),
        }
        for name in stored_names:
            cols[name] = [b.values.get(name) for b in mdl.blocks]
        pq.write_table(pa.table(cols), str(out_path))
    elif oext == ".vtu":
        pv = _require("pyvista")
        n = len(mdl.blocks)
        cx = np.array([b.x for b in mdl.blocks], dtype=np.float64)
        cy = np.array([b.y for b in mdl.blocks], dtype=np.float64)
        cz = np.array([b.z for b in mdl.blocks], dtype=np.float64)
        hx = np.array([b.dx * 0.5 for b in mdl.blocks], dtype=np.float64)
        hy = np.array([b.dy * 0.5 for b in mdl.blocks], dtype=np.float64)
        hz = np.array([b.dz * 0.5 for b in mdl.blocks], dtype=np.float64)
        # 8 corners per VTK_HEXAHEDRON cell (cell type 12)
        offsets = np.array(
            [[-1, -1, -1], [1, -1, -1], [1, 1, -1], [-1, 1, -1],
             [-1, -1, 1], [1, -1, 1], [1, 1, 1], [-1, 1, 1]],
            dtype=np.float64,
        )
        pts = np.empty((n, 8, 3), dtype=np.float64)
        pts[:, :, 0] = cx[:, None] + hx[:, None] * offsets[None, :, 0]
        pts[:, :, 1] = cy[:, None] + hy[:, None] * offsets[None, :, 1]
        pts[:, :, 2] = cz[:, None] + hz[:, None] * offsets[None, :, 2]
        pts = pts.reshape(-1, 3)
        conn = np.arange(n * 8, dtype=np.int64).reshape(n, 8)
        cells = np.hstack([np.full((n, 1), 8, dtype=np.int64), conn]).ravel()
        celltypes = np.full(n, pv.CellType.HEXAHEDRON, dtype=np.uint8)
        grid = pv.UnstructuredGrid(cells, celltypes, pts)
        grid.cell_data["depth"] = np.array([b.depth for b in mdl.blocks], dtype=np.int32)
        for a in stored:
            vals = [b.values.get(a.name) for b in mdl.blocks]
            if a.type_code == 0x03:
                grid.cell_data[a.name] = np.asarray(vals, dtype=str)
            elif a.type_code == 0x01:
                grid.cell_data[a.name] = np.asarray(vals, dtype=np.int32)
            else:
                grid.cell_data[a.name] = np.asarray(vals, dtype=np.float64)
        grid.save(str(out_path))
    elif oext == ".geoh5":
        from geoh5py.objects import Points
        from geoh5py.workspace import Workspace

        if out_path.exists():
            out_path.unlink()
        verts = np.array([(b.x, b.y, b.z) for b in mdl.blocks], dtype=np.float64)
        with Workspace.create(str(out_path)) as ws:
            pts_obj = Points.create(ws, name=mdl_path.stem, vertices=verts)
            data_dict: dict[str, dict[str, Any]] = {
                "depth": {"values": np.array([b.depth for b in mdl.blocks], dtype=np.int32)},
                "dx": {"values": np.array([b.dx for b in mdl.blocks], dtype=np.float64)},
                "dy": {"values": np.array([b.dy for b in mdl.blocks], dtype=np.float64)},
                "dz": {"values": np.array([b.dz for b in mdl.blocks], dtype=np.float64)},
            }
            for a in stored:
                if a.type_code in (0x02, 0x12):
                    data_dict[a.name] = {"values": np.array([b.values.get(a.name, 0.0) for b in mdl.blocks], dtype=np.float64)}
                elif a.type_code == 0x01:
                    data_dict[a.name] = {"values": np.array([b.values.get(a.name, 0) for b in mdl.blocks], dtype=np.int32)}
            pts_obj.add_data(data_dict)
    else:
        raise ValueError(f"Unsupported .mdl output format {oext!r} (expected .csv, .parquet, .vtu, .geoh5)")

    print(
        f"[OK] {mdl_path.name} ({mdl.version}): {len(mdl.blocks):,} blocks, "
        f"{len(stored_names)} stored attrs (rem={mdl.eof_remainder_bytes} B) -> {out_path}"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Convert GEOVIA Surpac .str/.dtm/.mdl files to open formats")
    ap.add_argument("input", type=pathlib.Path, help="Input .str, .dtm, or .mdl file")
    ap.add_argument(
        "-o", "--output", type=pathlib.Path, required=True,
        help="Output file (.obj, .csv, .parquet, .vtp, .vtu, .geoh5)",
    )
    ap.add_argument("--str", dest="str_path", type=pathlib.Path, default=None, help="Explicit sibling .str file for .dtm")
    ap.add_argument("--max-blocks", type=int, default=None, help="Optional block limit for .mdl export")
    args = ap.parse_args(argv)

    ext = args.input.suffix.lower()
    if ext == ".dtm":
        return export_dtm(args.input, args.output, str_path=args.str_path)
    if ext == ".str":
        return export_str(args.input, args.output)
    if ext == ".mdl":
        return export_mdl(args.input, args.output, max_blocks=args.max_blocks)
    print(f"Unsupported extension: {ext}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
