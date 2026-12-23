# Sample Provenance & External References

All Surpac sample files used during clean-room format analysis are **publicly archived statutory exploration reports** retrieved via HTTP-206 Range extraction from government geological surveys:

- **Mineral Resources Tasmania (`tasxplor`, 2006–2022)** — `https://www.mrt.tas.gov.au/mrtdoc/tasxplor/download/`
  - `06_5256` (Comstock v4.0 4-byte `.mdl` + `.dtm`/`.str`), `06_5333` (Mariposa / Oceana v3.0 `.mdl` + `.dtm`/`.str`), `09_5869` (Severn / Queen Hill / Montana v3.0 `.mdl` + `.dtm`/`.str`), `09_5983` (Bold Head v4.0 8-byte anisotropic `.mdl` + `.dtm`/`.str`), `10_6173` (Dolphin `.dtm`), `12_6457` (Kara No. 2 `.dtm`/`.str`), `15_7341` (Bold Head `.dtm`/`.str`), `18_7898` (Hampshire v3.0 `.mdl` + `.dtm`), `22_8561` (Oceana 2022 `.dtm`/`.str`).
- **Newfoundland & Labrador Geological Survey (GeoFiles)** — `https://gis.geosurv.gov.nl.ca/geofilezip/NF/012A/012A1478.zip` (Daniels Pond multi-trisolation `.dtm`/`.str`).
- **Geological Survey of Queensland (GSQ Open Data)** — `https://geoscience.data.qld.gov.au/`
- **Geological Survey of Western Australia (WAMEX)** — `https://geodocsget.dmirs.wa.gov.au/`
- **BC Geological Survey (ARIS)** — `https://apps.nrs.gov.bc.ca/pub/aris/Report/`

Sample binaries are gitignored under `surpac_samples/` and reproducible with `python fetch_surpac_samples.py`.
No proprietary software, SDKs, or decompiled code were used.

## External Community Format References
- Binary `.dtm` / `.str` docs: [`gmchicot/ryan-tools`](https://github.com/gmchicot/ryan-tools) (`docs/SURPAC_BINARY_DTM_FORMAT.md`, `docs/SURPAC_BINARY_STR_FORMAT.md`)
- Newer `.sdm` format overview: [GEOVIA User Community — "SDM: A Format for the Future"](https://3dswym.3dexperience.3ds.com/post/geovia-user-community/sdm-a-format-for-the-future_a8NsLaURRgyFiv26JDkhbA)
