# GEOVIA Surpac Format Notes (`FORMATS.md`)

Clean-room structural specification derived strictly from publicly archived statutory government exploration filings (Mineral Resources Tasmania `tasxplor` 2006–2022, Newfoundland & Labrador GeoFiles).

---

## 1. String Files (`.str` — ASCII & Surpac 6.9+ Binary)
### ASCII Layout
- **Line 1:** `name, date, purpose, styles`
- **Line 2:** axis/control record (`0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0`)
- **Data rows:** **`string_id, Y (Northing), X (Easting), Z (Elevation), D1, D2, ...`**
  - Surpac stores **Northing before Easting**; `pysrread.read_str()` normalizes returned points to `(x_easting, y_northing, z_elevation)`.
- **Segment break:** `0, 0.000, 0.000, 0.000,`
  - **Important for `.dtm` indexing:** Segment-break rows **advance the 1-based record counter** referenced by paired `.dtm` triangle vertex indices! `SurpacStrFile.record_points` preserves these slots (`None` at breaks) so `read_dtm()` can remap raw 1-based `.dtm` indices cleanly to dense `0..N-1` vertices without origin `(0, 0, 0)` spikes or index drift.
- **End of file:** `0, 0.000, 0.000, 0.000, END`

### Surpac 6.9+ Binary Layout (Big-Endian)
Surpac 6.9+ writes binary `.str` files by default (documented in [`gmchicot/ryan-tools`](https://github.com/gmchicot/ryan-tools/blob/main/docs/SURPAC_BINARY_STR_FORMAT.md)):
- Two CR/LF-terminated ASCII header lines, followed by `5 × 0x00` prefix bytes.
- Repeating records: `>iddd` (`28` B: `string_id`, `Y`, `X`, `Z`) + NUL-terminated ASCII comma-separated description.
- Segment break: `string_id = 0, Y = X = Z = 0.0, desc = ""` (the final break directly before `END\0` may omit its description NUL byte).
- Terminated by `b"END\x00"`. `read_str()` auto-detects binary vs ASCII and raises `ValueError` on unknown/malformed binary envelopes rather than returning empty geometry.

---

## 2. DTM / Wireframe Files (`.dtm` — ASCII & Surpac 6.9+ Binary)
### ASCII Layout
- **Line 1:** `<str_filename>,<params>;algorithm=...;fields=...`
- **Observed variants:**
  1. **Modern (`OBJECT` / `TRISOLATION`):**
     - Optional boundary/clipping polygon lines (`sid, Y, X, Z,`) appear before `0, 0.000, 0.000, 0.000, END` on open surfaces (`closed=no`, e.g., `base_ox.dtm`). The authoritative vertex table is still the sibling `.str` file.
     - Followed by `OBJECT, <id>,`, `TRISOLATION, <id>, k=v,...`, and triangle rows `tri_id, v1, v2, v3, n1, n2, n3,` (1-based vertex record indices into the sibling `.str` file, plus optional 1-based neighbor triangle IDs).
  2. **Legacy standalone inline-vertex:** Vertices appear inline before `0, 0, 0, 0, END` and triangle rows when no sibling `.str` file exists.

### Surpac 6.9+ Binary Layout (Big-Endian)
Documented in [`gmchicot/ryan-tools`](https://github.com/gmchicot/ryan-tools/blob/main/docs/SURPAC_BINARY_DTM_FORMAT.md) and supported automatically by `read_dtm()`:
- ASCII header line 1, followed by either a **direct prefix** (`33 × 0x00 + "END\0"`) or an **embedded-coordinate prefix** (`4 × 0x00` + repeating `29`-byte `>iBddd` records + `58 × 0x00 + "END\0"`).
- One or more mesh/submesh blocks:
  - **Full mesh header (`17` B, `>iiiBi`):** `flag=1, object_id, 0, type=2, mesh_id` + NUL-terminated ASCII metadata (`neighbours=yes,validated=...,algorithm=...[,closed=...][,direction=...]`).
  - **Compact submesh header (`9` B, `>iBi`):** `0, type=2, mesh_id` (strictly increasing, may have gaps) + NUL-terminated ASCII metadata.
  - **Triangle records (`32` B, `>8i` + `1` B NUL):** `vcount=3, tri_num (1..M), v1, v2, v3, n1, n2, n3` (the final triangle immediately before a compact submesh header omits its trailing NUL).
- Terminated by `8 × 0xFF`. Vertex indices resolve against the sibling `.str` file (ASCII or binary) and neighbour reciprocity is validated per mesh.

---

## 3. Binary Octree Block Model (`.mdl` — Version 3.0 & Version 4.0)

All multi-byte numeric fields are **big-endian (`>`)** IEEE-754.

### Header Layout
| Field | Version 3.0 | Version 4.0 |
| :--- | :--- | :--- |
| Magic | `### Block Model ###\n` | `### Block Model ###\n` |
| Version | `Version 3.0\n` | `Version 4.0\n` |
| Separator | `0x00` (1 B) | `0x00` (1 B) |
| Model Name | NUL-terminated ASCII | NUL-terminated ASCII |
| Description | NUL-terminated ASCII | NUL-terminated ASCII |
| Header Ints | `2 × >I` (`u0, max_depth`) | `5 × >I` (`mode, sub_flag, dx_depth, dy_depth, dz_depth`) |
| Origin & Extents | `6 × >d` (`x0, y0, z0, ext_x, ext_y, ext_z`) | `9 × >d` (`x0, y0, z0, ext_x, ext_y, ext_z, user_x, user_y, user_z`) |
| Attribute Count | `1 × >I` (`n_attrs`) | `2 × >I` (`0, n_attrs`) |

### Attribute Table (`n_attrs` entries)
Each attribute begins with: `name` (cstr), `flags` (`>I`), `decimals` (`>I`).
- **`flags == 1` (calculated expression):** followed directly by `formula` (cstr); **no stored field** in block records.
- **`flags == 0` (stored attribute):** `type_code` (`>I`), default value, `description` (cstr):
  - `0x01`: `int32` (`>i`, 4 B)
  - `0x02`: `float64` (`>d`, 8 B)
  - `0x03`: `string` (default is cstr; block records use interned string IDs)
  - `0x12`: `float32` (`>f`, 4 B)

### Block Stream & Octree Morton Code Decoding
- **Version 4.0 pre-block pad:** Always preceded by a 4-byte `0x00000000` pad immediately after the attribute table.
- **Morton code width:**
  - **Version 3.0:** Always 4 bytes (`>I`).
  - **Version 4.0:** 4 bytes (`>I`) when total path bit budget `dx_depth + dy_depth + dz_depth <= 28` (4-bit depth + ≤28 path bits ≤ 32 bits); **8 bytes stored as TWO big-endian `uint32` words `(lo_u32, hi_u32)`** (`code = lo_u32 | (hi_u32 << 32)`) when `dx_depth + dy_depth + dz_depth > 28` (e.g., `bold_head_25.mdl` has `(10, 9, 10)` → 33 bits).
- **Octree coordinate decoding** (`depth = code & 0x0F`, `bits = code >> 4`):
  - **Version 3.0 (MSB-aligned to `max_depth`):**
    - For subdivision step `s = 0 .. depth - 1`: `lvl = (max_depth - 1) - s`, `octant = (bits >> (lvl * 3)) & 0x07`.
    - Halve `(dx, dy, dz)` and add half-size when **`octant & 0x04` (X)**, **`octant & 0x02` (Y)**, **`octant & 0x01` (Z)**.
  - **Version 4.0 (LSB-aligned, anisotropic per-axis caps `dx_depth, dy_depth, dz_depth`):**
    - Starting at `bit_pos = 0`, for subdivision step `s = 0 .. depth - 1`:
      1. If `s < dz_depth`: halve `dz`; if `(bits >> bit_pos) & 1`, `oz += dz`; `bit_pos += 1`.
      2. If `s < dy_depth`: halve `dy`; if `(bits >> bit_pos) & 1`, `oy += dy`; `bit_pos += 1`.
      3. If `s < dx_depth`: halve `dx`; if `(bits >> bit_pos) & 1`, `ox += dx`; `bit_pos += 1`.
    - Centroid is `(ox + dx/2, oy + dy/2, oz + dz/2)`.
- **Interned strings (`type_code == 0x03`):**
  - `sid >= 0xFFFF0000`: followed immediately by inline `cstr`, assigned ID `0x100000000 - sid`.
  - `sid < 0xFFFF0000`: lookup into string table by `sid`.

### Version 4.0 End-of-Blocks Sentinel & Bitwise-Inverted Audit Footer
Version 4.0 block streams terminate cleanly with:
- **4-byte code models:** `0xFFFFFFF0` (4 B)
- **8-byte code models:** `0xFFFFFFF0 0xFFFFFFFF` (8 B)
- Immediately followed by the trailer:
  - `ce 0d 0a` (`~'1'\r\n`)
  - `21 41 41 21 0d 0a` (`"!AA!\r\n"`)
  - `b1 0d 0a` (`~'N'\r\n` — no history, EOF) **OR** `a6 0d 0a` (`~'Y'\r\n`) followed by a **bitwise-inverted (`byte ^ 0xFF`)** Tcl command/audit log through EOF.

### Verified Public `.mdl` Corpus (`9/9` = `0 B` Remainder, `100.0000%` Volume Conservation)
| Sample | Version | Header Ints | Blocks | Remainder | Volume / BBox | Audit Footer |
| :--- | :---: | :--- | ---: | ---: | ---: | :---: |
| `comstockv3.mdl` | 4.0 | `(2, 6, 8, 8, 8)` | 3,329 | **0 B** | **100.0000%** | 35,392 chars |
| `bold_head_25.mdl` | 4.0 | `(2, 7, 10, 9, 10)` | 368,157 | **0 B** | **100.0000%** | `~'N'` (empty) |
| `mariposaeast.mdl` | 3.0 | `(8, 9)` | 42,448 | **0 B** | **100.0000%** | — |
| `oceana_pit.mdl` | 3.0 | `(6, 7)` | 45,525 | **0 B** | **100.0000%** | — |
| `oceana_pit_miningv2.mdl` | 3.0 | `(8, 8)` | 26,439 | **0 B** | **100.0000%** | — |
| `montana_mar07.mdl` | 3.0 | `(8, 8)` | 9,565 | **0 B** | **100.0000%** | — |
| `queen_hill_mar07.mdl` | 3.0 | `(9, 9)` | 349,839 | **0 B** | **100.0000%** | — |
| `severn_mar07.mdl` | 3.0 | `(7, 7)` | 26,828 | **0 B** | **100.0000%** | — |
| `EL352006_201802_07_AppendixA_hampshire2.mdl` | 3.0 | `(6, 8)` | 48,174 | **0 B** | **100.0000%** | — |
| **Total (9 models)** | **v3 & v4** | — | **920,304** | **0 B** | **100.0000%** | — |

---

## 4. Future Format Monitoring (`.sdm`)
- **GEOVIA Surpac `.sdm`:** Newer binary Surpac format announced in the [GEOVIA User Community](https://3dswym.3dexperience.3ds.com/post/geovia-user-community/sdm-a-format-for-the-future_a8NsLaURRgyFiv26JDkhbA).
- **Empirical archive scan (13.92M indexed public exploration archive records):** Found 4,992 `.sdm` files across NL GeoFiles (2,672), QC EXAMINE (1,666), SK GeoDS (355), and US OpenEI GDR (294) — **100% were geophysical MT/EM station `.sdm` files** (Quantec Titan-24 / UTEM `Ex-`/`Ey-`/`Reference_Site.sdm` and MT Spatial Data Modeling). Zero public GEOVIA Surpac `.sdm` files have been observed in government archives so far.
