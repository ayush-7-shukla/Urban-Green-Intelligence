#!/usr/bin/env python3
"""
Road density per zone from OpenStreetMap  ->  data/roads.csv

    pip install osmnx geopandas
    python gee/osm_roads.py

Needs data/zones.geojson (made by gee_export.py). Counts motorway/trunk/primary/secondary/tertiary/
unclassified/residential/living_street roads (and their *_link ramps); footpaths, tracks and service
lanes are left out. Density = road length (km) inside the zone / zone area (km2).

NOTE: this is ONE current OpenStreetMap snapshot, applied to every year (roads change slowly, and
historical OSM extracts are heavy). Say so in your report.
"""
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
ROAD_TYPES = {"motorway", "trunk", "primary", "secondary", "tertiary", "unclassified", "residential",
              "living_street", "motorway_link", "trunk_link", "primary_link", "secondary_link", "tertiary_link"}


def density_from_roads(roads, zones):
    """roads, zones: GeoDataFrames in ANY crs. Returns DataFrame[zone_code, road_density_km_km2]."""
    import geopandas as gpd  # noqa: F401
    utm = zones.estimate_utm_crs()                       # metres, so lengths/areas are real
    z = zones[["zone_code", "geometry"]].to_crs(utm)
    r = roads[["geometry"]].to_crs(utm)
    cut = r.overlay(z, how="intersection", keep_geom_type=True)
    km = cut.groupby("zone_code").geometry.apply(lambda g: g.length.sum() / 1000.0)
    area_km2 = z.set_index("zone_code").geometry.area / 1e6
    out = (km.reindex(area_km2.index).fillna(0.0) / area_km2).rename("road_density_km_km2")
    return out.reset_index().round(4)


def main():
    try:
        import geopandas as gpd
        import osmnx as ox
    except ImportError:
        sys.exit("Install the extras first:  pip install osmnx geopandas")
    from shapely.geometry import box

    zones = gpd.read_file(DATA_DIR / "zones.geojson")
    zones = zones.set_crs(4326) if zones.crs is None else zones.to_crs(4326)
    poly = box(*zones.total_bounds)
    print(f"Downloading OpenStreetMap roads for {len(zones)} zones (can take a few minutes)...")
    feats = ox.features_from_polygon(poly, tags={"highway": True})
    feats = feats[feats.geometry.type.isin(["LineString", "MultiLineString"])]
    hw = feats["highway"].apply(lambda v: v[0] if isinstance(v, list) and v else v)
    roads = feats[hw.isin(ROAD_TYPES)].reset_index(drop=True)
    print(f"  {len(roads)} road segments kept")
    out = density_from_roads(roads, zones)
    out.to_csv(DATA_DIR / "roads.csv", index=False)
    print(f"Saved {DATA_DIR / 'roads.csv'}  (mean {out.road_density_km_km2.mean():.2f} km/km2, "
          f"max {out.road_density_km_km2.max():.2f})")


if __name__ == "__main__":
    main()
