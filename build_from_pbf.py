#!/usr/bin/env python3
"""Sestaví data/static.js z exportu OpenStreetMap (Geofabrik .osm.pbf) – nezávisle na Overpass.

Potřebuje osmium-tool (sudo dnf install osmium-tool).
Spuštění:  python3 build_from_pbf.py [osm/czech-republic-latest.osm.pbf]
"""
import json, os, re, subprocess, sys
from build_data import enc, dp, ROUTE_TAGS   # stejné zjednodušení i formát jako build_data.py

HERE = os.path.dirname(os.path.abspath(__file__))
Q = 100000   # souřadnice jako celá čísla s přesností 1e-5° (~1 m)


def delta(coords):
    """[[lon, lat], ...] → plochý seznam celých čísel: první bod, pak jen rozdíly (lépe se komprimuje)."""
    out, px, py = [], 0, 0
    for x, y in coords:
        ix, iy = round(x * Q), round(y * Q)
        if out and ix == px and iy == py:
            continue
        out += [ix - px, iy - py]
        px, py = ix, iy
    return out


def delta_idx(idx):
    """seřazené indexy → rozdíly mezi sousedy"""
    out, prev = [], 0
    for i in idx:
        out.append(i - prev)
        prev = i
    return out
SRC = next((a for a in sys.argv[1:] if not a.startswith("--")), None) or os.path.join(HERE, "osm", "czech-republic-latest.osm.pbf")
TMP = os.path.join(HERE, "osm")
RAIL = os.path.join(TMP, "rail.osm.pbf")
FEAT = os.path.join(TMP, "rail.geojsonseq")
RELS = os.path.join(TMP, "rail-rels.opl")

ROUTES = {"train", "tram", "subway", "funicular", "light_rail", "monorail"}
AERIAL = {"cable_car", "gondola", "chair_lift", "mixed_lift", "drag_lift", "t-bar", "j-bar", "platter",
          "rope_tow", "magic_carpet", "zip_line", "goods"}


def run(*args):
    print("  $ " + " ".join(args), flush=True)
    subprocess.run(args, check=True)


def opl_unescape(s):
    return re.sub(r"%([0-9a-fA-F]+)%", lambda m: chr(int(m.group(1), 16)), s)


def parse_opl_relation(line):
    tags, members, rid = {}, [], None
    for tok in line.rstrip("\n").split(" "):
        if not tok:
            continue
        k, v = tok[0], tok[1:]
        if k == "r":
            rid = int(v)
        elif k == "T" and v:
            for kv in v.split(","):
                if "=" in kv:
                    a, b = kv.split("=", 1)
                    tags[opl_unescape(a)] = opl_unescape(b)
        elif k == "M" and v:
            for m in v.split(","):
                ref, _, role = m.partition("@")
                members.append((ref[0], int(ref[1:]), opl_unescape(role)))
    return rid, tags, members


def main():
    if not os.path.exists(SRC):
        sys.exit(f"Chybí {SRC} – stáhněte https://download.geofabrik.de/europe/czech-republic-latest.osm.pbf")
    print("1/3 Filtruji železniční objekty…", flush=True)
    run("osmium", "tags-filter", "--overwrite", "-o", RAIL, SRC,
        "r/route=" + ",".join(sorted(ROUTES)),
        "w/aerialway=" + ",".join(sorted(AERIAL)),
        "n/railway=station,halt", "n/station=subway,funicular", "n/aerialway=station")
    print("2/3 Exportuji geometrie a relace…", flush=True)
    run("osmium", "export", "--overwrite", "-f", "geojsonseq", "--geometry-types=point,linestring",
        "-a", "type,id", "-o", FEAT, RAIL)
    run("osmium", "cat", "--overwrite", "-t", "relation", "-f", "opl", "-o", RELS, RAIL)

    print("3/3 Sestavuji data/static.js…", flush=True)
    ways, aerial, stations = {}, [], []
    with open(FEAT, encoding="utf-8") as f:
        for line in f:
            line = line.lstrip("\x1e").strip()
            if not line:
                continue
            ft = json.loads(line)
            p, g = ft["properties"], ft["geometry"]
            typ, oid = p.pop("@type"), p.pop("@id")
            if typ == "way" and g["type"] == "LineString":
                geom = [{"lon": x, "lat": y} for x, y in g["coordinates"]]
                if p.get("aerialway") in AERIAL:
                    aerial.append({"id": oid, "g": delta(enc(geom, 0.00002)),
                                   **{k: p[k] for k in ("aerialway", "name", "operator", "aerialway:occupancy",
                                                        "aerialway:capacity", "aerialway:duration", "ref") if k in p}})
                else:
                    ways[oid] = geom
            elif typ == "node" and g["type"] == "Point":
                kind = ("metro" if p.get("station") == "subway" else
                        "funicular" if p.get("station") == "funicular" else
                        "aerial" if p.get("aerialway") == "station" else
                        p.get("railway") if p.get("railway") in ("station", "halt") else None)
                if kind:
                    lon, lat = g["coordinates"]
                    stations.append([round(lon * Q), round(lat * Q), p.get("name", ""), kind,
                                     p.get("railway:ref", "") or p.get("ref", ""), oid])

    widx, wlist, routes = {}, [], []
    with open(RELS, encoding="utf-8") as f:
        for line in f:
            rid, t, members = parse_opl_relation(line)
            if t.get("type") != "route" or t.get("route") not in ROUTES:
                continue
            idx = []
            for mt, ref, role in members:
                if mt != "w" or role not in ("", "forward", "backward", "main") or ref not in ways:
                    continue
                if ref not in widx:
                    widx[ref] = len(wlist)
                    wlist.append(delta(enc(ways[ref])))
                idx.append(widx[ref])
            if idx:
                routes.append({"id": rid, "w": delta_idx(sorted(set(idx))), **{k: t[k] for k in ROUTE_TAGS if k in t}})

    os.makedirs(os.path.join(HERE, "data"), exist_ok=True)
    out = os.path.join(HERE, "data", "static.js")
    with open(out, "w", encoding="utf-8") as f:
        f.write("window.STATIC_DATA=")
        json.dump({"v": 2, "q": Q, "ways": wlist, "routes": routes, "aerial": aerial, "stations": stations},
                  f, ensure_ascii=False, separators=(",", ":"))
        f.write(";")
    from collections import Counter
    print(f"  linky: {len(routes)} {dict(Counter(r.get('route') for r in routes))}")
    print(f"  úseky tras: {len(wlist)}, lanovky/vleky: {len(aerial)}, stanice: {len(stations)}")
    print(f"Hotovo: {out} ({os.path.getsize(out)/1e6:.1f} MB)")


if __name__ == "__main__":
    main()


# ---------------------------------------------------------------------------
# Detailní vrstvy (všechny koleje, nástupiště, zastávky) jako dlaždice pro mapu
# ---------------------------------------------------------------------------
TILE = 0.2   # velikost dlaždice ve stupních
INFRA = os.path.join(TMP, "infra.osm.pbf")
INFRA_FEAT = os.path.join(TMP, "infra.geojsonseq")
TRACK_RW = ("rail,light_rail,subway,tram,narrow_gauge,funicular,monorail,miniature,preserved,"
            "disused,abandoned,razed,dismantled,construction,proposed")
KEEP = {"railway", "usage", "service", "name", "ref", "operator", "owner", "ownership", "access", "gauge",
        "electrified", "voltage", "frequency", "maxspeed", "tracks", "railway:track_ref", "railway:etcs",
        "railway:atp", "bridge", "bridge:name", "bridge:structure", "tunnel", "tunnel:name", "embankment", "cutting", "description", "note", "disused",
        "railway:preserved", "industrial", "construction", "proposed", "disused:railway", "abandoned:railway",
        "public_transport", "tram", "subway", "funicular", "station", "aerialway",
        "railway:platform:ref", "local_ref", "route_ref", "wheelchair", "shelter", "bench", "height", "layer"}
MODES = ("train", "tram", "subway", "light_rail", "funicular")


def is_platform_like(p):
    if p.get("railway") in ("platform", "tram_stop", "stop", "subway_entrance", "halt", "station"):
        return True
    if p.get("aerialway") == "station":
        return True
    if p.get("public_transport") in ("platform", "stop_position") and any(p.get(m) == "yes" for m in MODES):
        return True
    return False


def build_tiles():
    print("Dlaždice: filtruji koleje a nástupiště…", flush=True)
    run("osmium", "tags-filter", "--overwrite", "-o", INFRA, SRC,
        "w/railway=" + TRACK_RW, "nwr/railway=platform,tram_stop,stop,subway_entrance,halt,station",
        "nwr/public_transport=platform,stop_position", "n/aerialway=station")
    run("osmium", "export", "--overwrite", "-f", "geojsonseq", "--geometry-types=point,linestring,polygon",
        "-a", "type,id", "-o", INFRA_FEAT, INFRA)
    tiles = {}
    seen = set()
    nt = npf = 0
    with open(INFRA_FEAT, encoding="utf-8") as f:
        for line in f:
            line = line.lstrip("\x1e").strip()
            if not line:
                continue
            ft = json.loads(line)
            p, g = ft["properties"], ft["geometry"]
            typ, oid = p.pop("@type"), p.pop("@id")
            tags = {k: v for k, v in p.items() if k in KEEP}
            gt = g["type"]
            if gt == "LineString" and p.get("railway") in TRACK_RW.split(","):
                kind, coords = "t", [[round(x, 6), round(y, 6)] for x, y in
                                     dp([(x, y) for x, y in g["coordinates"]], 0.000008)]
                nt += 1
            elif is_platform_like(p):
                if gt != "Point" and not (p.get("railway") == "platform" or p.get("public_transport") == "platform"):
                    continue
                if gt == "Point":
                    kind, coords = "n", [round(g["coordinates"][0], 6), round(g["coordinates"][1], 6)]
                elif gt == "LineString":
                    kind, coords = "pl", [[round(x, 6), round(y, 6)] for x, y in g["coordinates"]]
                elif gt == "MultiPolygon":
                    kind, coords = "pa", [[[round(x, 6), round(y, 6)] for x, y in ring[0]] for ring in g["coordinates"]]
                else:
                    continue
                npf += 1
            else:
                continue
            key = (typ, oid, kind)
            if key in seen:
                continue
            seen.add(key)
            pts = ([coords] if kind == "n" else coords if kind != "pa" else [q for r in coords for q in r])
            xs = [q[0] for q in pts]; ys = [q[1] for q in pts]
            g2 = ([round(coords[0] * Q), round(coords[1] * Q)] if kind == "n" else
                  [delta(r) for r in coords] if kind == "pa" else delta(coords))
            feat = {"i": oid, "o": typ[0], "k": kind, "t": tags, "g": g2}
            for tx in range(int(min(xs) // TILE), int(max(xs) // TILE) + 1):
                for ty in range(int(min(ys) // TILE), int(max(ys) // TILE) + 1):
                    tiles.setdefault((tx, ty), []).append(feat)
    tdir = os.path.join(HERE, "data", "tiles")
    os.makedirs(tdir, exist_ok=True)
    for fn in os.listdir(tdir):
        os.remove(os.path.join(tdir, fn))
    total = 0
    for (tx, ty), feats in tiles.items():
        name = f"{tx}_{ty}"
        path = os.path.join(tdir, name + ".js")
        with open(path, "w", encoding="utf-8") as f:
            f.write(f'window.__tile("{name}",')
            json.dump(feats, f, ensure_ascii=False, separators=(",", ":"))
            f.write(");")
        total += os.path.getsize(path)
    with open(os.path.join(HERE, "data", "tiles.js"), "w") as f:
        f.write("window.TILE_INDEX=")
        json.dump({"v": 2, "q": Q, "size": TILE, "tiles": sorted(f"{a}_{b}" for a, b in tiles)}, f)
        f.write(";")
    print(f"  koleje: {nt}, nástupiště/zastávky: {npf}, dlaždic: {len(tiles)}, celkem {total/1e6:.1f} MB")


if __name__ == "__main__" and "--no-tiles" not in sys.argv:
    build_tiles()
