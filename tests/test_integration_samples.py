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


@pytest.mark.skipif(not (SAMPLES / "dtm").exists(), reason="surpac_samples/ not fetched")
def test_all_public_dtm_files_parse() -> None:
    files = sorted((SAMPLES / "dtm").glob("*.dtm"))
    assert len(files) >= 5
    for p in files:
        dtm = read_dtm(p)
        assert len(dtm.triangles) > 0, f"{p.name}: no triangles"


@pytest.mark.skipif(not (SAMPLES / "mdl").exists(), reason="surpac_samples/ not fetched")
def test_public_mdl_v3_exact_eof() -> None:
    v3_expected = {
        "tas_06_5333_el20__mariposaeast.mdl": 42_448,
        "tas_06_5333_el20__oceana_pit.mdl": 45_525,
        "tas_06_5333_el20__oceana_pit_miningv2.mdl": 26_439,
        "tas_09_5869_rl05__queen_hill_mar07.mdl": 349_839,
        "tas_09_5869_rl05__severn_mar07.mdl": 26_828,
    }
    for name, expected_blocks in v3_expected.items():
        p = SAMPLES / "mdl" / name
        if not p.exists():
            pytest.skip(f"{name} not cached")
        mdl = read_mdl(p)
        assert mdl.eof_remainder_bytes == 0, f"{name}: rem={mdl.eof_remainder_bytes}"
        assert len(mdl.blocks) == expected_blocks, f"{name}: got {len(mdl.blocks)}"


@pytest.mark.skipif(not (SAMPLES / "mdl").exists(), reason="surpac_samples/ not fetched")
def test_public_mdl_v4_header_and_blocks() -> None:
    p = SAMPLES / "mdl" / "tas_06_5256_comstock__comstockv3.mdl"
    if not p.exists():
        pytest.skip("comstockv3.mdl not cached")
    mdl = read_mdl(p, max_blocks=500)
    assert mdl.version == "Version 4.0"
    assert mdl.origin == (357470.0, 5360390.0, 240.0)
    assert len(mdl.attributes) == 35
    assert len(mdl.blocks) == 500
    assert "Surpac Vision" in mdl.footer_text
