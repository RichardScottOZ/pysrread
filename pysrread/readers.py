"""Clean-room, read-only pure-Python readers for GEOVIA Surpac formats:

- ``read_str(path)``: Surpac ASCII & Surpac 6.9+ binary string files (``.str``)
- ``read_dtm(path, str_path=None)``: Surpac ASCII & Surpac 6.9+ binary DTM / wireframe triangulations (``.dtm``)
- ``read_mdl(path)``: Surpac binary octree block models (``.mdl`` Version 3.0 & 4.0)

Derived strictly from publicly archived government exploration reports and open community documentation.
"""

from __future__ import annotations

import math
import pathlib
import re
import struct
from dataclasses import dataclass, field
from typing import Any

from ._tracker import UnseenTracker


def _read_cstr(buf: bytes, pos: int) -> tuple[str, int]:
    end = buf.index(b"\x00", pos)
    return buf[pos:end].decode("latin-1", "replace"), end + 1


def _read_ascii_cstr(buf: bytes, pos: int, end_pos: int, label: str, path: pathlib.Path) -> tuple[str, int]:
    nul = buf.find(b"\x00", pos, end_pos)
    if nul == -1:
        raise ValueError(f"{path}: unterminated {label} at byte offset {pos}")
    raw = buf[pos:nul]
    try:
        text = raw.decode("ascii")
    except UnicodeDecodeError as exc:
        raise ValueError(f"{path}: non-ASCII {label} at byte offset {pos}") from exc
    if any((ord(ch) < 32 and ch != "\t") or ord(ch) == 127 for ch in text):
        raise ValueError(f"{path}: control byte in {label} at byte offset {pos}")
    return text, nul + 1


def _read_ascii_line(buf: bytes, pos: int, label: str, path: pathlib.Path) -> tuple[str, int]:
    nl = buf.find(b"\n", pos)
    if nl == -1:
        raise ValueError(f"{path}: missing newline after {label} at byte offset {pos}")
    raw = buf[pos:nl].rstrip(b"\r")
    try:
        text = raw.decode("ascii")
    except UnicodeDecodeError as exc:
        raise ValueError(f"{path}: non-ASCII {label} at byte offset {pos}") from exc
    return text, nl + 1


# ---------------------------------------------------------------------------
# Surpac ASCII & Binary String (.str)
# ---------------------------------------------------------------------------


@dataclass
class SurpacString:
    string_id: int
    points: list[tuple[float, float, float]]  # (x_easting, y_northing, z_elevation)
    descriptors: list[list[str]] = field(default_factory=list)


@dataclass
class SurpacStrFile:
    name: str
    date: str
    purpose: str
    styles: str
    axis_record: str
    strings: list[SurpacString]
    all_points: list[tuple[float, float, float]]  # real vertices only (x_easting, y_northing, z_elevation)
    record_points: list[tuple[float, float, float] | None] = field(default_factory=list)  # 1-based .dtm index slots (None on 0-breaks)
    is_binary: bool = False
    unseen: UnseenTracker = field(default_factory=UnseenTracker)


def _read_str_binary(p: pathlib.Path, data: bytes) -> SurpacStrFile:
    """Parse a Surpac 6.9+ binary ``.str`` file (big-endian)."""
    line1, pos = _read_ascii_line(data, 0, "STR header line 1", p)
    line2, pos = _read_ascii_line(data, pos, "STR header line 2", p)

    if data[pos : pos + 5] != b"\x00\x00\x00\x00\x00":
        raise ValueError(f"{p}: unrecognized binary STR prefix at byte offset {pos} (expected 5 NUL bytes)")
    pos += 5

    if not data.endswith(b"END\x00") or len(data) - 4 < pos:
        raise ValueError(f"{p}: missing terminal 'END\\0' marker in binary STR")
    end_pos = len(data) - 4

    hdr_parts = [part.strip() for part in line1.split(",")]
    name = hdr_parts[0] if len(hdr_parts) > 0 else p.stem
    date = hdr_parts[1] if len(hdr_parts) > 1 else ""
    purpose = hdr_parts[2] if len(hdr_parts) > 2 else ""
    styles = hdr_parts[3] if len(hdr_parts) > 3 else ""
    axis_record = line2.strip()

    strings: list[SurpacString] = []
    all_points: list[tuple[float, float, float]] = []
    record_points: list[tuple[float, float, float] | None] = []
    cur_pts: list[tuple[float, float, float]] = []
    cur_desc: list[list[str]] = []
    cur_id: int | None = None
    unseen = UnseenTracker()

    while pos < end_pos:
        rec_start = pos
        if pos + 28 > end_pos:
            raise ValueError(f"{p}: truncated binary STR record at byte offset {rec_start}")
        sid, y_val, x_val, z_val = struct.unpack_from(">iddd", data, pos)
        pos += 28

        if sid < 0:
            raise ValueError(f"{p}: negative string number {sid} at byte offset {rec_start}")
        if not (math.isfinite(y_val) and math.isfinite(x_val) and math.isfinite(z_val)):
            raise ValueError(f"{p}: non-finite coordinates at byte offset {rec_start}")

        # Special observed terminal break: exact 28-byte all-zero record directly before END\0 (no NUL desc)
        if pos == end_pos:
            if sid == 0 and y_val == 0.0 and x_val == 0.0 and z_val == 0.0:
                if cur_pts and cur_id is not None:
                    strings.append(SurpacString(string_id=cur_id, points=cur_pts, descriptors=cur_desc))
                    cur_pts = []
                    cur_desc = []
                    cur_id = None
                record_points.append(None)
                break
            raise ValueError(f"{p}: truncated final binary STR record (missing description NUL) at byte offset {rec_start}")

        desc_str, pos = _read_ascii_cstr(data, pos, end_pos, "STR description", p)

        if sid == 0:
            if y_val != 0.0 or x_val != 0.0 or z_val != 0.0 or desc_str != "":
                raise ValueError(f"{p}: malformed binary STR break record (non-zero payload) at byte offset {rec_start}")
            if cur_pts and cur_id is not None:
                strings.append(SurpacString(string_id=cur_id, points=cur_pts, descriptors=cur_desc))
                cur_pts = []
                cur_desc = []
                cur_id = None
            record_points.append(None)
            continue

        if cur_id is not None and sid != cur_id and cur_pts:
            strings.append(SurpacString(string_id=cur_id, points=cur_pts, descriptors=cur_desc))
            cur_pts = []
            cur_desc = []
        cur_id = sid
        pt = (x_val, y_val, z_val)
        cur_pts.append(pt)
        cur_desc.append([d.strip() for d in desc_str.split(",")] if desc_str else [])
        all_points.append(pt)
        record_points.append(pt)

    if cur_pts and cur_id is not None:
        strings.append(SurpacString(string_id=cur_id, points=cur_pts, descriptors=cur_desc))

    return SurpacStrFile(
        name=name,
        date=date,
        purpose=purpose,
        styles=styles,
        axis_record=axis_record,
        strings=strings,
        all_points=all_points,
        record_points=record_points,
        is_binary=True,
        unseen=unseen,
    )


def read_str(path: str | pathlib.Path) -> SurpacStrFile:
    """Parse a Surpac ASCII or Surpac 6.9+ binary ``.str`` file.

    Note: Surpac stores coordinates in ``string_id, Y (Northing), X (Easting), Z, D1..Dn`` order.
    Returned points are normalized to standard ``(x_easting, y_northing, z_elevation)``.
    ``record_points`` preserves 1-to-1 alignment with Surpac ``.dtm`` 1-based vertex indices
    (where ``0, 0, 0, 0`` segment-break lines still advance the record counter).
    """
    p = pathlib.Path(path)
    data = p.read_bytes()
    if not data:
        raise ValueError(f"{p}: empty .str file")

    if b"\x00" in data:
        return _read_str_binary(p, data)

    lines = data.decode("latin-1", errors="replace").splitlines()
    if not lines:
        raise ValueError(f"{p}: empty .str file")

    hdr_parts = [part.strip() for part in lines[0].split(",")]
    name = hdr_parts[0] if len(hdr_parts) > 0 else p.stem
    date = hdr_parts[1] if len(hdr_parts) > 1 else ""
    purpose = hdr_parts[2] if len(hdr_parts) > 2 else ""
    styles = hdr_parts[3] if len(hdr_parts) > 3 else ""
    axis_record = lines[1].strip() if len(lines) > 1 else ""

    strings: list[SurpacString] = []
    all_points: list[tuple[float, float, float]] = []
    record_points: list[tuple[float, float, float] | None] = []
    cur_pts: list[tuple[float, float, float]] = []
    cur_desc: list[list[str]] = []
    cur_id: int | None = None
    unseen = UnseenTracker()

    for ln in lines[2:]:
        s = ln.strip()
        if not s:
            continue
        parts = [x.strip() for x in s.split(",")]
        if len(parts) < 4:
            unseen.note("short_str_line", s[:60])
            continue
        try:
            sid = int(parts[0])
            y_val = float(parts[1])
            x_val = float(parts[2])
            z_val = float(parts[3])
        except ValueError:
            unseen.note("non_numeric_str_line", s[:60])
            continue

        if sid == 0:
            if cur_pts and cur_id is not None:
                strings.append(SurpacString(string_id=cur_id, points=cur_pts, descriptors=cur_desc))
                cur_pts = []
                cur_desc = []
                cur_id = None
            if len(parts) >= 5 and parts[4].upper() == "END":
                break
            # Segment break still occupies a 1-based slot in .dtm vertex numbering!
            record_points.append(None)
            continue

        if cur_id is not None and sid != cur_id and cur_pts:
            strings.append(SurpacString(string_id=cur_id, points=cur_pts, descriptors=cur_desc))
            cur_pts = []
            cur_desc = []
        cur_id = sid
        pt = (x_val, y_val, z_val)
        cur_pts.append(pt)
        cur_desc.append(parts[4:])
        all_points.append(pt)
        record_points.append(pt)

    if cur_pts and cur_id is not None:
        strings.append(SurpacString(string_id=cur_id, points=cur_pts, descriptors=cur_desc))

    return SurpacStrFile(
        name=name,
        date=date,
        purpose=purpose,
        styles=styles,
        axis_record=axis_record,
        strings=strings,
        all_points=all_points,
        record_points=record_points,
        is_binary=False,
        unseen=unseen,
    )


# ---------------------------------------------------------------------------
# Surpac ASCII & Binary DTM / Wireframe (.dtm)
# ---------------------------------------------------------------------------


@dataclass
class SurpacTrisolation:
    object_id: int
    trisolation_id: int
    attributes: dict[str, str]
    triangles: list[tuple[int, int, int]]  # 0-based vertex indices into paired .str all_points
    neighbours: list[tuple[int, int, int]] = field(default_factory=list)


@dataclass
class SurpacDtmFile:
    header: str
    str_reference: str
    points: list[tuple[float, float, float]]  # (x_easting, y_northing, z_elevation)
    trisolations: list[SurpacTrisolation]
    triangles: list[tuple[int, int, int]]  # flattened 0-based triangle list
    is_binary: bool = False
    unseen: UnseenTracker = field(default_factory=UnseenTracker)


_KV_RE = re.compile(r"([A-Za-z_]+)=([^,\s]+)")
_DTM_ALLOWED_META_KEYS = {"neighbours", "validated", "algorithm", "closed", "direction"}
_DTM_REQUIRED_META_KEYS = {"neighbours", "validated", "algorithm"}


def _resolve_sibling_str(p: pathlib.Path, str_ref: str, str_path: str | pathlib.Path | None) -> pathlib.Path | None:
    if str_path is not None:
        return pathlib.Path(str_path)
    cand = p.with_suffix(".str")
    if cand.exists():
        return cand
    if str_ref:
        cand2 = p.parent / pathlib.Path(str_ref).name
        if cand2.exists():
            return cand2
    if p.parent.name.lower() == "dtm":
        cand3 = p.parent.parent / "str" / p.with_suffix(".str").name
        if cand3.exists():
            return cand3
    return None


def _compact_dtm_vertices(
    raw_slots: list[tuple[float, float, float] | None],
    trisolations: list[SurpacTrisolation],
    unseen: UnseenTracker,
) -> tuple[list[tuple[float, float, float]], list[tuple[int, int, int]]]:
    if not raw_slots:
        return [], [tri for ts in trisolations for tri in ts.triangles]
    dense_points: list[tuple[float, float, float]] = []
    slot_to_dense: dict[int, int] = {}
    for raw_idx, pt in enumerate(raw_slots):
        if pt is not None:
            slot_to_dense[raw_idx] = len(dense_points)
            dense_points.append(pt)
    remapped_all: list[tuple[int, int, int]] = []
    for ts in trisolations:
        new_tris: list[tuple[int, int, int]] = []
        for a, b, c in ts.triangles:
            ra = slot_to_dense.get(a)
            rb = slot_to_dense.get(b)
            rc = slot_to_dense.get(c)
            if ra is not None and rb is not None and rc is not None:
                new_tris.append((ra, rb, rc))
            else:
                unseen.note("dtm_oob_vertex", f"({a},{b},{c}) vs {len(raw_slots)} slots")
        ts.triangles = new_tris
        remapped_all.extend(new_tris)
    return dense_points, remapped_all


def _is_compact_mesh_header_at(data: bytes, pos: int, end_pos: int, prev_mesh_id: int) -> bool:
    if prev_mesh_id <= 0 or pos + 10 > end_pos:
        return False
    res, rtype, mid = struct.unpack_from(">iBi", data, pos)
    if res != 0 or rtype != 2 or mid <= prev_mesh_id:
        return False
    nul = data.find(b"\x00", pos + 9, min(end_pos, pos + 256))
    if nul == -1 or nul == pos + 9:
        return False
    try:
        meta = data[pos + 9 : nul].decode("ascii")
    except UnicodeDecodeError:
        return False
    return "neighbours=" in meta


def _validate_mesh_neighbours(
    tris: list[tuple[int, int, int]],
    nbrs: list[tuple[int, int, int]],
    path: pathlib.Path,
    obj_id: int,
    mesh_id: int,
) -> None:
    n_tris = len(tris)
    for idx, (tri, nb) in enumerate(zip(tris, nbrs, strict=True)):
        tri_num = idx + 1
        edges = ((tri[0], tri[1]), (tri[1], tri[2]), (tri[2], tri[0]))
        for edge, n_id in zip(edges, nb, strict=True):
            if n_id in (0, -1):
                continue
            if n_id < 1 or n_id > n_tris or n_id == tri_num:
                raise ValueError(
                    f"{path}: object {obj_id} mesh {mesh_id} tri {tri_num} has out-of-range neighbour {n_id}"
                )
            other_tri = tris[n_id - 1]
            other_nb = nbrs[n_id - 1]
            if edge[0] not in other_tri or edge[1] not in other_tri:
                raise ValueError(
                    f"{path}: object {obj_id} mesh {mesh_id} tri {tri_num} neighbour {n_id} does not share edge"
                )
            if tri_num not in other_nb:
                raise ValueError(
                    f"{path}: object {obj_id} mesh {mesh_id} tri {tri_num} neighbour {n_id} is not reciprocal"
                )


def _read_dtm_binary(p: pathlib.Path, data: bytes, str_path: str | pathlib.Path | None = None) -> SurpacDtmFile:
    """Parse a Surpac 6.9+ binary ``.dtm`` triangulation file (big-endian)."""
    header, pos = _read_ascii_line(data, 0, "DTM header line", p)
    str_ref = header.split(",")[0].strip()
    unseen = UnseenTracker()

    # Direct prefix: 33 x NUL + "END\0"
    # Embedded-coordinate prefix: 4 x NUL + N * (>iBddd) + 58 x NUL + "END\0"
    direct_end = (b"\x00" * 33) + b"END\x00"
    embed_end = (b"\x00" * 58) + b"END\x00"
    if data[pos : pos + 37] == direct_end:
        pos += 37
    elif data[pos : pos + 4] == b"\x00\x00\x00\x00":
        pos += 4
        while pos + 62 <= len(data) and data[pos : pos + 62] != embed_end:
            if pos + 29 > len(data):
                raise ValueError(f"{p}: truncated embedded-coordinate prefix at byte offset {pos}")
            res, rtype, ex, ey, ez = struct.unpack_from(">iBddd", data, pos)
            if res != 0 or rtype != 1 or not (math.isfinite(ex) and math.isfinite(ey) and math.isfinite(ez)):
                raise ValueError(f"{p}: malformed embedded point record at byte offset {pos}")
            pos += 29
        if data[pos : pos + 62] != embed_end:
            raise ValueError(f"{p}: missing embedded-coordinate prefix terminator at byte offset {pos}")
        pos += 62
    else:
        raise ValueError(f"{p}: unrecognized binary DTM prefix at byte offset {pos}")

    if not data.endswith(b"\xff" * 8) or len(data) - 8 < pos:
        raise ValueError(f"{p}: missing 8-byte 0xFF final marker in binary DTM")
    end_pos = len(data) - 8

    trisolations: list[SurpacTrisolation] = []
    cur_obj: int | None = None
    prev_mesh_id = 0

    while pos < end_pos:
        hdr_pos = pos
        if pos + 17 <= end_pos and struct.unpack_from(">i", data, pos)[0] == 1:
            bflag, obj_id, res, rtype, mesh_id = struct.unpack_from(">iiiBi", data, pos)
            if bflag != 1 or obj_id <= 0 or res != 0 or rtype != 2 or mesh_id <= 0:
                raise ValueError(f"{p}: invalid full binary DTM mesh header at byte offset {hdr_pos}")
            cur_obj = obj_id
            prev_mesh_id = mesh_id
            pos += 17
        elif cur_obj is not None and _is_compact_mesh_header_at(data, pos, end_pos, prev_mesh_id):
            _res, _rtype, mesh_id = struct.unpack_from(">iBi", data, pos)
            prev_mesh_id = mesh_id
            pos += 9
        else:
            raise ValueError(f"{p}: unexpected binary DTM block header at byte offset {hdr_pos}")

        meta_str, pos = _read_ascii_cstr(data, pos, end_pos, "DTM mesh metadata", p)
        meta_parts = [part.strip() for part in meta_str.split(",") if part.strip()]
        attrs: dict[str, str] = {}
        for mp in meta_parts:
            if "=" not in mp:
                raise ValueError(f"{p}: malformed DTM metadata token {mp!r} at byte offset {hdr_pos}")
            k, v = mp.split("=", 1)
            if k not in _DTM_ALLOWED_META_KEYS:
                raise ValueError(f"{p}: unsupported DTM metadata key {k!r} at byte offset {hdr_pos}")
            attrs[k] = v
        if not _DTM_REQUIRED_META_KEYS.issubset(attrs.keys()) or attrs.get("neighbours") != "yes":
            raise ValueError(f"{p}: unsupported DTM mesh metadata {meta_str!r} at byte offset {hdr_pos}")

        cur_tris: list[tuple[int, int, int]] = []
        cur_nbrs: list[tuple[int, int, int]] = []
        expected_tri_num = 1
        while pos + 4 <= end_pos and struct.unpack_from(">i", data, pos)[0] == 3:
            tri_pos = pos
            if pos + 32 > end_pos:
                raise ValueError(f"{p}: truncated binary DTM triangle at byte offset {tri_pos}")
            vcount, tri_num, v1, v2, v3, n1, n2, n3 = struct.unpack_from(">8i", data, pos)
            if vcount != 3 or tri_num != expected_tri_num:
                raise ValueError(
                    f"{p}: invalid triangle header (vcount={vcount}, tri_num={tri_num}, expected={expected_tri_num}) "
                    f"at byte offset {tri_pos}"
                )
            if v1 <= 0 or v2 <= 0 or v3 <= 0 or len({v1, v2, v3}) != 3:
                raise ValueError(f"{p}: invalid triangle vertices ({v1}, {v2}, {v3}) at byte offset {tri_pos}")
            pos += 32
            cur_tris.append((v1 - 1, v2 - 1, v3 - 1))
            cur_nbrs.append((n1, n2, n3))
            expected_tri_num += 1

            # Normal triangles end with a 1-byte NUL; the final triangle directly before a
            # compact 9-byte submesh header omits that NUL terminator.
            if _is_compact_mesh_header_at(data, pos, end_pos, prev_mesh_id):
                break
            if pos < end_pos and data[pos] == 0:
                pos += 1
            else:
                raise ValueError(f"{p}: missing binary DTM triangle NUL terminator at byte offset {pos}")

        if not cur_tris:
            raise ValueError(f"{p}: binary DTM mesh (object={cur_obj}, mesh={prev_mesh_id}) contains no triangles")

        _validate_mesh_neighbours(cur_tris, cur_nbrs, p, cur_obj, prev_mesh_id)
        trisolations.append(
            SurpacTrisolation(
                object_id=cur_obj,
                trisolation_id=prev_mesh_id,
                attributes=attrs,
                triangles=cur_tris,
                neighbours=cur_nbrs,
            )
        )

    if pos != end_pos:
        raise ValueError(f"{p}: unconsumed trailing bytes at offset {pos} before final marker")

    resolved_str = _resolve_sibling_str(p, str_ref, str_path)
    str_record_points: list[tuple[float, float, float] | None] = []
    if resolved_str is not None and resolved_str.exists():
        str_record_points = read_str(resolved_str).record_points

    points, all_tris = _compact_dtm_vertices(str_record_points, trisolations, unseen)
    return SurpacDtmFile(
        header=header,
        str_reference=str_ref,
        points=points,
        trisolations=trisolations,
        triangles=all_tris,
        is_binary=True,
        unseen=unseen,
    )


def read_dtm(path: str | pathlib.Path, str_path: str | pathlib.Path | None = None) -> SurpacDtmFile:
    """Parse a Surpac ASCII or Surpac 6.9+ binary ``.dtm`` triangulation file.

    Supports:
    - Modern ASCII ``OBJECT`` / ``TRISOLATION`` ``.dtm`` files paired with a sibling ``.str`` file.
    - Embedded-vertex legacy ASCII ``.dtm`` files (vertices listed inline before triangle rows).
    - Surpac 6.9+ binary ``.dtm`` files (direct & embedded-coordinate prefixes, full & compact submesh headers).
    """
    p = pathlib.Path(path)
    data = p.read_bytes()
    if not data:
        raise ValueError(f"{p}: empty .dtm file")

    if b"\x00" in data or data.endswith(b"\xff" * 8):
        return _read_dtm_binary(p, data, str_path=str_path)

    lines = data.decode("latin-1", errors="replace").splitlines()
    if not lines:
        raise ValueError(f"{p}: empty .dtm file")

    header = lines[0].strip()
    str_ref = header.split(",")[0].strip()
    unseen = UnseenTracker()

    resolved_str = _resolve_sibling_str(p, str_ref, str_path)
    str_record_points: list[tuple[float, float, float] | None] = []
    if resolved_str is not None and resolved_str.exists():
        str_record_points = read_str(resolved_str).record_points

    inline_points: list[tuple[float, float, float] | None] = []
    trisolations: list[SurpacTrisolation] = []

    cur_obj = 1
    cur_tri_id = 1
    cur_attrs: dict[str, str] = {}
    cur_tris: list[tuple[int, int, int]] = []
    cur_nbrs: list[tuple[int, int, int]] = []
    in_tris = False

    def _flush() -> None:
        if cur_tris:
            trisolations.append(
                SurpacTrisolation(
                    object_id=cur_obj,
                    trisolation_id=cur_tri_id,
                    attributes=dict(cur_attrs),
                    triangles=list(cur_tris),
                    neighbours=list(cur_nbrs),
                )
            )
            cur_tris.clear()
            cur_nbrs.clear()

    for ln in lines[1:]:
        s = ln.strip()
        if not s:
            continue
        upper = s.upper()
        if upper == "END" or upper.endswith(", END") or upper.endswith(",END"):
            parts = [x.strip() for x in s.split(",")]
            if parts[0] == "0":
                # Modern header terminator before OBJECT/TRISOLATION
                continue
            break
        if upper.startswith("OBJECT"):
            _flush()
            parts = [x.strip() for x in s.split(",")]
            if len(parts) >= 2 and parts[1].lstrip("-").isdigit():
                cur_obj = int(parts[1])
            in_tris = True
            continue
        if upper.startswith("TRISOLATION"):
            _flush()
            parts = [x.strip() for x in s.split(",")]
            if len(parts) >= 2 and parts[1].lstrip("-").isdigit():
                cur_tri_id = int(parts[1])
            cur_attrs = dict(_KV_RE.findall(s))
            in_tris = True
            continue

        parts = [x.strip() for x in s.split(",")]
        # Distinguish inline float vertex rows (string_id, Y, X, Z) from integer triangle rows
        if not in_tris and len(parts) >= 4 and ("." in parts[1] or "." in parts[2] or "." in parts[3]):
            try:
                sid_inline = int(parts[0])
                if sid_inline == 0:
                    inline_points.append(None)
                    continue
                y_val = float(parts[1])
                x_val = float(parts[2])
                z_val = float(parts[3])
                inline_points.append((x_val, y_val, z_val))
                continue
            except ValueError:
                pass

        if len(parts) >= 4:
            try:
                _tid = int(parts[0])
                v1, v2, v3 = int(parts[1]) - 1, int(parts[2]) - 1, int(parts[3]) - 1
                in_tris = True
                cur_tris.append((v1, v2, v3))
                if len(parts) >= 7 and parts[4] and parts[5] and parts[6]:
                    cur_nbrs.append((int(parts[4]), int(parts[5]), int(parts[6])))
                continue
            except ValueError:
                pass
        unseen.note("dtm_unparsed_line", s[:60])

    _flush()
    # Modern Surpac DTMs may embed a boundary polygon before '0, 0, 0, 0, END';
    # when a sibling .str file is present its record table is always authoritative.
    raw_slots = str_record_points if str_record_points else inline_points
    points, all_tris = _compact_dtm_vertices(raw_slots, trisolations, unseen)

    return SurpacDtmFile(
        header=header,
        str_reference=str_ref,
        points=points,
        trisolations=trisolations,
        triangles=all_tris,
        is_binary=False,
        unseen=unseen,
    )


# ---------------------------------------------------------------------------
# Surpac Binary Octree Block Model (.mdl v3.0 & v4.0)
# ---------------------------------------------------------------------------

ATTR_INT32 = 0x01
ATTR_FLOAT64 = 0x02
ATTR_STRING = 0x03
ATTR_FLOAT32 = 0x12


@dataclass
class SurpacMdlAttribute:
    name: str
    flags: int
    decimals: int
    type_code: int | None
    default: Any
    description: str
    calculated: bool = False


@dataclass
class SurpacMdlBlock:
    code: int
    depth: int
    x: float
    y: float
    z: float
    dx: float
    dy: float
    dz: float
    values: dict[str, Any]


@dataclass
class SurpacMdlFile:
    version: str
    name: str
    description: str
    header_ints: tuple[int, ...]
    origin: tuple[float, float, float]
    extent: tuple[float, float, float]
    user_extent: tuple[float, float, float]
    attributes: list[SurpacMdlAttribute]
    blocks: list[SurpacMdlBlock]
    string_table: dict[int, str]
    footer_text: str = ""
    eof_remainder_bytes: int = 0
    unseen: UnseenTracker = field(default_factory=UnseenTracker)


def _decode_octree_box(
    code: int,
    origin: tuple[float, float, float],
    extent: tuple[float, float, float],
    *,
    is_v4: bool = False,
    max_depth: int = 7,
    axis_depths: tuple[int, int, int] | None = None,
) -> tuple[int, float, float, float, float, float, float]:
    """Decode a Surpac octree Morton code into ``(depth, cx, cy, cz, dx, dy, dz)``.

    Low nibble holds tree depth ``d``.
    - **Version 3.0:** MSB-aligned to ``max_depth``; 3 bits per level ``(bit0=Z, bit1=Y, bit2=X)``.
    - **Version 4.0:** LSB-aligned starting at bit 4; per-axis depth limits ``(dx_depth, dy_depth, dz_depth)``
      emit 1 bit per active axis ``(Z, Y, X)`` at each subdivision step.
    """
    depth = code & 0x0F
    if depth <= 0 or depth > 15:
        return (depth, origin[0], origin[1], origin[2], extent[0], extent[1], extent[2])
    bits = code >> 4
    ox, oy, oz = origin
    dx, dy, dz = extent
    if is_v4:
        dxd, dyd, dzd = axis_depths if axis_depths is not None else (max_depth, max_depth, max_depth)
        bit_pos = 0
        for step in range(depth):
            if step < dzd:
                dz *= 0.5
                if (bits >> bit_pos) & 1:
                    oz += dz
                bit_pos += 1
            if step < dyd:
                dy *= 0.5
                if (bits >> bit_pos) & 1:
                    oy += dy
                bit_pos += 1
            if step < dxd:
                dx *= 0.5
                if (bits >> bit_pos) & 1:
                    ox += dx
                bit_pos += 1
    else:
        for step in range(depth):
            lvl = (max_depth - 1) - step
            octant = (bits >> (lvl * 3)) & 0x07
            dx *= 0.5
            dy *= 0.5
            dz *= 0.5
            if octant & 0x04:
                ox += dx
            if octant & 0x02:
                oy += dy
            if octant & 0x01:
                oz += dz
    return (depth, ox + dx * 0.5, oy + dy * 0.5, oz + dz * 0.5, dx, dy, dz)


def _decode_v4_footer(buf: bytes, pos: int) -> tuple[str, int]:
    """Decode the Version 4.0 ``!AA!`` trailer and optional bitwise-inverted Tcl audit log.

    Format immediately after the ``0xFFFFFFF0`` (4 B) or ``0xFFFFFFF0 0xFFFFFFFF`` (8 B) sentinel:
    ``~'1' \\r\\n !AA! \\r\\n ~('Y'|'N') \\r\\n [~tcl_audit_history...]``
    """
    rem = buf[pos:]
    if not rem:
        return "", pos
    # Locate "!AA!" marker near start of trailer (typically at offset +3 after ~'1'\r\n)
    aa_idx = rem.find(b"!AA!")
    if aa_idx == -1 or aa_idx > 16:
        return "", pos
    # Skip past "!AA!\r\n" (or "!AA!\n")
    cur = aa_idx + 4
    while cur < len(rem) and rem[cur] in (0x0D, 0x0A):
        cur += 1
    if cur >= len(rem):
        return "", len(buf)
    has_hist_flag = rem[cur] ^ 0xFF
    cur += 1
    while cur < len(rem) and rem[cur] in (0x0D, 0x0A):
        cur += 1
    if has_hist_flag == ord("N") and cur == len(rem):
        return "", len(buf)
    if cur >= len(rem):
        return "", len(buf)
    # Bitwise-inverted (~byte) ASCII Tcl audit log through EOF
    decoded_chars: list[str] = []
    for b in rem[cur:]:
        if b == 0x0A:
            decoded_chars.append("\n")
        elif b == 0x0D:
            continue
        else:
            inv = b ^ 0xFF
            if 32 <= inv < 127 or inv == 9:
                decoded_chars.append(chr(inv))
    return "".join(decoded_chars).strip(), len(buf)


def read_mdl(path: str | pathlib.Path, max_blocks: int | None = None) -> SurpacMdlFile:
    """Parse a Surpac binary octree block model (``.mdl``, Version 3.0 or 4.0)."""
    p = pathlib.Path(path)
    data = p.read_bytes()
    if not data.startswith(b"### Block Model ###"):
        raise ValueError(f"{p}: not a Surpac .mdl file (bad magic)")

    nl1 = data.index(b"\n")
    nl2 = data.index(b"\n", nl1 + 1)
    ver = data[nl1 + 1 : nl2].decode("ascii", "replace").strip()
    ver_num = float(ver.split()[-1])
    is_v4 = ver_num >= 4.0

    pos = nl2 + 1
    if data[pos] != 0:
        raise ValueError(f"{p}: expected NUL byte before model name, got {data[pos]:#x}")
    pos += 1
    name, pos = _read_cstr(data, pos)
    desc, pos = _read_cstr(data, pos)

    if is_v4:
        hdr_ints = struct.unpack_from(">5I", data, pos)
        pos += 20
        x0, y0, z0, ex, ey, ez, ux, uy, uz = struct.unpack_from(">9d", data, pos)
        pos += 72
        _, n_attrs = struct.unpack_from(">2I", data, pos)
        pos += 8
        user_ext = (ux, uy, uz)
        axis_depths: tuple[int, int, int] = (hdr_ints[2], hdr_ints[3], hdr_ints[4])
        max_depth = max(axis_depths)
    else:
        hdr_ints = struct.unpack_from(">2I", data, pos)
        pos += 8
        x0, y0, z0, ex, ey, ez = struct.unpack_from(">6d", data, pos)
        pos += 48
        (n_attrs,) = struct.unpack_from(">I", data, pos)
        pos += 4
        user_ext = (ex, ey, ez)
        max_depth = hdr_ints[1]
        axis_depths = (max_depth, max_depth, max_depth)

    unseen = UnseenTracker()
    attrs: list[SurpacMdlAttribute] = []
    for ai in range(n_attrs):
        aname, pos = _read_cstr(data, pos)
        a_flags, a_dec = struct.unpack_from(">II", data, pos)
        pos += 8
        if a_flags == 1:
            formula, pos = _read_cstr(data, pos)
            attrs.append(
                SurpacMdlAttribute(
                    name=aname, flags=a_flags, decimals=a_dec,
                    type_code=None, default=None, description=formula, calculated=True,
                )
            )
            continue
        (a_type,) = struct.unpack_from(">I", data, pos)
        pos += 4
        if a_type == ATTR_FLOAT32:
            dval: Any = struct.unpack_from(">f", data, pos)[0]
            pos += 4
        elif a_type == ATTR_FLOAT64:
            dval = struct.unpack_from(">d", data, pos)[0]
            pos += 8
        elif a_type == ATTR_INT32:
            dval = struct.unpack_from(">i", data, pos)[0]
            pos += 4
        elif a_type == ATTR_STRING:
            dval, pos = _read_cstr(data, pos)
        else:
            raise ValueError(f"{p}: attr #{ai} {aname!r} unknown type_code={a_type:#x}")
        a_desc, pos = _read_cstr(data, pos)
        attrs.append(
            SurpacMdlAttribute(
                name=aname, flags=a_flags, decimals=a_dec,
                type_code=a_type, default=dval, description=a_desc, calculated=False,
            )
        )

    origin = (x0, y0, z0)
    extent = (ex, ey, ez)
    stored = [a for a in attrs if not a.calculated]

    # Version 4.0 always begins the block stream with a 4-byte 0x00000000 pad.
    # When total octree bit budget (4 + dx_depth + dy_depth + dz_depth) > 32,
    # Morton codes widen to two big-endian uint32 words (lo_u32, hi_u32).
    code_bytes = 8 if (is_v4 and sum(axis_depths) > 28) else 4
    if is_v4 and pos + 4 <= len(data) and data[pos : pos + 4] == b"\x00\x00\x00\x00":
        pos += 4

    footer_text = ""
    str_table: dict[int, str] = {}
    blocks: list[SurpacMdlBlock] = []
    hit_sentinel = False
    while pos + code_bytes <= len(data):
        if max_blocks is not None and len(blocks) >= max_blocks:
            break
        if code_bytes == 8:
            lo_u32, hi_u32 = struct.unpack_from(">II", data, pos)
            if is_v4 and lo_u32 == 0xFFFFFFF0:
                pos += 8
                footer_text, pos = _decode_v4_footer(data, pos)
                hit_sentinel = True
                break
            code = lo_u32 | (hi_u32 << 32)
            pos += 8
        else:
            (code,) = struct.unpack_from(">I", data, pos)
            if is_v4 and code == 0xFFFFFFF0:
                pos += 4
                footer_text, pos = _decode_v4_footer(data, pos)
                hit_sentinel = True
                break
            pos += 4
        depth = code & 0x0F
        if depth == 0 or depth > 15:
            unseen.note("mdl_stop_depth", f"pos={pos - code_bytes} code={code:#x}")
            pos -= code_bytes
            break
        _d, cx, cy, cz, dx, dy, dz = _decode_octree_box(
            code, origin, extent, is_v4=is_v4, max_depth=max_depth, axis_depths=axis_depths
        )
        vals: dict[str, Any] = {}
        try:
            for a in stored:
                t = a.type_code
                if t == ATTR_FLOAT32:
                    vals[a.name] = struct.unpack_from(">f", data, pos)[0]
                    pos += 4
                elif t == ATTR_FLOAT64:
                    vals[a.name] = struct.unpack_from(">d", data, pos)[0]
                    pos += 8
                elif t == ATTR_INT32:
                    vals[a.name] = struct.unpack_from(">i", data, pos)[0]
                    pos += 4
                elif t == ATTR_STRING:
                    (sid,) = struct.unpack_from(">I", data, pos)
                    pos += 4
                    if sid >= 0xFFFF0000:
                        sval, pos = _read_cstr(data, pos)
                        str_table[0x100000000 - sid] = sval
                        vals[a.name] = sval
                    else:
                        vals[a.name] = str_table.get(sid, "")
        except (struct.error, ValueError):
            unseen.note("mdl_truncated_block", f"pos={pos}")
            break
        blocks.append(SurpacMdlBlock(code=code, depth=depth, x=cx, y=cy, z=cz, dx=dx, dy=dy, dz=dz, values=vals))

    # If max_blocks stopped reading early on a v4.0 file, still extract footer metadata if present
    if is_v4 and not hit_sentinel and max_blocks is not None:
        aa_idx = data.rfind(b"!AA!")
        if aa_idx > pos:
            footer_text, _ = _decode_v4_footer(data, max(pos, aa_idx - 3))

    return SurpacMdlFile(
        version=ver,
        name=name,
        description=desc,
        header_ints=hdr_ints,
        origin=origin,
        extent=extent,
        user_extent=user_ext,
        attributes=attrs,
        blocks=blocks,
        string_table=str_table,
        footer_text=footer_text,
        eof_remainder_bytes=0 if (max_blocks is not None and len(blocks) >= max_blocks) else max(0, len(data) - pos),
        unseen=unseen,
    )
