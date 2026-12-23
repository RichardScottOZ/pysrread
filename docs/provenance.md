# Sample Provenance & External References

All Surpac sample files used during clean-room format analysis are **publicly archived statutory exploration reports** retrieved via HTTP-206 Range extraction from government geological surveys:

- **BC Geological Survey (ARIS)** — `https://apps.nrs.gov.bc.ca/pub/aris/Report/`
- **Geological Survey of Queensland (GSQ Open Data)** — `https://geoscience.data.qld.gov.au/`
- **Mineral Resources Tasmania (MRT tasxplor)** — `https://www.mrt.tas.gov.au/mrtdoc/tasxplor/download/`
- **Newfoundland & Labrador Geological Survey (GeoFiles)** — `https://gis.geosurv.gov.nl.ca/geofilezip/`

Sample binaries are gitignored under `surpac_samples/` and reproducible with `python fetch_surpac_samples.py`.
No proprietary software, SDKs, or decompiled code were used.

## External Community Format References
- Binary `.dtm` / `.str` docs: [`gmchicot/ryan-tools`](https://github.com/gmchicot/ryan-tools) (`docs/SURPAC_BINARY_DTM_FORMAT.md`, `docs/SURPAC_BINARY_STR_FORMAT.md`)
- Newer `.sdm` format overview: [GEOVIA User Community — "SDM: A Format for the Future"](https://3dswym.3dexperience.3ds.com/post/geovia-user-community/sdm-a-format-for-the-future_a8NsLaURRgyFiv26JDkhbA)
