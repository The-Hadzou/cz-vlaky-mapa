#!/usr/bin/env python3
"""Stáhne z OpenStreetMap (Overpass) linky, lanovky a stanice v ČR a uloží je
do kompaktního souboru data/static.js, který načítá index.html.

Spuštění:  python3 build_data.py      (trvá ~1–3 minuty)
"""
import gzip, json, os, sys, time, urllib.request, urllib.parse

OVERPASS = ["https://overpass.private.coffee/api/interpreter",
            "https://overpass.kumi.systems/api/interpreter",
            "https://overpass-api.de/api/interpreter"]
UA = "cz-rail-map/1.0 (personal map project)"
HERE = os.path.dirname(os.path.abspath(__file__))
AREA = 'area["ISO3166-1"="CZ"][admin_level=2]->.a;'


def overpass(q):
    import hashlib
    cdir = os.path.join(HERE, ".cache"); os.makedirs(cdir, exist_ok=True)
    cf = os.path.join(cdir, hashlib.sha1(q.encode()).hexdigest() + ".json")
    if os.path.exists(cf):
        return json.load(open(cf))
    res = _overpass(q)
    json.dump(res, open(cf, "w"))
    return res


def _overpass(q):
    q = q.replace("[out:json]", "[out:json][maxsize:1073741824]")
    data = urllib.parse.urlencode({"data": q}).encode()
    last = None
    for attempt in range(6):
        for url in OVERPASS:
            try:
                req = urllib.request.Request(url, data=data, headers={
                    "User-Agent": UA, "Accept-Encoding": "gzip"})
                with urllib.request.urlopen(req, timeout=600) as r:
                    raw = r.read()
                    gz = r.headers.get("Content-Encoding", "") == "gzip"
                print(f"    staženo {len(raw)/1e6:.1f} MB" + (" (gzip)" if gz else ""), flush=True)
                if gz:
                    raw = gzip.decompress(raw)
                return json.loads(raw)["elements"]
            except Exception as e:  # zkusit další server
                print(f"  {url}: {e}", flush=True)
                last = e
                time.sleep(20)
    raise last


def dp(pts, tol):
    """Douglas–Peucker zjednodušení (iterativní)."""
    if len(pts) < 3:
        return pts
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        s, e = stack.pop()
        ax, ay = pts[s]; bx, by = pts[e]
        dx, dy = bx - ax, by - ay
        L = dx * dx + dy * dy
        best, bi = -1, -1
        for i in range(s + 1, e):
            px, py = pts[i]
            if L == 0:
                d = (px - ax) ** 2 + (py - ay) ** 2
            else:
                t = max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / L))
                d = (px - ax - t * dx) ** 2 + (py - ay - t * dy) ** 2
            if d > best:
                best, bi = d, i
        if best > tol * tol:
            keep[bi] = True
            stack += [(s, bi), (bi, e)]
    return [p for p, k in zip(pts, keep) if k]


def enc(geom, tol=0.00006):
    pts = [(g["lon"], g["lat"]) for g in geom]
    pts = dp(pts, tol)
    return [[round(x, 5), round(y, 5)] for x, y in pts]


ROUTE_TAGS = ["ref", "name", "colour", "operator", "network", "from", "to",
              "service", "route"]


def main():
    print("Stahuji linky (train/tram/subway/funicular/light_rail)…", flush=True)
    # ČR rozdělená na části; mezinárodní linky se tím zároveň oříznou
    FULL = [(48.5, 12.05, 51.06, 18.87)]
    QUAD = [(48.5, 12.05, 49.8, 15.5), (49.8, 12.05, 51.06, 15.5),
            (48.5, 15.5, 49.8, 18.87), (49.8, 15.5, 51.06, 18.87)]
    rels, geom = {}, {}
    for rt, boxes in [("tram", FULL), ("subway|funicular|light_rail|monorail", FULL), ("train", QUAD)]:
        for b in boxes:
            BBOX = "(%s,%s,%s,%s)" % b
            print(f"  route={rt} {BBOX}…", flush=True)
            el = overpass('[out:json][timeout:500];' + AREA +
                          f'rel(area.a)[type=route][route~"^({rt})$"]->.r;.r out body;'
                          f'way(r.r:"")' + BBOX + '->.w1;way(r.r:"forward")' + BBOX + '->.w2;'
                          f'way(r.r:"backward")' + BBOX + '->.w3;(.w1;.w2;.w3;);out geom qt;')
            for e in el:
                if e["type"] == "relation":
                    rels[e["id"]] = e
                elif e["type"] == "way" and "geometry" in e and e["id"] not in geom:
                    geom[e["id"]] = [{"lon": round(g["lon"], 6), "lat": round(g["lat"], 6)} for g in e["geometry"]]
            del el
            print(f"    celkem {len(rels)} relací, {len(geom)} úseků", flush=True)
    rels = list(rels.values())
    ways = {}   # way id -> index
    wlist = []
    routes = []
    for r in rels:
        t = r.get("tags", {})
        idx = []
        for m in r.get("members", []):
            if m["type"] != "way" or m["ref"] not in geom:
                continue
            wid = m["ref"]
            if wid not in ways:
                ways[wid] = len(wlist)
                wlist.append(enc(geom[wid]))
            idx.append(ways[wid])
        if not idx:
            continue
        routes.append({"id": r["id"], "w": sorted(set(idx)),
                       **{k: t[k] for k in ROUTE_TAGS if k in t}})
    print(f"  {len(routes)} linek, {len(wlist)} unikátních úseků", flush=True)

    print("Stahuji lanovky (aerialway)…", flush=True)
    aw = overpass('[out:json][timeout:300];' + AREA +
                  'way(area.a)[aerialway~"^(cable_car|gondola|chair_lift|mixed_lift|drag_lift|t-bar|j-bar|platter|rope_tow|magic_carpet|zip_line|goods)$"];out geom tags;')
    aerial = []
    for w in aw:
        t = w.get("tags", {})
        aerial.append({"id": w["id"], "g": enc(w["geometry"], 0.00002),
                       **{k: t[k] for k in ("aerialway", "name", "operator", "aerialway:occupancy",
                                            "aerialway:capacity", "aerialway:duration", "ref") if k in t}})
    print(f"  {len(aerial)} lanovek/vleků", flush=True)

    print("Stahuji stanice a zastávky…", flush=True)
    st = overpass('[out:json][timeout:300];' + AREA +
                  '(node(area.a)[railway~"^(station|halt)$"];'
                  'node(area.a)[station=subway];node(area.a)[station=funicular];'
                  'node(area.a)[aerialway=station];);out tags;')
    stations = []
    for n in st:
        t = n.get("tags", {})
        if "lat" not in n:
            continue
        kind = ("metro" if t.get("station") == "subway" else
                "funicular" if t.get("station") == "funicular" else
                "aerial" if t.get("aerialway") == "station" else
                t.get("railway", "station"))
        stations.append([round(n["lon"], 5), round(n["lat"], 5), t.get("name", ""), kind,
                         t.get("railway:ref", "") or t.get("ref", ""), n["id"]])
    print(f"  {len(stations)} stanic", flush=True)

    os.makedirs(os.path.join(HERE, "data"), exist_ok=True)
    out = os.path.join(HERE, "data", "static.js")
    with open(out, "w", encoding="utf-8") as f:
        f.write("window.STATIC_DATA=")
        json.dump({"ways": wlist, "routes": routes, "aerial": aerial,
                   "stations": stations}, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";")
    print(f"Hotovo: {out} ({os.path.getsize(out)/1e6:.1f} MB)")


if __name__ == "__main__":
    sys.exit(main())
