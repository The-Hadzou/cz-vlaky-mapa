#!/bin/sh
# Stáhne čerstvý export OSM pro ČR (≈950 MB) a přestaví data mapy.
cd "$(dirname "$0")" && mkdir -p osm
curl -L --retry 5 -o osm/czech-republic-latest.osm.pbf https://download.geofabrik.de/europe/czech-republic-latest.osm.pbf
python3 build_from_pbf.py
