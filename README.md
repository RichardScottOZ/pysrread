# pysrread — Clean-Room GEOVIA Surpac Format Readers

> [!IMPORTANT]
> **Clean-Room & Non-Affiliation Notice**
>
> `pysrread` is an independent, **clean-room**, **read-only** open-source Python project for reading legacy and modern **GEOVIA Surpac** geological & mine-planning data files (`.str`, `.dtm`, `.mdl`) archived in public government mineral-exploration repositories.
>
> - **Not affiliated with or endorsed by Dassault Systèmes / GEOVIA.** "GEOVIA" and "Surpac" are trademarks of Dassault Systèmes SE or its subsidiaries.
> - **Zero proprietary software or code used.** All format documentation and parsing logic were derived strictly by inspecting publicly archived statutory government exploration filings (Mineral Resources Tasmania `tasxplor`, Newfoundland & Labrador GeoFiles, Geological Survey of Queensland, WA WAMEX, BC ARIS) — with no Surpac installation, SDK, binaries, or decompilation.
> - **Strictly read-only.** This repository reads public geological data and exports it to open scientific formats (`.obj`, `.csv`, `.parquet`, `.vtp`, `.vtu`, `.geoh5`); it does not write, create, or modify proprietary Surpac files.
> - **No warranties / archival & interoperability use only.** Provided under the MIT License as-is for data preservation, geoscientific research, and open-data interoperability.

---

## Visual Showcase (Rendered Directly From Public Government Archives — Zero Surpac Software)

### 1. Octree Block Model ↔ Wireframe Geometric Witness (TAS MRT 09_5869 Severn)
Decoded directly from `severn_mar07.mdl` (Version 3.0, 26,828 octree blocks; 7,904 `ore == "Severn"` blocks) overlaid with `severn_orezone2.dtm` + `.str` (110 triangles). All six bounding-box faces align within sub-block tolerance (`ΔX = 0.2–0.9 m`, `ΔY = 0.3–3.8 m`, `ΔZ = 0.7–2.7 m` across a 400 m orebody).

![Severn octree block model aligned with DTM wireframe](examples/figures/severn_octree_wireframe_alignment.png)

### 2. Version 4.0 Octree Block Models: 4-Byte LSB & 8-Byte Anisotropic (Comstock & Bold Head)
- **Left:** `comstockv3.mdl` (Version 4.0, 4-byte LSB Morton codes `8×8×8`, 3,329 blocks, `0 B` EOF remainder, inverted Tcl audit log decoded) + `12measured_solid1.dtm`.
- **Right:** `bold_head_25.mdl` (Version 4.0, 8-byte `(lo_u32, hi_u32)` anisotropic `10×9×10` Morton codes, 368,157 unique blocks, `0` duplicates, `100.0000%` volume conservation, `0 B` EOF remainder) + `bfb_275.dtm` & `west_b_l.dtm`.

![Version 4.0 octree block models Comstock and Bold Head](examples/figures/v4_octree_models.png)

### 3. Wireframe Triangulation, Octree Depth Distribution & Exact Volume Conservation
Across **920,304 leaf blocks** in **9 public `.mdl` files** (7 Version 3.0 + 2 Version 4.0), every file parses to **`0 B` EOF remainder**, **`0` unseen warnings**, and **`100.0000%` exact volume conservation**.

![Oceana DTMs, octree depth histogram, and 100% volume conservation](examples/figures/surpac_validation_summary.png)

---

## Supported Formats & Verification Status

| Extension | Format Description | Status | Verified Public Corpus | Open Export Targets |
| :--- | :--- | :--- | :--- | :--- |
| **`.str`** | Surpac ASCII string file (`string_id, Y, X, Z, D1..Dn`; auto-normalized to `(X, Y, Z)` + 1-based record slots) | **Supported** | 17 files (AU + CA, up to 74,189 pts) | `.csv`, `.parquet`, `.vtp`, `.geoh5` |
| **`.dtm`** | Surpac ASCII triangulation (`OBJECT` / `TRISOLATION` + boundary polygons + legacy inline-vertex DTMs; auto-pairs sibling `.str`) | **Supported** | 18 files (AU + CA, up to 38 trisolations / 5,812 tris) | `.obj`, `.vtp`, `.geoh5` |
| **`.mdl` (v3.0)** | Surpac binary octree block model (big-endian, MSB-aligned 32-bit Morton codes, `int32`/`float32`/`float64`/interned `string` + calculated expressions) | **Supported (0 B tail)** | 7 files (**548,818 blocks**, 100.0000% vol) | `.csv`, `.parquet`, `.vtu`, `.geoh5` |
| **`.mdl` (v4.0)** | Surpac binary octree block model (LSB-aligned 4-byte & 8-byte `(lo_u32, hi_u32)` anisotropic `dx×dy×dz` Morton codes, `0xFFFFFFF0` sentinel + `!AA!` bitwise-inverted Tcl audit footer) | **Supported (0 B tail)** | 2 files (**371,486 blocks**, 100.0000% vol) | `.csv`, `.parquet`, `.vtu`, `.geoh5` |
| **Binary `.dtm`/`.str`** | Legacy/compact binary Surpac wireframes & strings | *Planned* | Not yet seen in sample corpus; see [`gmchicot/ryan-tools`](https://github.com/gmchicot/ryan-tools) | — |
| **`.sdm`** | Newer GEOVIA Surpac Data Model | *Monitoring* | `0` Surpac `.sdm` files across 13.92M indexed public archive rows (4,992 `.sdm` hits were Quantec/MT EM station files); see [GEOVIA Community post](https://3dswym.3dexperience.3ds.com/post/geovia-user-community/sdm-a-format-for-the-future_a8NsLaURRgyFiv26JDkhbA) | — |

Full byte-level format notes live in [`FORMATS.md`](FORMATS.md) and sample provenance in [`docs/provenance.md`](docs/provenance.md).

---

## Installation

Pure Python (`>=3.10`) with **zero mandatory dependencies** for core reading (`pysrread`):

```bash
git clone https://github.com/RichardScottOZ/pysrread.git
cd pysrread
pip install -e .
```

For open-format exports (`.parquet`, `.vtp`, `.vtu`, `.geoh5`) and development/tests:

```bash
pip install -e ".[export,dev]"
```

---

## Python API Quick Start

```python
from pysrread import read_str, read_dtm, read_mdl

# 1. Surpac ASCII string file (automatically swaps Surpac Y, X, Z -> standard X, Y, Z)
sf = read_str("surpac_samples/str/tas_09_5869_rl05__severn_orezone2.str")
print(len(sf.strings), "strings,", len(sf.all_points), "vertices")

# 2. Surpac ASCII DTM wireframe (auto-locates sibling .str and remaps 1-based record slots)
dtm = read_dtm("surpac_samples/dtm/tas_09_5869_rl05__severn_orezone2.dtm")
print(len(dtm.points), "verts,", len(dtm.triangles), "triangles,", len(dtm.trisolations), "trisolations")

# 3. Surpac binary octree block model (Version 3.0 & Version 4.0)
mdl = read_mdl("surpac_samples/mdl/tas_09_5983_boldhead__bold_head_25.mdl")
print(mdl.version, len(mdl.blocks), "blocks, remainder:", mdl.eof_remainder_bytes, "B")
b0 = mdl.blocks[0]
print(f"centroid=({b0.x}, {b0.y}, {b0.z}) size=({b0.dx} x {b0.dy} x {b0.dz}) attrs={b0.values}")
```

---

## CLI Runbook

### 1. Fetch Public Government Samples (Gitignored under `surpac_samples/`)
```bash
python fetch_surpac_samples.py
```

### 2. Triage Any Folder of Surpac Files
```bash
python sr_triage.py surpac_samples/
```

### 3. Convert to Open Formats (`.obj`, `.csv`, `.parquet`, `.vtp`, `.vtu`, `.geoh5`)
```bash
# DTM wireframe -> Wavefront OBJ, VTK PolyData (.vtp), or Geoscience ANALYST (.geoh5)
python sr_convert.py surpac_samples/dtm/tas_09_5869_rl05__severn_orezone2.dtm -o out/severn.obj
python sr_convert.py surpac_samples/dtm/tas_09_5869_rl05__severn_orezone2.dtm -o out/severn.vtp
python sr_convert.py surpac_samples/dtm/tas_09_5869_rl05__severn_orezone2.dtm -o out/severn.geoh5

# String file -> CSV, Apache Parquet, VTP polylines, or GeoH5 Curve
python sr_convert.py surpac_samples/str/tas_09_5869_rl05__severn_orezone2.str -o out/severn_str.parquet

# Binary Octree Block Model (.mdl) -> Parquet, 3D Hexahedral VTK (.vtu), CSV, or GeoH5 Points
python sr_convert.py surpac_samples/mdl/tas_06_5256_comstock__comstockv3.mdl -o out/comstock.parquet
python sr_convert.py surpac_samples/mdl/tas_06_5256_comstock__comstockv3.mdl -o out/comstock.vtu
python sr_convert.py surpac_samples/mdl/tas_06_5256_comstock__comstockv3.mdl -o out/comstock.geoh5
```

### 4. Privacy-Safe Structural Scanner (`pysrread.unseen`)
Encountered a new `.mdl` version, unknown attribute type code, or non-zero EOF remainder on a private dataset? Run the privacy-safe scanner — it **never prints filenames, model names, attribute names, coordinates, grades, or string contents**, making its output safe to paste directly into a GitHub issue:

```bash
python -m pysrread.unseen path/to/your/surpac_folder_or_file
```

Example output:
```text
pysrread.unseen privacy-safe structural scan (1 file(s))
Note: No filenames, model names, attribute names, coordinates, or grades are printed.

[001] .mdl | version=Version 4.0 header_ints=(2, 7, 10, 9, 10) n_attrs=7 attr_types={'0x01': 2, '0x02': 3, '0x12': 2} n_blocks=368157 depth_range=(3, 10) n_strings=0 has_footer=False eof_remainder_bytes=0 unseen_kinds=[]

Status: CLEAN (0 unseen events, 0 B remainder)
```

---

## Running Tests & Reproducing Showcase Figures

```bash
ruff check pysrread tests sr_triage.py sr_convert.py fetch_surpac_samples.py examples/render_surpac_showcase.py
pytest -v
python examples/render_surpac_showcase.py
```

---

## Related Open-Source Geological Format Readers

- [`pylfread`](https://github.com/RichardScottOZ/pylfread) — Clean-room reader for Leapfrog Geo / Viewer formats
- [`pymmread`](https://github.com/RichardScottOZ/pymmread) — Clean-room reader for Micromine formats (`.TRIDB`, `.TDB`, `.DHDB`, `.DAT`, `.GRD`)
- [`pygocad`](https://github.com/RichardScottOZ/pygocad) — Pure-Python reader & open-format converter for GOCAD formats (`.ts`, `.vo`, `.sg`, `.vs`, `.pl`)
- [`pyvnread`](https://github.com/RichardScottOZ/pyvnread) — Clean-room reader for Maptek Vulcan formats (`.00t`, `.bmf`, `.isis`, `.dgd.isis`, `.arch_d`, `vulZ`)
- [`gmchicot/ryan-tools`](https://github.com/gmchicot/ryan-tools) — Surpac binary `.dtm` / `.str` format notes & tooling
- [`matthew-nimmo/mining-ds-toolkit`](https://github.com/matthew-nimmo/mining-ds-toolkit) — Datamine binary `.dm` converter ([Python conversion fork](https://github.com/RichardScottOZ/mining-ds-toolkit))
- [`ObjectivitySRC/PVGPlugins`](https://github.com/ObjectivitySRC/PVGPlugins) — Legacy C++ Datamine `.dm` reader (`DataMineReader`)
- [`jcapriot/pygdb`](https://github.com/jcapriot/pygdb) — Clean-room Geosoft `.gdb` / `.grd` reader in Rust & Python ([HTTP-206 remote-scan fork](https://github.com/RichardScottOZ/pygdb))
