"""Synthetic unit tests for pysrread (ASCII & binary .str/.dtm, .mdl v3.0 & v4.0 4B/8B)."""

from __future__ import annotations

import pathlib
import struct

import pytest

from pysrread import read_dtm, read_mdl, read_str


def test_read_str_swaps_northing_easting_and_tracks_record_slots(tmp_path: pathlib.Path) -> None:
    p = tmp_path / "demo.str"
    p.write_text(
        "demo,01-Jan-26,,SSI_STYLES:styles.ssi\n"
        "0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0\n"
        "1, 5360100.0, 357000.0, 250.0, ORE,1\n"
        "1, 5360200.0, 357050.0, 260.0, ORE,2\n"
        "0, 0.0, 0.0, 0.0,\n"
        "2, 5360300.0, 357100.0, 270.0, ORE,3\n"
        "0, 0.0, 0.0, 0.0, END\n",
        encoding="utf-8",
    )
    sf = read_str(p)
    assert sf.name == "demo"
    assert len(sf.strings) == 2
    assert sf.strings[0].string_id == 1
    assert sf.all_points[0] == (357000.0, 5360100.0, 250.0)
    assert sf.strings[0].descriptors[0] == ["ORE", "1"]
    # 1-based record slots: 1=pt0, 2=pt1, 3=None (break), 4=pt2
    assert len(sf.record_points) == 4
    assert sf.record_points[2] is None
    assert sf.record_points[3] == (357100.0, 5360300.0, 270.0)


def test_read_dtm_multistring_record_slot_remapping_and_boundary(tmp_path: pathlib.Path) -> None:
    s = tmp_path / "tri.str"
    s.write_text(
        "tri,01-Jan-26,,\n"
        "0, 0, 0, 0, 0, 0, 0\n"
        "1, 100.0, 10.0, 5.0,\n"
        "1, 200.0, 20.0, 6.0,\n"
        "0, 0.0, 0.0, 0.0,\n"
        "2, 300.0, 30.0, 7.0,\n"
        "0, 0, 0, 0, END\n",
        encoding="utf-8",
    )
    # Includes a 2-point boundary snippet before END + triangle referencing 1-based slot 4 (after break at slot 3)
    d = tmp_path / "tri.dtm"
    d.write_text(
        "tri.str,0000000000;algorithm=standard;fields=x,y\n"
        "1, 100.0, 10.0, 5.0,\n"
        "1, 300.0, 30.0, 7.0,\n"
        "0, 0.000, 0.000, 0.000, END\n"
        "OBJECT, 1,\n"
        "TRISOLATION, 1, neighbours=yes,validated=true,closed=no\n"
        "1, 1, 2, 4, 0, 0, 0,\n"
        "END\n",
        encoding="utf-8",
    )
    dtm = read_dtm(d)
    assert len(dtm.points) == 3
    assert dtm.triangles == [(0, 1, 2)]
    assert dtm.points[2] == (30.0, 300.0, 7.0)
    assert dtm.unseen.events == []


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
    buf += struct.pack(">2I", 4, 4)  # max_depth = 4
    buf += struct.pack(">6d", 1000.0, 2000.0, 100.0, 64.0, 64.0, 32.0)
    buf += struct.pack(">I", 3)  # cu (f32), rock (str), calc (expr)
    buf += b"cu\x00" + struct.pack(">IIIf", 0, 2, 0x12, -9.0) + b"Cu %\x00"
    buf += b"rock\x00" + struct.pack(">III", 0, 0xFFFFFFFF, 0x03) + b"nil\x00" + b"Lith\x00"
    buf += b"cu_gt1\x00" + struct.pack(">II", 1, 0xFFFFFFFF) + b"iif(cu>1,1,0)\x00"
    # v3.0 MSB-aligned (max_depth=4): depth=2 uses lvl=3 (bits 13..15) and lvl=2 (bits 10..12)
    # bit2=X, bit1=Y, bit0=Z -> octant 0x04 at lvl=2 shifts X by +dx
    code0 = 2
    code1 = (0x04 << (4 + 2 * 3)) | 2
    buf += struct.pack(">IfI", code0, 1.5, 0xFFFFFFFF) + b"nil\x00"
    buf += struct.pack(">IfI", code1, 2.5, 1)
    return bytes(buf)


def test_read_mdl_v3_exact_roundtrip(tmp_path: pathlib.Path) -> None:
    p = tmp_path / "synth.mdl"
    p.write_bytes(_build_synthetic_mdl_v3())
    mdl = read_mdl(p)
    assert mdl.version == "Version 3.0"
    assert mdl.eof_remainder_bytes == 0
    assert mdl.unseen.events == []
    assert len(mdl.attributes) == 3
    assert mdl.attributes[2].calculated is True
    assert len(mdl.blocks) == 2
    assert mdl.blocks[0].values == {"cu": 1.5, "rock": "nil"}
    assert mdl.blocks[1].values == {"cu": 2.5, "rock": "nil"}
    assert (mdl.blocks[0].dx, mdl.blocks[0].dy, mdl.blocks[0].dz) == (16.0, 16.0, 8.0)
    assert mdl.blocks[0].x == 1008.0
    assert mdl.blocks[1].x == 1024.0
    assert mdl.blocks[1].y == mdl.blocks[0].y
    assert mdl.blocks[1].z == mdl.blocks[0].z


def _invert_ascii(text: str) -> bytes:
    return bytes((b ^ 0xFF) if b not in (0x0D, 0x0A) else b for b in text.encode("ascii"))


def test_read_mdl_v4_4byte_and_inverted_footer_roundtrip(tmp_path: pathlib.Path) -> None:
    buf = bytearray()
    buf += b"### Block Model ###\nVersion 4.0\n\x00"
    buf += b"synth_v4.mdl\x00Synthetic v4 4B\x00"
    buf += struct.pack(">5I", 2, 1, 2, 2, 2)  # dx=2, dy=2, dz=2 (sum=6 <= 28 -> 4B code)
    buf += struct.pack(">9d", 100.0, 200.0, 50.0, 40.0, 40.0, 20.0, 40.0, 40.0, 20.0)
    buf += struct.pack(">2I", 0, 1)
    buf += b"au\x00" + struct.pack(">IIId", 0, 2, 0x02, 0.0) + b"Au g/t\x00"
    # Pre-block 4-byte zero pad
    buf += b"\x00\x00\x00\x00"
    # 8 full depth-1 octants tiling the entire 40x40x20 box
    for octant in range(8):
        code = (octant << 4) | 1
        buf += struct.pack(">Id", code, float(octant + 1))
    # v4.0 4-byte sentinel + ~'1'\r\n!AA!\r\n~'Y'\r\n + inverted audit log
    buf += struct.pack(">I", 0xFFFFFFF0)
    buf += _invert_ascii("1\r\n") + b"!AA!\r\n" + _invert_ascii("Y\r\n{Surpac Vision V5.0}\n")

    p = tmp_path / "synth_v4.mdl"
    p.write_bytes(bytes(buf))
    mdl = read_mdl(p)
    assert mdl.version == "Version 4.0"
    assert mdl.eof_remainder_bytes == 0
    assert mdl.unseen.events == []
    assert len(mdl.blocks) == 8
    assert sum(b.dx * b.dy * b.dz for b in mdl.blocks) == 40.0 * 40.0 * 20.0
    assert "Surpac Vision V5.0" in mdl.footer_text


def test_read_mdl_v4_8byte_anisotropic_roundtrip(tmp_path: pathlib.Path) -> None:
    buf = bytearray()
    buf += b"### Block Model ###\nVersion 4.0\n\x00"
    buf += b"aniso_v4.mdl\x00Synthetic v4 8B\x00"
    buf += struct.pack(">5I", 2, 7, 10, 9, 10)  # sum=29 > 28 -> 8B (lo_u32, hi_u32) code
    buf += struct.pack(">9d", 0.0, 0.0, 0.0, 1024.0, 1024.0, 1024.0, 1024.0, 1024.0, 1024.0)
    buf += struct.pack(">2I", 0, 1)
    buf += b"wo3\x00" + struct.pack(">IIIf", 0, 2, 0x12, 0.0) + b"WO3 %\x00"
    buf += b"\x00\x00\x00\x00"
    # At depth=10 with (10, 9, 10): steps 0..8 consume 27 bits (bits 4..30); step 9 consumes Z(bit 31) and X(bit 32 = hi bit 0)
    # Build two sibling blocks differing only in X at step 9 (hi=0 vs hi=1)
    buf += struct.pack(">IIf", 0x0000000A, 0x00000000, 0.5)
    buf += struct.pack(">IIf", 0x0000000A, 0x00000001, 1.5)
    # 8-byte sentinel + ~'1'\r\n!AA!\r\n~'N'\r\n
    buf += struct.pack(">II", 0xFFFFFFF0, 0xFFFFFFFF)
    buf += _invert_ascii("1\r\n") + b"!AA!\r\n" + _invert_ascii("N\r\n")

    p = tmp_path / "aniso_v4.mdl"
    p.write_bytes(bytes(buf))
    mdl = read_mdl(p)
    assert mdl.eof_remainder_bytes == 0
    assert mdl.unseen.events == []
    assert len(mdl.blocks) == 2
    b0, b1 = mdl.blocks
    # dx=1024/2^10=1.0, dy=1024/2^9=2.0 (capped at dy_depth=9!), dz=1024/2^10=1.0
    assert (b0.dx, b0.dy, b0.dz) == (1.0, 2.0, 1.0)
    assert (b1.x - b0.x, b1.y - b0.y, b1.z - b0.z) == (1.0, 0.0, 0.0)
    assert mdl.footer_text == ""


def _build_synthetic_binary_str(
    records: list[tuple[int, float, float, float, str]],
    *,
    terminal_unterminated_break: bool = True,
) -> bytes:
    buf = bytearray()
    buf += b"bin_demo,01-Jan-26,,SSI_STYLES:styles.ssi\r\n"
    buf += b"0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0\r\n"
    buf += b"\x00\x00\x00\x00\x00"
    for sid, y_val, x_val, z_val, desc in records:
        buf += struct.pack(">iddd", sid, y_val, x_val, z_val)
        buf += desc.encode("ascii") + b"\x00"
    if terminal_unterminated_break:
        buf += struct.pack(">iddd", 0, 0.0, 0.0, 0.0)
    buf += b"END\x00"
    return bytes(buf)


def test_read_str_binary_matches_ascii_and_terminal_break(tmp_path: pathlib.Path) -> None:
    p = tmp_path / "bin_demo.str"
    p.write_bytes(
        _build_synthetic_binary_str(
            [
                (1, 5360100.0, 357000.0, 250.0, "ORE,1"),
                (1, 5360200.0, 357050.0, 260.0, ""),
                (0, 0.0, 0.0, 0.0, ""),
                (2, 5360300.0, 357100.0, 270.0, "BW (4),27"),
            ],
            terminal_unterminated_break=True,
        )
    )
    sf = read_str(p)
    assert sf.is_binary is True
    assert sf.name == "bin_demo"
    assert len(sf.strings) == 2
    assert sf.strings[0].string_id == 1
    assert sf.strings[0].descriptors == [["ORE", "1"], []]
    assert sf.strings[1].string_id == 2
    assert sf.strings[1].descriptors == [["BW (4)", "27"]]
    assert sf.all_points[0] == (357000.0, 5360100.0, 250.0)
    # 1-based record slots: 1=pt0, 2=pt1, 3=None (mid break), 4=pt2, 5=None (terminal break)
    assert len(sf.record_points) == 5
    assert sf.record_points[2] is None
    assert sf.record_points[3] == (357100.0, 5360300.0, 270.0)
    assert sf.record_points[4] is None
    assert sf.unseen.events == []


def test_read_dtm_binary_direct_prefix_and_compact_submeshes(tmp_path: pathlib.Path) -> None:
    s = tmp_path / "solid.str"
    # Slots: 1..4 on string 1, slot 5 = break (None), slots 6..8 on string 2
    s.write_bytes(
        _build_synthetic_binary_str(
            [
                (1, 100.0, 10.0, 0.0, ""),
                (1, 100.0, 20.0, 0.0, ""),
                (1, 110.0, 20.0, 5.0, ""),
                (1, 110.0, 10.0, 5.0, ""),
                (0, 0.0, 0.0, 0.0, ""),
                (2, 200.0, 30.0, 10.0, ""),
                (2, 200.0, 40.0, 10.0, ""),
                (2, 210.0, 35.0, 15.0, ""),
            ],
            terminal_unterminated_break=True,
        )
    )

    dtm_buf = bytearray()
    dtm_buf += b"solid.str,0000000000;algorithm=standard;fields=x,y\r\n"
    dtm_buf += (b"\x00" * 33) + b"END\x00"
    # Mesh 1 (full header): object 1, mesh 1, two adjacent triangles sharing edge (1, 3)
    # tri 1: (1, 2, 3), edge (3, 1) -> neighbour 2
    # tri 2: (1, 3, 4), edge (1, 3) -> neighbour 1
    dtm_buf += struct.pack(">iiiBi", 1, 1, 0, 2, 1)
    dtm_buf += b"neighbours=yes,validated=true,closed=yes,direction=solid,algorithm=legacy\x00"
    dtm_buf += struct.pack(">8i", 3, 1, 1, 2, 3, 0, 0, 2) + b"\x00"
    # Final triangle before compact submesh header omits trailing NUL
    dtm_buf += struct.pack(">8i", 3, 2, 1, 3, 4, 1, 0, 0)
    # Compact submesh header with non-consecutive mesh ID 4 (gap 1 -> 4)
    dtm_buf += struct.pack(">iBi", 0, 2, 4)
    dtm_buf += b"neighbours=yes,validated=true,closed=no,algorithm=retriangulation\x00"
    dtm_buf += struct.pack(">8i", 3, 1, 1, 2, 4, 0, 0, 0) + b"\x00"
    # Second full header: object 2, mesh 1, validated=false without closed/direction, referencing slots 6,7,8
    dtm_buf += struct.pack(">iiiBi", 1, 2, 0, 2, 1)
    dtm_buf += b"neighbours=yes,validated=false,algorithm=legacy\x00"
    dtm_buf += struct.pack(">8i", 3, 1, 6, 7, 8, 0, 0, 0) + b"\x00"
    dtm_buf += b"\xff" * 8

    d = tmp_path / "solid.dtm"
    d.write_bytes(bytes(dtm_buf))

    dtm = read_dtm(d)
    assert dtm.is_binary is True
    assert len(dtm.points) == 7  # slot 5 break compacted out
    assert len(dtm.trisolations) == 3
    assert [(ts.object_id, ts.trisolation_id) for ts in dtm.trisolations] == [(1, 1), (1, 4), (2, 1)]
    assert dtm.trisolations[0].attributes["direction"] == "solid"
    assert dtm.trisolations[2].attributes["validated"] == "false"
    # Slots 6, 7, 8 (0-based 5, 6, 7) remap to dense indices 4, 5, 6 after removing break at raw slot 5
    assert dtm.trisolations[2].triangles == [(4, 5, 6)]
    assert len(dtm.triangles) == 4
    assert dtm.unseen.events == []


def test_read_dtm_binary_embedded_coordinate_prefix(tmp_path: pathlib.Path) -> None:
    # Pair binary DTM with an ASCII STR to verify mixed pairing works transparently
    s = tmp_path / "emb.str"
    s.write_text(
        "emb,01-Jan-26,,\n"
        "0, 0, 0, 0, 0, 0, 0\n"
        "1, 10.0, 1.0, 0.0,\n"
        "1, 20.0, 2.0, 0.0,\n"
        "1, 15.0, 3.0, 1.0,\n"
        "0, 0, 0, 0, END\n",
        encoding="utf-8",
    )
    dtm_buf = bytearray()
    dtm_buf += b"emb.str,0000000000;algorithm=standard;fields=x,y\r\n"
    dtm_buf += b"\x00\x00\x00\x00"
    dtm_buf += struct.pack(">iBddd", 0, 1, 1.0, 10.0, 0.0)
    dtm_buf += struct.pack(">iBddd", 0, 1, 3.0, 15.0, 1.0)
    dtm_buf += (b"\x00" * 58) + b"END\x00"
    dtm_buf += struct.pack(">iiiBi", 1, 1, 0, 2, 1)
    dtm_buf += b"neighbours=yes,validated=true,closed=no,algorithm=legacy\x00"
    dtm_buf += struct.pack(">8i", 3, 1, 1, 2, 3, -1, 0, 0) + b"\x00"
    dtm_buf += b"\xff" * 8

    d = tmp_path / "emb.dtm"
    d.write_bytes(bytes(dtm_buf))

    dtm = read_dtm(d)
    assert dtm.is_binary is True
    assert len(dtm.points) == 3
    assert dtm.triangles == [(0, 1, 2)]
    assert dtm.unseen.events == []


def test_binary_str_and_dtm_reject_malformed_inputs(tmp_path: pathlib.Path) -> None:
    # Binary STR with NUL bytes but invalid prefix must raise (never silently return 0 strings)
    bad_str = tmp_path / "bad.str"
    bad_str.write_bytes(b"hdr1\n0,0,0,0\n\x00\x01\x02\x03\x04END\x00")
    with pytest.raises(ValueError, match="unrecognized binary STR prefix"):
        read_str(bad_str)

    # Binary STR with non-zero break payload must raise
    bad_break = tmp_path / "bad_break.str"
    bad_break.write_bytes(_build_synthetic_binary_str([(0, 1.0, 0.0, 0.0, "")], terminal_unterminated_break=False))
    with pytest.raises(ValueError, match="malformed binary STR break"):
        read_str(bad_break)

    # Binary DTM with missing final 0xFF marker must raise (never silently return 0 triangles)
    bad_dtm = tmp_path / "bad.dtm"
    bad_dtm.write_bytes(b"x.str,0\n" + (b"\x00" * 33) + b"END\x00")
    with pytest.raises(ValueError, match="0xFF"):
        read_dtm(bad_dtm)

    # Binary DTM with non-reciprocal neighbour must raise
    bad_nb = tmp_path / "bad_nb.dtm"
    nb_buf = bytearray()
    nb_buf += b"x.str,0\n" + (b"\x00" * 33) + b"END\x00"
    nb_buf += struct.pack(">iiiBi", 1, 1, 0, 2, 1)
    nb_buf += b"neighbours=yes,validated=true,algorithm=legacy\x00"
    nb_buf += struct.pack(">8i", 3, 1, 1, 2, 3, 2, 0, 0) + b"\x00"
    nb_buf += struct.pack(">8i", 3, 2, 1, 2, 4, 0, 0, 0) + b"\x00"  # does not point back to tri 1
    nb_buf += b"\xff" * 8
    bad_nb.write_bytes(bytes(nb_buf))
    with pytest.raises(ValueError, match="not reciprocal"):
        read_dtm(bad_nb)
