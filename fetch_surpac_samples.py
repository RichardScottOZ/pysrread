#!/usr/bin/env python3
"""Fetch a diverse public sample set of GEOVIA Surpac files (.str, .dtm, .mdl)
from open government exploration archives (BC ARIS, QLD GSQ, TAS MRT, NL GeoFiles)
using HTTP-206 Range single-member ZIP extraction (falls back to streaming when needed).

Stores samples locally under surpac_samples/{str,dtm,mdl}/ (gitignored).
"""

from __future__ import annotations

import pathlib
import ssl
import struct
import time
import urllib.request
import zlib

try:
    import truststore

    truststore.inject_into_ssl()
except ImportError:
    pass

ROOT = pathlib.Path(__file__).resolve().parent
OUT = ROOT / "surpac_samples"
CTX = ssl.create_default_context()
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/126.0.0.0"

# (local_tag, zip_url, member_substring_or_none_for_auto)
# Note: when fetching a .dtm we also fetch its matching .str sibling automatically!
TARGETS: list[tuple[str, str, str | None]] = [
    # Canada NL GeoFiles 012A/1478 (Daniels Pond .mdl + .dtm/.str)
    ("ca_nl_012a1478_daniels", "https://gis.geosurv.gov.nl.ca/geofilezip/NF/012A/012A1478.zip", None),
    # Australia QLD GSQ (Mt Garnet Surpac .mdl)
    (
        "qld_mt_garnet",
        "https://geoscience.data.qld.gov.au/data/dataset/add5f805-f015-44e0-a8bc-3e4531b6bfec/resource/30408ce8-ac73-4e40-9923-57c965258a1c/download/resource-data.zip",
        ".mdl",
    ),
    # Australia WA WAMEX (2018 Jaurdi Gold Surpac .mdl)
    (
        "wa_wamex_jaurdi18",
        "https://geodocsget.dmirs.wa.gov.au/api/GeoDocsGet?filekey=0b29e61a-e720-4734-9da5-c783d842abcb-1nbh0x741hzil010lmfmseudttvu27ahgxol4mht",
        ".mdl",
    ),
    # Australia TAS MRT multi-era (2006–2022) .mdl + .dtm/.str block models & wireframes
    ("tas_06_5256_comstock", "https://www.mrt.tas.gov.au/mrtdoc/tasxplor/download/06_5256/06_5256.zip", None),
    ("tas_06_5333_el20", "https://www.mrt.tas.gov.au/mrtdoc/tasxplor/download/06_5333/EL20_2002.zip", None),
    ("tas_09_5869_rl05", "https://www.mrt.tas.gov.au/mrtdoc/tasxplor/download/09_5869/09_5869.zip", None),
    ("tas_09_5983_boldhead", "https://www.mrt.tas.gov.au/mrtdoc/tasxplor/download/09_5983/data.zip", None),
    ("tas_10_6173_dolphin", "https://www.mrt.tas.gov.au/mrtdoc/tasxplor/download/10_6173/App5_data.zip", None),
    ("tas_12_6457_kara2", "https://www.mrt.tas.gov.au/mrtdoc/tasxplor/download/12_6457/12_6457.zip", None),
    ("tas_15_7341_boldhead", "https://www.mrt.tas.gov.au/mrtdoc/tasxplor/download/15_7341/EL192001_201512.zip", None),
    (
        "tas_18_7898_hampshire",
        "https://www.mrt.tas.gov.au/mrtdoc/tasxplor/download/18_7898/EL352006_201802_AppendixA_Hampshire_Resource_Estimation.zip",
        None,
    ),
    (
        "tas_22_8561_oceana22",
        "https://www.mrt.tas.gov.au/mrtdoc/tasxplor/download/22_8561/RL32009_202202_03_Appendix_A_3D_files.zip",
        None,
    ),
]

MAX_MEMBER_BYTES = 25 * 1024 * 1024  # keep sample cache compact (<=25 MB per file)


def _range_get(url: str, start: int, end: int, timeout: int = 30) -> tuple[bytes, int]:
    req = urllib.request.Request(
        url, headers={"User-Agent": UA, "Range": f"bytes={start}-{end}"}
    )
    with urllib.request.urlopen(req, context=CTX, timeout=timeout) as r:
        cr = r.headers.get("Content-Range", "")
        total = int(cr.split("/")[-1]) if "/" in cr and cr.split("/")[-1].isdigit() else 0
        return r.read(), total


def _head_size(url: str, timeout: int = 20) -> int:
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": UA})
    with urllib.request.urlopen(req, context=CTX, timeout=timeout) as r:
        cl = r.headers.get("Content-Length", "0")
        return int(cl) if cl.isdigit() else 0


def _list_cd(url: str) -> list[dict]:
    total = _head_size(url)
    if total <= 22:
        raise RuntimeError(f"bad content-length {total}")
    tail_len = min(total, 256 * 1024)
    tail, _ = _range_get(url, total - tail_len, total - 1)
    eocd = tail.rfind(b"PK\x05\x06")
    if eocd < 0:
        raise RuntimeError("EOCD not found")
    cd_size, cd_off = struct.unpack_from("<II", tail, eocd + 12)
    # ZIP64 support
    if cd_off == 0xFFFFFFFF or cd_size == 0xFFFFFFFF:
        loc = tail.rfind(b"PK\x06\x07", 0, eocd)
        if loc < 0:
            raise RuntimeError("ZIP64 locator missing")
        z64_off = struct.unpack_from("<Q", tail, loc + 8)[0]
        z64_buf, _ = _range_get(url, z64_off, z64_off + 96)
        cd_size, cd_off = struct.unpack_from("<QQ", z64_buf, 40)
    if cd_off >= total - tail_len and cd_off + cd_size <= total:
        rel = cd_off - (total - tail_len)
        cd = tail[rel : rel + cd_size]
    else:
        cd, _ = _range_get(url, cd_off, cd_off + cd_size - 1)
    entries = []
    pos = 0
    while pos + 46 <= len(cd) and cd[pos : pos + 4] == b"PK\x01\x02":
        (
            _ver_m, _ver_n, _flag, method, _mt, _md, _crc,
            comp_sz, uncomp_sz, fn_len, ex_len, cm_len,
            _dno, _iat, _eat, lfh_off,
        ) = struct.unpack_from("<HHHHHHIIIHHHHHII", cd, pos + 4)
        fn = cd[pos + 46 : pos + 46 + fn_len].decode("utf-8", "replace")
        extra = cd[pos + 46 + fn_len : pos + 46 + fn_len + ex_len]
        # parse ZIP64 extra if present
        ep = 0
        while ep + 4 <= len(extra):
            eid, esz = struct.unpack_from("<HH", extra, ep)
            ep += 4
            if eid == 0x0001:
                zp = ep
                if uncomp_sz == 0xFFFFFFFF and zp + 8 <= ep + esz:
                    uncomp_sz = struct.unpack_from("<Q", extra, zp)[0]
                    zp += 8
                if comp_sz == 0xFFFFFFFF and zp + 8 <= ep + esz:
                    comp_sz = struct.unpack_from("<Q", extra, zp)[0]
                    zp += 8
                if lfh_off == 0xFFFFFFFF and zp + 8 <= ep + esz:
                    lfh_off = struct.unpack_from("<Q", extra, zp)[0]
            ep += esz
        entries.append(
            {"name": fn, "method": method, "comp_sz": comp_sz, "uncomp_sz": uncomp_sz, "lfh_off": lfh_off}
        )
        pos += 46 + fn_len + ex_len + cm_len
    return entries


def _extract_member(url: str, e: dict) -> bytes:
    lfh, _ = _range_get(url, e["lfh_off"], e["lfh_off"] + 255)
    fn_len, ex_len = struct.unpack_from("<HH", lfh, 26)
    data_start = e["lfh_off"] + 30 + fn_len + ex_len
    comp, _ = _range_get(url, data_start, data_start + e["comp_sz"] - 1, timeout=60)
    if e["method"] == 0:
        return comp
    if e["method"] == 8:
        return zlib.decompress(comp, -zlib.MAX_WBITS)
    raise RuntimeError(f"unsupported ZIP method {e['method']}")


def main() -> None:
    for d in ("str", "dtm", "mdl"):
        (OUT / d).mkdir(parents=True, exist_ok=True)
    fetched = {"str": 0, "dtm": 0, "mdl": 0}
    for tag, url, filt in TARGETS:
        try:
            entries = _list_cd(url)
        except Exception as e:
            print(f"[WARN] {tag}: CD failed: {e}", flush=True)
            continue
        wanted = []
        for e in entries:
            nl = e["name"].lower()
            if filt and filt.lower() not in nl:
                continue
            if not nl.endswith((".mdl", ".dtm", ".str")):
                continue
            if e["uncomp_sz"] == 0 or e["uncomp_sz"] > MAX_MEMBER_BYTES:
                continue
            wanted.append(e)
        # Keep up to 4 smallest .mdl + 3 smallest .dtm (and their matching .str) per archive
        mdls = sorted([e for e in wanted if e["name"].lower().endswith(".mdl")], key=lambda x: x["uncomp_sz"])[:3]
        dtms = sorted([e for e in wanted if e["name"].lower().endswith(".dtm")], key=lambda x: x["uncomp_sz"])[:2]
        dtm_stems = {pathlib.PurePosixPath(e["name"].lower()).with_suffix("").as_posix() for e in dtms}
        strs = [e for e in entries if e["name"].lower().endswith(".str") and pathlib.PurePosixPath(e["name"].lower()).with_suffix("").as_posix() in dtm_stems and e["uncomp_sz"] <= MAX_MEMBER_BYTES]
        for e in mdls + dtms + strs:
            ext = pathlib.PurePosixPath(e["name"].lower()).suffix.lstrip(".")
            base = pathlib.PurePosixPath(e["name"]).name
            dest = OUT / ext / f"{tag}__{base}"
            if dest.exists():
                continue
            try:
                time.sleep(0.2)
                data = _extract_member(url, e)
                dest.write_bytes(data)
                fetched[ext] += 1
                print(f"  [OK] {ext:3s} {len(data):>10,d} B -> {dest.relative_to(ROOT)}", flush=True)
            except Exception as err:
                print(f"  [WARN] {tag} {e['name']}: {err}", flush=True)
    print(f"\nDone. Newly fetched: {fetched}")


if __name__ == "__main__":
    main()
