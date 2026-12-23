"""Integration tests against real public Surpac samples cached under surpac_samples/."""

from __future__ import annotations

import pathlib

import pytest

from pysrread import read_dtm, read_mdl, read_str

SAMPLES = pathlib.Path(__file__).resolve().parent.parent / "surpac_samples"


@pytest.mark.skipif(not (SAMPLES / "str").exists(), reason="surpac_samples/ not fetched")
def test_all_public_str_files_parse() -> None:
    files = sorted((SAMPLES / "str").glob("*.str"))
    assert len(files) >= 5
    for p in files:
        sf = read_str(p)
        assert len(sf.all_points) > 0, f"{p.name}: no points"
        assert sf.unseen.events == [], f"{p.name}: {sf.unseen.events}"


@pytest.mark.skipif(not (SAMPLES / "dtm").exists(), reason="surpac_samples/ not fetched")
def test_all_public_dtm_files_parse_cleanly() -> None:
    files = sorted((SAMPLES / "dtm").glob("*.dtm"))
    assert len(files) >= 5
    for p in files:
        dtm = read_dtm(p)
        assert len(dtm.triangles) > 0, f"{p.name}: no triangles"
        assert dtm.unseen.events == [], f"{p.name}: {dtm.unseen.events}"
        if dtm.points:
            n_pts = len(dtm.points)
            for a, b, c in dtm.triangles:
                assert 0 <= a < n_pts and 0 <= b < n_pts and 0 <= c < n_pts


@pytest.mark.skipif(not (SAMPLES / "mdl").exists(), reason="surpac_samples/ not fetched")
def test_all_public_mdl_v3_and_v4_exact_eof_and_volume() -> None:
    expected = {
        "tas_06_5256_comstock__comstockv3.mdl": ("Version 4.0", 3_329),
        "tas_06_5333_el20__mariposaeast.mdl": ("Version 3.0", 42_448),
        "tas_06_5333_el20__oceana_pit.mdl": ("Version 3.0", 45_525),
        "tas_06_5333_el20__oceana_pit_miningv2.mdl": ("Version 3.0", 26_439),
        "tas_09_5869_rl05__montana_mar07.mdl": ("Version 3.0", 9_565),
        "tas_09_5869_rl05__queen_hill_mar07.mdl": ("Version 3.0", 349_839),
        "tas_09_5869_rl05__severn_mar07.mdl": ("Version 3.0", 26_828),
        "tas_09_5983_boldhead__bold_head_25.mdl": ("Version 4.0", 368_157),
        "tas_18_7898_hampshire__EL352006_201802_07_AppendixA_hampshire2.mdl": ("Version 3.0", 48_174),
    }
    checked = 0
    for name, (ver, expected_blocks) in expected.items():
        p = SAMPLES / "mdl" / name
        if not p.exists():
            continue
        checked += 1
        mdl = read_mdl(p)
        assert mdl.version == ver, f"{name}: got {mdl.version}"
        assert mdl.eof_remainder_bytes == 0, f"{name}: rem={mdl.eof_remainder_bytes}"
        assert mdl.unseen.events == [], f"{name}: unseen={mdl.unseen.events}"
        assert len(mdl.blocks) == expected_blocks, f"{name}: got {len(mdl.blocks)}"
        # Exact 100.0000% volume conservation inside model bounding box
        vol = sum(b.dx * b.dy * b.dz for b in mdl.blocks)
        xs = [b.x - b.dx * 0.5 for b in mdl.blocks] + [b.x + b.dx * 0.5 for b in mdl.blocks]
        ys = [b.y - b.dy * 0.5 for b in mdl.blocks] + [b.y + b.dy * 0.5 for b in mdl.blocks]
        zs = [b.z - b.dz * 0.5 for b in mdl.blocks] + [b.z + b.dz * 0.5 for b in mdl.blocks]
        bbox_vol = (max(xs) - min(xs)) * (max(ys) - min(ys)) * (max(zs) - min(zs))
        assert abs(vol - bbox_vol) / bbox_vol < 1e-9, f"{name}: vol={vol} vs bbox={bbox_vol}"
    assert checked >= 7


@pytest.mark.skipif(not (SAMPLES / "mdl").exists(), reason="surpac_samples/ not fetched")
def test_severn_mdl_matches_dtm_wireframe_geometry() -> None:
    mdl_p = SAMPLES / "mdl" / "tas_09_5869_rl05__severn_mar07.mdl"
    dtm_p = SAMPLES / "dtm" / "tas_09_5869_rl05__severn_orezone2.dtm"
    if not (mdl_p.exists() and dtm_p.exists()):
        pytest.skip("Severn pair not cached")
    mdl = read_mdl(mdl_p)
    dtm = read_dtm(dtm_p)
    ore = [b for b in mdl.blocks if b.values.get("ore") == "Severn"]
    assert len(ore) == 7_904
    dx_pts = [pt[0] for pt in dtm.points]
    dy_pts = [pt[1] for pt in dtm.points]
    dz_pts = [pt[2] for pt in dtm.points]
    assert abs(min(b.x - b.dx * 0.5 for b in ore) - min(dx_pts)) < 2.0
    assert abs(max(b.x + b.dx * 0.5 for b in ore) - max(dx_pts)) < 2.0
    assert abs(min(b.y - b.dy * 0.5 for b in ore) - min(dy_pts)) < 2.0
    assert abs(max(b.y + b.dy * 0.5 for b in ore) - max(dy_pts)) < 5.0
    assert abs(min(b.z - b.dz * 0.5 for b in ore) - min(dz_pts)) < 2.0
    assert abs(max(b.z + b.dz * 0.5 for b in ore) - max(dz_pts)) < 4.0


@pytest.mark.skipif(not (SAMPLES / "mdl").exists(), reason="surpac_samples/ not fetched")
def test_comstock_v4_inverted_tcl_footer() -> None:
    p = SAMPLES / "mdl" / "tas_06_5256_comstock__comstockv3.mdl"
    if not p.exists():
        pytest.skip("comstockv3.mdl not cached")
    mdl = read_mdl(p, max_blocks=100)
    assert mdl.version == "Version 4.0"
    assert mdl.origin == (357470.0, 5360390.0, 240.0)
    assert len(mdl.attributes) == 35
    assert len(mdl.blocks) == 100
    assert "Surpac Vision" in mdl.footer_text
