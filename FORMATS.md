# GEOVIA Surpac Format Notes (`FORMATS.md`)

Clean-room structural specification derived from publicly archived government exploration reports (TAS MRT `tasxplor` 2006–2015).

## 1. ASCII String Files (`.str`)
- Line 1: `name, date, purpose, styles`
- Line 2: axis/control record (`0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0`)
- Data rows: **`string_id, Y (Northing), X (Easting), Z (Elevation), D1, D2, ...`**
  - Note: Surpac stores **Northing before Easting**; `pysrread.read_str()` normalizes returned points to `(x_easting, y_northing, z_elevation)`.
- Segment break: `0, 0.000, 0.000, 0.000,`
- End of file: `0, 0.000, 0.000, 0.000, END`

## 2. ASCII DTM / Wireframe Files (`.dtm`)
- Line 1: `<str_filename>,<params>;algorithm=...;fields=...`
- Two observed variants:
  - **Modern (`OBJECT` / `TRISOLATION`):** Line 2 is `0, 0.000, 0.000, 0.000, END`, followed by `OBJECT, <id>,`, `TRISOLATION, <id>, k=v,...`, and triangle rows `tri_id, v1, v2, v3, n1, n2, n3,` (1-based vertex indices into the sibling `.str` file).
  - **Legacy inline-vertex:** Vertices appear inline before triangle rows.
- *External reference for binary `.dtm`/`.str` variants:* [`gmchicot/ryan-tools`](https://github.com/gmchicot/ryan-tools) (`docs/SURPAC_BINARY_DTM_FORMAT.md`, `docs/SURPAC_BINARY_STR_FORMAT.md`).

## 3. Binary Octree Block Model (`.mdl` — Version 3.0 & 4.0)
All multi-byte numeric fields are **big-endian (`>`)** IEEE-754.

### Header
| Offset / Order | Version 3.0 | Version 4.0 |
| :--- | :--- | :--- |
| Magic | `### Block Model ###\n` | `### Block Model ###\n` |
| Version | `Version 3.0\n` | `Version 4.0\n` |
| Pad | `0x00` (1 B) | `0x00` (1 B) |
| Model Name | NUL-terminated ASCII | NUL-terminated ASCII |
| Description | NUL-terminated ASCII | NUL-terminated ASCII |
| Header Ints | `2 × uint32` (`u0, max_depth`) | `5 × uint32` (`mode, sub_flag, dx_depth, dy_depth, dz_depth`) |
| Origin & Extents | `6 × float64` (`x0, y0, z0, ext_x, ext_y, ext_z`) | `9 × float64` (`x0, y0, z0, ext_x, ext_y, ext_z, user_x, user_y, user_z`) |
| Attribute Count | `1 × uint32` | `2 × uint32` (`0, n_attrs`) |

### Attribute Table (`n_attrs` entries)
Each attribute begins with: `name` (cstr), `flags` (`uint32`), `decimals` (`uint32`).
- If **`flags == 1` (calculated expression):** followed directly by `formula` (cstr); **no stored value** in block records.
- Otherwise: `type_code` (`uint32`), default value, `description` (cstr):
  - `0x01`: `int32` (4 B)
  - `0x02`: `float64` (8 B)
  - `0x03`: `string` (default is cstr; block records use interned string IDs)
  - `0x12`: `float32` (4 B)

### Octree Block Records
- **Morton code:** `uint32` (v3.0 & v4.0 with `max_depth <= 9`; preceded by a 4-byte `0x00000000` pad in v4.0) or `uint64` (v4.0 with `max_depth > 9`).
  - Low nibble (`code & 0x0F`): octree depth `d`
  - Bits above nibble: `d` 3-bit octant indices `(ox, oy, oz)`
- **Stored attribute values** in header order (skipping calculated attributes).
- **Interned strings (`type_code == 0x03`):**
  - `sid >= 0xFFFF0000`: inline definition `cstr`, assigned ID `0x100000000 - sid`
  - `sid < 0xFFFF0000`: lookup into string table by `sid`

### Version 4.0 History Footer
Some v4.0 files (e.g., `comstockv3.mdl`) append a **bitwise-inverted (`byte ^ 0xFF`)** Tcl audit/history block containing the Surpac version string, timestamp, user, and command log.

### Verified Corpus (`5/5` v3.0 = `0` leftover bytes)
| Sample | Version | Blocks | Remainder |
| :--- | :--- | ---: | ---: |
| `mariposaeast.mdl` | 3.0 | 42,448 | **0 B** |
| `oceana_pit.mdl` | 3.0 | 45,525 | **0 B** |
| `oceana_pit_miningv2.mdl` | 3.0 | 26,439 | **0 B** |
| `queen_hill_mar07.mdl` | 3.0 | 349,839 | **0 B** |
| `severn_mar07.mdl` | 3.0 | 26,828 | **0 B** |
| **Total v3.0** | — | **491,079** | **0 B** |

## Future Format Notes
- **GEOVIA Surpac `.sdm`:** Newer binary Surpac format referenced in the [GEOVIA User Community](https://3dswym.3dexperience.3ds.com/post/geovia-user-community/sdm-a-format-for-the-future_a8NsLaURRgyFiv26JDkhbA); not yet observed in our indexed public archive corpus.
