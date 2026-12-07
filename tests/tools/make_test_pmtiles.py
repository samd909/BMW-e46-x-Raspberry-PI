"""Maakt een kleine NEP-kaart (PMTiles, Protomaps-schema) rond de demo-rit, om de kaartpagina te testen.

Geen echte kaartdata: alleen een rondje wegen, een vijver en wat gebouwen.
Gebruik: python tests/tools/make_test_pmtiles.py <map>/nl.pmtiles   (vereist: pip install pmtiles mapbox-vector-tile)
"""
import gzip
import math
import sys

import mapbox_vector_tile
from pmtiles.tile import Compression, TileType, zxy_to_tileid
from pmtiles.writer import write

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[2]))
from bmw.nav.gps import DEMO_LOOP  # noqa: E402

Z, EXT = 14, 4096


def tile_xy(lat, lon):
    n = 2 ** Z
    x = (lon + 180) / 360 * n
    y = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n
    return x, y


def build(path):
    pts = [tile_xy(*p) for p in DEMO_LOOP + [DEMO_LOOP[0]]]
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    x0, x1, y0, y1 = int(min(xs)) - 1, int(max(xs)) + 1, int(min(ys)) - 1, int(max(ys)) + 1

    def local(p, tx, ty):
        return [round((p[0] - tx) * EXT), round((p[1] - ty) * EXT)]

    tiles = {}
    for tx in range(x0, x1 + 1):
        for ty in range(y0, y1 + 1):
            ring = [[0, 0], [EXT, 0], [EXT, EXT], [0, EXT], [0, 0]]
            loop = [local(p, tx, ty) for p in pts]
            layers = [
                {"name": "earth", "features": [{"geometry": {"type": "Polygon", "coordinates": [ring]}, "properties": {}}]},
                {"name": "water", "features": [{"geometry": {"type": "Polygon", "coordinates": [
                    [[600, 600], [1800, 600], [1800, 1400], [600, 1400], [600, 600]]]}, "properties": {}}]},
                {"name": "buildings", "features": [{"geometry": {"type": "Polygon", "coordinates": [
                    [[2400, 2400], [2800, 2400], [2800, 2800], [2400, 2800], [2400, 2400]]]}, "properties": {}}]},
                {"name": "roads", "features": [
                    {"geometry": {"type": "LineString", "coordinates": loop},
                     "properties": {"kind": "major_road", "name": "Testlaan"}},
                    {"geometry": {"type": "LineString", "coordinates": [[0, 2048], [EXT, 2048]]},
                     "properties": {"kind": "minor_road", "name": "Teststraat"}},
                    {"geometry": {"type": "LineString", "coordinates": [[3000, 0], [3000, EXT]]},
                     "properties": {"kind": "highway", "name": "A-test"}},
                ]},
                {"name": "places", "features": [{"geometry": {"type": "Point", "coordinates": [2048, 1000]},
                                                  "properties": {"kind": "locality", "name": "Testdorp"}}]},
            ]
            tiles[zxy_to_tileid(Z, tx, ty)] = gzip.compress(mapbox_vector_tile.encode(layers, default_options={"extents": EXT}))
    lons = [DEMO_LOOP[i][1] for i in range(len(DEMO_LOOP))]
    lats = [DEMO_LOOP[i][0] for i in range(len(DEMO_LOOP))]
    with write(path) as w:
        for tid in sorted(tiles):
            w.write_tile(tid, tiles[tid])
        w.finalize({
            "tile_type": TileType.MVT, "tile_compression": Compression.GZIP,
            "min_zoom": Z, "max_zoom": Z,
            "min_lon_e7": int(min(lons) * 1e7), "min_lat_e7": int(min(lats) * 1e7),
            "max_lon_e7": int(max(lons) * 1e7), "max_lat_e7": int(max(lats) * 1e7),
            "center_zoom": Z, "center_lon_e7": int(sum(lons) / len(lons) * 1e7),
            "center_lat_e7": int(sum(lats) / len(lats) * 1e7),
        }, {"name": "bmw-testkaart"})
    print(f"{len(tiles)} tegels -> {path}")


if __name__ == "__main__":
    build(sys.argv[1])
