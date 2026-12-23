# pysrread

Clean-room, **read-only**, pure-Python readers for **GEOVIA Surpac** formats (`.str`, `.dtm`, `.mdl`), derived strictly from publicly archived government exploration reports.

Zero external dependencies for reading — sibling repo to [`pylfread`](https://github.com/RichardScottOZ/Leapfrog-Reverse-Engineering), [`pymmread`](https://github.com/RichardScottOZ/pymmread), and [`pygdb`](https://github.com/RichardScottOZ/pygdb).

> **Disclaimer:** Read-only open-format data preservation tool. No proprietary software, SDKs, or decompiled code were used.

## Supported Formats

| Format | Reader | Status | Notes |
| :--- | :--- | :--- | :--- |
| **`.str`** (ASCII string files) | `read_str()` | Working | Normalizes Surpac `(Y, X, Z)` → `(X, Y, Z)` with segments & descriptors |
| **`.dtm`** (ASCII triangulations) | `read_dtm()` | Working | Modern `OBJECT`/`TRISOLATION` (auto-pairs sibling `.str`) + legacy inline vertices |
| **`.mdl`** v3.0 (binary block model) | `read_mdl()` | Working | **5/5** public v3.0 samples (**491,079 blocks**) decode to **exact 0-byte EOF** |
| **`.mdl`** v4.0 (binary block model) | `read_mdl()` | Working (WIP) | Header, 35+ attrs, 4B/8B Morton codes & inverted `~byte` Tcl history footer decoded |
| **Binary `.dtm`/`.str`** | — | Roadmap | See [`gmchicot/ryan-tools`](https://github.com/gmchicot/ryan-tools) docs |
| **`.sdm`** | — | Roadmap | Newer GEOVIA format (not yet seen in indexed public archives) |

See [`FORMATS.md`](FORMATS.md) for the full byte-level specification and [`docs/provenance.md`](docs/provenance.md) for public sample sources.

## Quick Start

```bash
pip install -e ".[dev]"

# Fetch public Surpac .str/.dtm/.mdl samples (gitignored under surpac_samples/)
python fetch_surpac_samples.py

# Convert a triangulation to Wavefront .obj or a block model to .csv
python sr_convert.py surpac_samples/dtm/tas_06_5333_el20__oceana\ fault510.dtm -o out.obj
python sr_convert.py surpac_samples/mdl/tas_09_5869_rl05__severn_mar07.mdl -o severn.csv

# Run tests & linter
ruff check pysrread tests sr_convert.py fetch_surpac_samples.py
pytest -v
```

## License

MIT — see [`LICENSE`](LICENSE).
