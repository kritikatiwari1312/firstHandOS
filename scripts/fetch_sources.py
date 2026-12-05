"""Download the owner-approved source pack (DATA-SOURCES.md items 2-8) into data/sources.

Writes data/sources/MANIFEST.json with URL, retrieval time, byte size, SHA-256,
licence and attribution for every file. Re-running skips files whose checksum
is already recorded.
"""

from __future__ import annotations

import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "sources"
UA = "FirstHandOS-hackathon-prototype/0.3 (local research use)"

SOURCES = [
    {
        "id": "save-a-life-cymru",
        "file": "Save_a_Life_Cymru_-_Training_video.webm",
        "url": "https://upload.wikimedia.org/wikipedia/commons/3/3e/Save_a_Life_Cymru_-_Training_video.webm",
        "licence": "CC BY 3.0",
        "attribution": "Welsh Government / Llywodraeth Cymru, Save a Life Cymru - Training video, CC BY 3.0, via Wikimedia Commons.",
    },
    {
        "id": "synthea-fhir-r4",
        "file": "synthea_sample_data_fhir_latest.zip",
        "url": "https://synthetichealth.github.io/synthea-sample-data/downloads/latest/synthea_sample_data_fhir_latest.zip",
        "licence": "Synthea sample data: free of cost, privacy and security restrictions (official statement); generator Apache-2.0",
        "attribution": "Jason Walonoski et al., Synthea, JAMIA 25(3) 230-238, https://doi.org/10.1093/jamia/ocx079",
    },
    {
        "id": "bidmc01-signals",
        "file": "bidmc_01_Signals.csv",
        "url": "https://physionet.org/files/bidmc/1.0.0/bidmc_csv/bidmc_01_Signals.csv",
        "licence": "ODC-By 1.0",
        "attribution": "Contains information from the BIDMC PPG and Respiration Dataset (PhysioNet), ODC Attribution License. Pimentel MAF et al., IEEE TBME 64(8) 2017.",
    },
    {
        "id": "bidmc01-numerics",
        "file": "bidmc_01_Numerics.csv",
        "url": "https://physionet.org/files/bidmc/1.0.0/bidmc_csv/bidmc_01_Numerics.csv",
        "licence": "ODC-By 1.0",
        "attribution": "BIDMC PPG and Respiration Dataset (PhysioNet), ODC Attribution License.",
    },
    {
        "id": "bidmc01-fix",
        "file": "bidmc_01_Fix.txt",
        "url": "https://physionet.org/files/bidmc/1.0.0/bidmc_csv/bidmc_01_Fix.txt",
        "licence": "ODC-By 1.0",
        "attribution": "BIDMC PPG and Respiration Dataset (PhysioNet), ODC Attribution License.",
    },
    {
        "id": "ambulances-passing",
        "file": "ambulances_passing.ogg",
        "url": "https://upload.wikimedia.org/wikipedia/commons/f/f0/Het_voorbijrijden_van_twee_ambulances_met_sirenes_-_SoundCloud_-_Beeld_en_Geluid.ogg",
        "licence": "CC BY-SA 3.0",
        "attribution": "Het voorbijrijden van twee ambulances met sirenes, Beeld en Geluid / Geluid van Nederland, Wikimedia Commons, CC BY-SA 3.0.",
    },
    {
        "id": "whelen-siren",
        "file": "Whelen.ogg",
        "url": "https://upload.wikimedia.org/wikipedia/commons/b/b2/Whelen.ogg",
        "licence": "CC0 1.0",
        "attribution": "Heggyhomolit, Whelen emergency siren tones, Wikimedia Commons, CC0.",
    },
    {
        "id": "vital-signs-monitor",
        "file": "Vital_signs_monitor_display.jpg",
        "url": "https://upload.wikimedia.org/wikipedia/commons/c/c0/Vital_signs_monitor_display.jpg",
        "licence": "Public domain (U.S. Navy work)",
        "attribution": "Petty Officer 1st Class James Stenberg, Vital signs monitor display, U.S. Navy, public domain, via Wikimedia Commons.",
    },
    {
        "id": "ambulance-interior",
        "file": "Ambulance-interior.jpg",
        "url": "https://upload.wikimedia.org/wikipedia/commons/b/b9/Ambulance-interior.jpg",
        "licence": "Public domain dedication",
        "attribution": "Ypy31, Ambulance-interior.jpg, public domain, via Wikimedia Commons.",
    },
]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    manifest_path = OUT / "MANIFEST.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
    failures = 0
    with httpx.Client(headers={"User-Agent": UA}, follow_redirects=True, timeout=120) as client:
        for source in SOURCES:
            target = OUT / source["file"]
            known = manifest.get(source["id"])
            if known and target.exists() and sha256(target) == known.get("sha256"):
                print("ok (cached)", source["file"])
                continue
            for attempt in range(4):
                try:
                    partial = target.with_suffix(target.suffix + ".part")
                    with client.stream("GET", source["url"]) as response:
                        response.raise_for_status()
                        with partial.open("wb") as handle:
                            for chunk in response.iter_bytes(1 << 16):
                                handle.write(chunk)
                    partial.replace(target)
                    break
                except Exception as exc:  # noqa: BLE001
                    print("retry", source["file"], attempt, exc)
                    time.sleep(5 * (attempt + 1))
            else:
                failures += 1
                continue
            manifest[source["id"]] = {
                **source,
                "retrieved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "bytes": target.stat().st_size,
                "sha256": sha256(target),
            }
            manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
            print("downloaded", source["file"], target.stat().st_size)
            time.sleep(1)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
