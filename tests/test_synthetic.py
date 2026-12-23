"""Synthetic unit tests for pysrread (.str, .dtm, .mdl v3.0 & v4.0)."""

from __future__ import annotations

import pathlib
import struct

from pysrread import read_dtm, read_mdl, read_str


def test_read_str_swaps_northing_easting(tmp_path: pathlib.Path) -> None:
    p = tmp_path / "demo.str"
    p.write_text(
        "demo,01-Jan-26,,SSI_STYLES:styles.ssi\n"
        "0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0\n"
        "1, 5360100.0, 357000.0, 250.0, ORE,1\n"
        "1, 5360200.0, 357050.0, 260.0, ORE,2\n"
        "0, 0.0, 0.0, 0.0,\n"
        "0, 0.0, 0.0, 0.0, END\n",
        encoding="utf-8",
    )
    sf = read_str(p)
    assert sf.name == "demo"
    assert len(sf.strings) == 1
    assert sf.strings[0].string_id == 1
    # (x_easting, y_northing, z_elevation)
    assert sf.all_points[0] == (357000.0, 5360100.0, 250.0)
    assert sf.strings[0].descriptors[0] == ["ORE", "1"]


def test_read_dtm_modern_paired_with_str(tmp_path: pathlib.Path) -> None:
    s = tmp_path / "tri.str"
    s.write_text(
        "tri,01-Jan-26,,\n"
        "0, 0, 0, 0, 0, 0, 0\n"
        "1, 100.0, 10.0, 5.0,\n"
        "1, 200.0, 20.0, 6.0,\n"
        "1, 300.0, 30.0, 7.0,\n"
        "0, 0, 0, 0, END\n",
        encoding="utf-8",
    )
    d = tmp_path / "tri.dtm"
    d.write_text(
        "tri.str,0000000000;algorithm=standard;fields=x,y\n"
        "0, 0.000, 0.000, 0.000, END\n"
        "OBJECT, 1,\n"
        "TRISOLATION, 1, neighbours=yes,validated=true,closed=no\n"
        "1, 1, 2, 3, 0, 0, 0,\n"
        "END\n",
        encoding="utf-8",
    )
    dtm = read_dtm(d)
    assert len(dtm.points) == 3
    assert dtm.triangles == [(0, 1, 2)]
    assert dtm.trisolations[0].attributes["closed"] == "no"


def test_read_dtm_legacy_inline_vertices(tmp_path: pathlib.Path) -> None:
    d = tmp_path / "inline.dtm"
    d.write_text(
        "inline.str,0000;algorithm=standard;fields=x,y\n"
        "1, 5000.0, 1000.0, 50.0,\n"
        "1, 5010.0, 1000.0, 52.0,\n"
        "1, 5000.0, 1010.0, 51.0,\n"
        "0, 0.0, 0.0, 0.0, END\n"
        "1, 1, 2, 3, 0, 0, 0,\n"
        "END\n",
        encoding="utf-8",
    )
    dtm = read_dtm(d)
    assert len(dtm.points) == 3
    assert dtm.points[1] == (1000.0, 5010.0, 52.0)
    assert dtm.triangles == [(0, 1, 2)]


def _build_synthetic_mdl_v3() -> bytes:
    buf = bytearray()
    buf += b"### Block Model ###\nVersion 3.0\n\x00"
    buf += b"synth.mdl\x00Synthetic v3 block model\x00"
    buf += struct.pack(">2I", 4, 4)
    buf += struct.pack(">6d", 1000.0, 2000.0, 100.0, 64.0, 64.0, 32.0)
    buf += struct.pack(">I", 3)  # cu (f32), rock (str), calc (expr)
    # attr 1: cu float32
    buf += b"cu\x00" + struct.pack(">IIIf", 0, 2, 0x12, -9.0) + b"Cu %\x00"
    # attr 2: rock string
    buf += b"rock\x00" + struct.pack(">III", 0, 0xFFFFFFFF, 0x03) + b"nil\x00" + b"Lith\x00"
    # attr 3: calculated
    buf += b"cu_gt1\x00" + struct.pack(">II", 1, 0xFFFFFFFF) + b"iif(cu>1,1,0)\x00"
    # block 0: depth=2, octant path=(0, 0) -> code=(0<<4)|2 = 0x2
    buf += struct.pack(">IfI", 0x02, 1.5, 0xFFFFFFFF) + b"nil\x00"
    # block 1: depth=2, octant path=(0, 1) -> code=(1<<4)|2 = 0x12, references str id 1
    buf += struct.pack(">IfI", 0x12, 2.5, 1)
    return bytes(buf)


def test_read_mdl_v3_exact_roundtrip(tmp_path: pathlib.Path) -> None:
    p = tmp_path / "synth.mdl"
    p.write_bytes(_build_synthetic_mdl_v3())
    mdl = read_mdl(p)
    assert mdl.version == "Version 3.0"
    assert mdl.eof_remainder_bytes == 0
    assert len(mdl.attributes) == 3
    assert mdl.attributes[2].calculated is True
    assert len(mdl.blocks) == 2
    assert mdl.blocks[0].values == {"cu": 1.5, "rock": "nil"}
    assert mdl.blocks[1].values == {"cu": 2.5, "rock": "nil"}
    assert mdl.blocks[0].dx == 16.0
    assert mdl.blocks[0].dz == 8.0
    assert mdl.blocks[1].x > mdl.blocks[0].x
