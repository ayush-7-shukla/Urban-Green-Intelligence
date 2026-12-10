# Geometry export and local acceptance report

{
  "status": "PASS",
  "local_validation": {
    "status": "PASS",
    "study_regions": {
      "features": 6,
      "geometry_types": {
        "Polygon": 6
      },
      "null_geometry_count": 0,
      "empty_geometry_count": 0,
      "invalid_ring_count": 0,
      "self_intersecting_ring_count": 0,
      "unique_grid_ids": null,
      "region_names": [
        "Clement Town",
        "Clock Tower",
        "FRI",
        "ISBT",
        "Rajpur",
        "Rispana"
      ],
      "bbox_wgs84_lonlat": [
        77.98728340619839,
        30.256585497244316,
        78.0862737064229,
        30.379373089454226
      ]
    },
    "grid": {
      "features": 2400,
      "geometry_types": {
        "Polygon": 2400
      },
      "null_geometry_count": 0,
      "empty_geometry_count": 0,
      "invalid_ring_count": 0,
      "self_intersecting_ring_count": 0,
      "unique_grid_ids": 2400,
      "region_names": [
        "Clement Town",
        "Clock Tower",
        "FRI",
        "ISBT",
        "Rajpur",
        "Rispana"
      ],
      "bbox_wgs84_lonlat": [
        77.98692018822545,
        30.256134889805388,
        78.08584380035056,
        30.379108288863737
      ]
    },
    "region_grid_counts": {
      "FRI": 400,
      "Clock Tower": 400,
      "ISBT": 400,
      "Rajpur": 400,
      "Clement Town": 400,
      "Rispana": 400
    },
    "region_specific_files": {
      "FRI": {
        "features": 400,
        "grid_ids_match": true,
        "geometry_and_properties_match": true
      },
      "Clock Tower": {
        "features": 400,
        "grid_ids_match": true,
        "geometry_and_properties_match": true
      },
      "ISBT": {
        "features": 400,
        "grid_ids_match": true,
        "geometry_and_properties_match": true
      },
      "Rajpur": {
        "features": 400,
        "grid_ids_match": true,
        "geometry_and_properties_match": true
      },
      "Clement Town": {
        "features": 400,
        "grid_ids_match": true,
        "geometry_and_properties_match": true
      },
      "Rispana": {
        "features": 400,
        "grid_ids_match": true,
        "geometry_and_properties_match": true
      }
    },
    "catalog_grid_ids_match": true,
    "grid_region_assignments_match": true,
    "projected_crs": "EPSG:32644 (WGS84 to UTM zone 44N, WGS84 ellipsoid)",
    "projected_grid_area_m2": {
      "min": 9953.683715820312,
      "mean": 10000.173668924968,
      "max": 10055.063781738281,
      "total_full_cell_area": 24000416.805419922
    },
    "projected_region_area_m2_by_name": {
      "FRI": 4004673.90826416,
      "Clock Tower": 4005674.8735351562,
      "ISBT": 4004687.0537109375,
      "Rajpur": 4003689.4721679688,
      "Clement Town": 4004673.18939209,
      "Rispana": 4003679.9227905273
    },
    "projected_region_area_total_m2": 24027078.41986084,
    "source_region_area_properties_km2": {
      "FRI": 4.004020402211522,
      "Clock Tower": 4.004049342791875,
      "ISBT": 4.004018658552135,
      "Rajpur": 4.0040711778624996,
      "Clement Town": 4.004022949259495,
      "Rispana": 4.004062619626668
    },
    "projected_minus_source_area_property_m2_by_region": {
      "FRI": 653.5060526384041,
      "Clock Tower": 1625.530743281357,
      "ISBT": 668.3951588026248,
      "Rajpur": -381.7056945306249,
      "Clement Town": 650.2401325949468,
      "Rispana": -382.6968361409381
    },
    "max_abs_projected_minus_source_area_property_m2": 1625.530743281357,
    "nominal_study_area_m2": 24000000,
    "grid_area_intersecting_assigned_regions_m2": 23231941.346435547,
    "max_centroid_to_source_easting_northing_error_m": 0.19081124676889372,
    "grid_inside_fraction_from_polygon_intersection": {
      "min": 0.3526327093009527,
      "mean": 0.9679830917896624,
      "max": 1.0,
      "source_property_max_abs_difference": 0.001838677274392797,
      "comparison_tolerance_fraction": 0.005
    },
    "grid_overlap_audit": {
      "candidate_pairs_checked": 8025,
      "positive_area_overlap_count": 0,
      "positive_area_overlaps": [],
      "area_tolerance_m2": 0.001
    },
    "study_region_overlap_audit": {
      "candidate_pairs_checked": 0,
      "positive_area_overlap_count": 0,
      "positive_area_overlaps": [],
      "area_tolerance_m2": 0.001
    },
    "prediction_polygon_join": {
      "prediction_rows": 120468,
      "unmatched_polygon_grid_ids": 0,
      "region_mismatches": 0,
      "row_multiplication": 0,
      "duplicate_model_record_keys": 0,
      "every_grid_matches_one_polygon": true
    },
    "demo": {
      "region": "Clement Town",
      "model": "ridge_regression",
      "horizon_hours": 24,
      "target_acquisition_time_utc": "2026-05-17T05:17:34.218000+00:00",
      "forecast_issue_time_utc": [
        "2026-05-16 05:17:34.218+00:00"
      ],
      "target_time_utc": [
        "2026-05-17 05:17:34.218+00:00"
      ],
      "rows": 400,
      "unique_grid_ids": 400,
      "coverage_cells": 400,
      "actual_values_present": true,
      "predicted_values_present": true,
      "issue_target_interval_hours": [
        24.0
      ],
      "preview_path": "E:\\ugi major project\\reports\\figures\\app_phase1a\\clement_town_ridge_24h_archived_validation.png"
    },
    "preview_path": "E:\\ugi major project\\reports\\figures\\app_phase1a\\clement_town_ridge_24h_archived_validation.png",
    "validation_method_note": "Projected local measurements use an in-module WGS84 to UTM 44N (EPSG:32644) series; convex polygon intersections are checked with a 0.001 m\u00b2 positive-overlap tolerance. No Earth Engine requests or GeoJSON writes were made.",
    "geometry_files": {
      "data/app/v1/geometry/study_regions.geojson": {
        "bytes": 5135,
        "sha256": "12ff5ee4b3037b1e3f90b073fc91b6faa8dd1e59b3bbf8c4506314e6a9c0324e"
      },
      "data/app/v1/geometry/grid_100m.geojson": {
        "bytes": 2718901,
        "sha256": "bb54c66b89d3c30ffe1ca5d5bb617b69f72ecc175034e3f72f11332df98afbcf"
      },
      "data/app/v1/geometry/regions/fri.geojson": {
        "bytes": 449793,
        "sha256": "7ed622aad09c1fafc1b6411d8e8ddd3f3d13bb19fbcbead311263e1665d43a1b"
      },
      "data/app/v1/geometry/regions/clock_tower.geojson": {
        "bytes": 456266,
        "sha256": "e0838393135cc2a27d805f605ad49bdef90ca71a93bf23211a622c71458a77e0"
      },
      "data/app/v1/geometry/regions/isbt.geojson": {
        "bytes": 450656,
        "sha256": "34938de68e32d84cdbcd34c2fe4d2dfcb52cc123f4b67b4c90376362f69883ad"
      },
      "data/app/v1/geometry/regions/rajpur.geojson": {
        "bytes": 452268,
        "sha256": "b3cd14c41975c80d4c999cb93ed3d4dc29e53a8d7816225ed77e37e5320091b4"
      },
      "data/app/v1/geometry/regions/clement_town.geojson": {
        "bytes": 457205,
        "sha256": "d4815d542dd2ce08bd9c91233e14bb03994c94e1c5ad76fac8738963da0e5a76"
      },
      "data/app/v1/geometry/regions/rispana.geojson": {
        "bytes": 452983,
        "sha256": "aa1a76a43ab6d091d51c0bf881e2e3512a7e3eaab049ae6335bf03365d3ae6f3"
      }
    },
    "geometry_files_total_bytes": 5443207,
    "api_contract_check": {
      "passed": true,
      "contract_is_specification_only": true,
      "required_data_paths_present": true
    }
  },
  "remote_accessed": false,
  "geojson_files_written": false
}
