"""Clean-room, read-only pure-Python readers for GEOVIA Surpac formats:

- ``read_str(path)``: Surpac ASCII string files (``.str``)
- ``read_dtm(path, str_path=None)``: Surpac ASCII DTM / wireframe triangulations (``.dtm``)
- ``read_mdl(path)``: Surpac binary octree block models (``.mdl`` Version 3.0 & 4.0)

Derived strictly from publicly archived government exploration reports.
"""

from __future__ import annotations

import pathlib
import re
import struct
from dataclasses import dataclass, field
from typing import Any

from .unseen import UnseenTracker


def _read_cstr(buf: bytes, pos: int) -> tuple[str, int]:
    end = buf.index(b"\x00", pos)
    return buf[pos:end].decode("latin-1", "replace"), end + 1


# ---------------------------------------------------------------------------
# Surpac ASCII String (.str)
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
    all_points: list[tuple[float, float, float]]  # 1-based vertex order matching .dtm indices
    unseen: UnseenTracker = field(default_factory=UnseenTracker)


def read_str(path: str | pathlib.Path) -> SurpacStrFile:
    """Parse a Surpac ASCII ``.str`` file.

    Note: Surpac stores coordinates in ``string_id, Y (Northing), X (Easting), Z, D1..Dn`` order.
    Returned points are normalized to standard ``(x_easting, y_northing, z_elevation)``.
    """
    p = pathlib.Path(path)
    lines = p.read_text(encoding="latin-1", errors="replace").splitlines()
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
        unseen=unseen,
    )


# ---------------------------------------------------------------------------
# Surpac ASCII DTM / Wireframe (.dtm)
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
    unseen: UnseenTracker = field(default_factory=UnseenTracker)


_KV_RE = re.compile(r"([A-Za-z_]+)=([^,\s]+)")


def read_dtm(path: str | pathlib.Path, str_path: str | pathlib.Path | None = None) -> SurpacDtmFile:
    """Parse a Surpac ASCII ``.dtm`` triangulation file.

    Supports both:
    - Modern ``OBJECT`` / ``TRISOLATION`` ``.dtm`` files paired with a sibling ``.str`` file.
    - Embedded-vertex legacy ``.dtm`` files (vertices listed inline before triangle rows).
    """
    p = pathlib.Path(path)
    lines = p.read_text(encoding="latin-1", errors="replace").splitlines()
    if not lines:
        raise ValueError(f"{p}: empty .dtm file")

    header = lines[0].strip()
    str_ref = header.split(",")[0].strip()
    unseen = UnseenTracker()

    # Auto-locate sibling .str file if not supplied
    resolved_str: pathlib.Path | None = pathlib.Path(str_path) if str_path else None
    if resolved_str is None:
        cand = p.with_suffix(".str")
        if cand.exists():
            resolved_str = cand
        elif str_ref:
            cand2 = p.parent / pathlib.Path(str_ref).name
            if cand2.exists():
                resolved_str = cand2
        if resolved_str is None and p.parent.name.lower() == "dtm":
            cand3 = p.parent.parent / "str" / p.with_suffix(".str").name
            if cand3.exists():
                resolved_str = cand3

    str_points: list[tuple[float, float, float]] = []
    if resolved_str is not None and resolved_str.exists():
        str_points = read_str(resolved_str).all_points

    inline_points: list[tuple[float, float, float]] = []
    trisolations: list[SurpacTrisolation] = []
    all_tris: list[tuple[int, int, int]] = []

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
            all_tris.extend(cur_tris)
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
    points = inline_points if inline_points else str_points
    return SurpacDtmFile(
        header=header,
        str_reference=str_ref,
        points=points,
        trisolations=trisolations,
        triangles=all_tris,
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
    depth_shift: int = 4,
) -> tuple[int, float, float, float, float, float, float]:
    """Decode a Surpac octree Morton code into ``(depth, cx, cy, cz, dx, dy, dz)``.

    Low nibble holds tree depth ``d``; above it are ``d`` 3-bit octant digits.
    """
    depth = code & 0x0F
    if depth <= 0 or depth > 15:
        return (depth, origin[0], origin[1], origin[2], extent[0], extent[1], extent[2])
    bits = code >> depth_shift
    ox, oy, oz = origin
    dx, dy, dz = extent
    for lvl in range(depth - 1, -1, -1):
        octant = (bits >> (lvl * 3)) & 0x07
        dx *= 0.5
        dy *= 0.5
        dz *= 0.5
        if octant & 0x01:
            ox += dx
        if octant & 0x02:
            oy += dy
        if octant & 0x04:
            oz += dz
    return (depth, ox + dx * 0.5, oy + dy * 0.5, oz + dz * 0.5, dx, dy, dz)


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
    else:
        hdr_ints = struct.unpack_from(">2I", data, pos)
        pos += 8
        x0, y0, z0, ex, ey, ez = struct.unpack_from(">6d", data, pos)
        pos += 48
        (n_attrs,) = struct.unpack_from(">I", data, pos)
        pos += 4
        user_ext = (ex, ey, ez)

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
    # Version 4.0 models start with a 4-byte zero pad / or 8-byte Morton code when max_depth > 9
    code_bytes = 8 if (is_v4 and max(hdr_ints[2:5]) > 9) else 4
    if is_v4 and code_bytes == 4 and pos + 4 <= len(data) and data[pos : pos + 4] == b"\x00\x00\x00\x00":
        pos += 4

    # Detect inverted (~byte) Surpac v4.0 Tcl history footer if present
    footer_start = len(data)
    footer_text = ""
    if is_v4:
        marker = bytes(c ^ 0xFF for c in b"Surpac Vision")
        m_idx = data.rfind(marker)
        if m_idx > pos:
            # Walk back to start of inverted Tcl block (approx. first 0x84 = ~'{' run before marker)
            f_start = m_idx
            while f_start > pos and data[f_start - 1] in (0x0A, 0x0D) or (
                f_start > pos and 32 <= (data[f_start - 1] ^ 0xFF) < 127
            ):
                f_start -= 1
            footer_start = f_start
            footer_text = "".join(
                chr(b ^ 0xFF) if 32 <= (b ^ 0xFF) < 127 else ("\n" if b == 0x0A else "")
                for b in data[f_start:]
            ).strip()

    str_table: dict[int, str] = {}
    blocks: list[SurpacMdlBlock] = []
    while pos + code_bytes <= footer_start:
        if max_blocks is not None and len(blocks) >= max_blocks:
            break
        if code_bytes == 8:
            (code,) = struct.unpack_from(">Q", data, pos)
            pos += 8
        else:
            (code,) = struct.unpack_from(">I", data, pos)
            pos += 4
        depth = code & 0x0F
        if depth == 0 or depth > 15:
            unseen.note("mdl_stop_depth", f"pos={pos - code_bytes} code={code:#x}")
            pos -= code_bytes
            break
        _d, cx, cy, cz, dx, dy, dz = _decode_octree_box(code, origin, extent)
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
        eof_remainder_bytes=max(0, footer_start - pos),
        unseen=unseen,
    )
