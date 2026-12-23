#!/usr/bin/env python3
"""Quick structural byte-triage of cached Surpac .str, .dtm, and .mdl samples."""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(__file__).resolve().parent / "surpac_samples"


def main() -> None:
    for ext in ("str", "dtm", "mdl"):
        files = sorted((ROOT / ext).glob("*")) if (ROOT / ext).exists() else []
        print(f"\n================ {ext.upper()} ({len(files)} files) ================")
        for p in files:
            data = p.read_bytes()
            head = data[:128]
            if ext in ("str", "dtm"):
                txt = data.decode("latin-1", "replace").splitlines()
                print(f"\n--- {p.name} ({len(data):,} B, {len(txt)} lines) ---")
                for ln in txt[:18]:
                    print(" ", ln[:110])
                if len(txt) > 18:
                    print("  ...")
                    for ln in txt[-4:]:
                        print(" ", ln[:110])
            else:
                ascii_run = "".join(chr(b) if 32 <= b < 127 else "." for b in head)
                print(f"  {p.name:48s} | {len(data):>11,d} B | {head[:16].hex(' ')} | {ascii_run[:56]}")


if __name__ == "__main__":
    main()
