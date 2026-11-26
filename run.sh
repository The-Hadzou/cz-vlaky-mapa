#!/bin/sh
# Spustí lokální server a otevře mapu v prohlížeči.
cd "$(dirname "$0")"
PORT=${PORT:-8765}
if [ ! -f data/static.js ] || [ ! -f data/tiles.js ]; then
  echo "Chybí data – sestavte je:  python3 build_from_pbf.py   (potřebuje osm/czech-republic-latest.osm.pbf a osmium-tool)"
  exit 1
fi
( sleep 1; xdg-open "http://localhost:$PORT/" >/dev/null 2>&1 ) &
exec python3 -m http.server "$PORT" --bind 127.0.0.1
