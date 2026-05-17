import pandas as pd
import json
import math
import os
import csv
import folium
from geopy.distance import geodesic
from shapely.geometry import Point, Polygon
from math import isnan

# ANSI colors for terminal output
GREEN = "\033[92m"
RED   = "\033[91m"
GREY  = "\033[90m"
RESET = "\033[0m"


def say_hello():
    return "Hello, NSM Python Project!"

if __name__ == "__main__":
    print(say_hello())

def read_camera_metadata(file_path):
    """Reads a JSON file containing a list of camera metadata dictionaries."""
    try:
        with open(file_path, "r") as f:
            metadata_list = json.load(f)
        print(f"✅ Loaded {len(metadata_list)} metadata entries from file.\n")
        return metadata_list
    except Exception as e:
        print(f"❌ Error reading metadata file: {e}")
        return []

def compute_trapezoid_dimensions(altitude, elevation, hFOV, vFOV):
    """Compute the ground coverage dimensions of the trapezoid (demo math)."""
    elevation_rad = math.radians(abs(elevation))
    D_near = altitude * math.tan(elevation_rad - math.radians(vFOV / 2))
    D_far  = altitude * math.tan(elevation_rad + math.radians(vFOV / 2))
    W_near = 2 * (D_near * math.tan(math.radians(hFOV / 2)))
    W_far  = 2 * (D_far  * math.tan(math.radians(hFOV / 2)))
    return {"D_near": D_near, "D_far": D_far, "W_near": W_near, "W_far": W_far}

def compute_trapezoid_corners(lat, lon, azimuth, trapezoid_dims):
    """Compute the WGS 84 coordinates of the four trapezoidal coverage corners."""
    D_near, D_far = trapezoid_dims["D_near"], trapezoid_dims["D_far"]
    W_near, W_far = trapezoid_dims["W_near"], trapezoid_dims["W_far"]

    near_midpoint = geodesic(kilometers=D_near / 1000).destination((lat, lon), azimuth)
    far_midpoint  = geodesic(kilometers=D_far  / 1000).destination((lat, lon), azimuth)
    azimuth_perpendicular = (azimuth - 90) % 360

    near_left  = geodesic(kilometers=-W_near / 2000).destination((near_midpoint.latitude, near_midpoint.longitude), azimuth_perpendicular)
    near_right = geodesic(kilometers= W_near / 2000).destination((near_midpoint.latitude, near_midpoint.longitude), azimuth_perpendicular)
    far_left   = geodesic(kilometers= W_far / 2000).destination((far_midpoint.latitude,  far_midpoint.longitude),  azimuth_perpendicular)
    far_right  = geodesic(kilometers=-W_far / 2000).destination((far_midpoint.latitude,  far_midpoint.longitude),  azimuth_perpendicular)

    return {
        "near_left":  (near_left.latitude,  near_left.longitude),
        "near_right": (near_right.latitude, near_right.longitude),
        "far_left":   (far_left.latitude,   far_left.longitude),
        "far_right":  (far_right.latitude,  far_right.longitude),
    }

def is_within_trapezoid(lat, lon, trapezoid_corners):
    """Point-in-polygon test for (lat, lon) inside trapezoid."""
    polygon = Polygon([
        (trapezoid_corners["near_left"][1],  trapezoid_corners["near_left"][0]),
        (trapezoid_corners["near_right"][1], trapezoid_corners["near_right"][0]),
        (trapezoid_corners["far_right"][1],  trapezoid_corners["far_right"][0]),
        (trapezoid_corners["far_left"][1],   trapezoid_corners["far_left"][0])
    ])
    return polygon.contains(Point(lon, lat))

def compute_center_of_coverage(lat, lon, altitude, azimuth, elevation):
    """Compute ground intercept of frame center."""
    elevation_rad = math.radians(abs(elevation))
    D_center = altitude * math.tan(elevation_rad)
    center_point = geodesic(kilometers=D_center / 1000).destination((lat, lon), azimuth)
    return center_point.latitude, center_point.longitude

def save_frame_map(frame_idx, trapezoid_corners, ground_center, ais_points, inside_flags, outdir="output/maps"):
    """Save a Folium HTML map for one frame."""
    os.makedirs(outdir, exist_ok=True)
    m = folium.Map(location=[ground_center[0], ground_center[1]], zoom_start=14)

    # Fixed title overlay (top-left)
    title_html = f'''
         <div style="
             position: fixed; top: 10px; left: 50px; width: 150px; z-index:9999;
             font-size:16px; font-weight:bold; background:rgba(255,255,255,0.85);
             padding:6px 10px; border:1px solid #888; border-radius:6px;">
             Frame {frame_idx}
         </div>
    '''
    m.get_root().html.add_child(folium.Element(title_html))

    # Trapezoid polyline
    poly_latlon = [
        trapezoid_corners["near_left"],
        trapezoid_corners["near_right"],
        trapezoid_corners["far_right"],
        trapezoid_corners["far_left"],
        trapezoid_corners["near_left"],
    ]
    folium.PolyLine(poly_latlon, weight=3, tooltip=f"Frame {frame_idx} trapezoid").add_to(m)

    # Center marker (optional)
    folium.Marker(
        location=[ground_center[0], ground_center[1]],
        popup=f"Frame {frame_idx} center",
        tooltip="Center",
        icon=folium.Icon(icon="crosshair")
    ).add_to(m)

    # AIS points with permanent labels
    for k, ((lat, lon), inside) in enumerate(zip(ais_points, inside_flags), start=1):
        folium.CircleMarker(
            location=[lat, lon],
            radius=6,
            popup=f"AIS[{k}] — {'INSIDE' if inside else 'OUTSIDE'}",
            color="green" if inside else "red",
            fill=True,
            fill_opacity=0.7
        ).add_child(
            folium.Tooltip(f"AIS[{k}]", permanent=True, direction="right")
        ).add_to(m)

    outfile = os.path.join(outdir, f"frame_{frame_idx}.html")
    m.save(outfile)
    print(f"🗺️  Saved map: {outfile}")

# Demo AIS points (lat, lon)
AIS_POINTS = [
    (60.12513, 2.34904),
    (60.12600, 2.35150),
    (60.13000, 2.36000),
    (60.12200, 2.34200),
    (60.13400, 2.35500),
]

def get_trapezoid_bbox(trapezoid_corners):
    lats = [lat for lat, _ in trapezoid_corners.values()]
    lons = [lon for _, lon in trapezoid_corners.values()]
    return min(lats), max(lats), min(lons), max(lons)

def is_point_in_bbox(lat, lon, bbox):
    min_lat, max_lat, min_lon, max_lon = bbox
    return (min_lat <= lat <= max_lat) and (min_lon <= lon <= max_lon)

if __name__ == "__main__":
    metadata_file = "data/camera_metadata_multiple.json"
    metadata_list = read_camera_metadata(metadata_file)

    OUTPUT_DIR = "output"
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    csv_rows = []
    hits_by_ais = {i+1: [] for i in range(len(AIS_POINTS))}

    for i, metadata in enumerate(metadata_list):
        print(f"\n=== Metadata entry {i+1} ===")

        lat = metadata["latitude"]
        lon = metadata["longitude"]
        altitude = metadata["altitude"]
        azimuth = metadata["azimuth"]
        elevation = metadata["elevation"]
        hFOV = metadata["horizontal_fov"]
        vFOV = metadata["vertical_fov"]

        trapezoid_dims = compute_trapezoid_dimensions(altitude, elevation, hFOV, vFOV)
        trapezoid_corners = compute_trapezoid_corners(lat, lon, azimuth, trapezoid_dims)
        ground_center = compute_center_of_coverage(lat, lon, altitude, azimuth, elevation)

        corner_data = {
            "near_left_lat":  trapezoid_corners["near_left"][0],
            "near_left_lon":  trapezoid_corners["near_left"][1],
            "near_right_lat": trapezoid_corners["near_right"][0],
            "near_right_lon": trapezoid_corners["near_right"][1],
            "far_left_lat":   trapezoid_corners["far_left"][0],
            "far_left_lon":   trapezoid_corners["far_left"][1],
            "far_right_lat":  trapezoid_corners["far_right"][0],
            "far_right_lon":  trapezoid_corners["far_right"][1],
        }

        print(f"🌍 Ground Center WGS 84: ({ground_center[0]:.6f}, {ground_center[1]:.6f})")
        print("📍 Trapezoidal Ground Coverage Corners:")
        for key, value in trapezoid_corners.items():
            print(f"{key}: ({value[0]:.6f}, {value[1]:.6f})")

        bbox = get_trapezoid_bbox(trapezoid_corners)

        hits = []
        for j, (ais_lat, ais_lon) in enumerate(AIS_POINTS, start=1):
            if not is_point_in_bbox(ais_lat, ais_lon, bbox):
                print(
                    f"AIS[{j:<2}]  {GREY}({ais_lat:>9.6f}, {ais_lon:>9.6f}){RESET}   "
                    f"{RED}❌ Outside coverage area (outside bbox){RESET}"
                )

                dist_m = geodesic((ais_lat, ais_lon), ground_center).meters
                csv_rows.append({
                    "frame": i+1,
                    "camera_lat": lat,
                    "camera_lon": lon,
                    "altitude": altitude,
                    "azimuth": azimuth,
                    "elevation": elevation,
                    "hfov": hFOV,
                    "vfov": vFOV,
                    **corner_data,
                    "ais_id": j,
                    "ais_lat": ais_lat,
                    "ais_lon": ais_lon,
                    "inside": 0,
                    "dist_to_center_m": round(dist_m, 2),
                })
                continue

            # Determine if AIS point is inside trapezoid
            inside = is_within_trapezoid(ais_lat, ais_lon, trapezoid_corners)

            # ANSI color codes for terminal
            GREEN = "\033[92m"
            RED = "\033[91m"
            GREY = "\033[90m"
            RESET = "\033[0m"

            # Nicely formatted colored status
            status_text = f"{GREEN}✅ Inside coverage area{RESET}" if inside else f"{RED}❌ Outside coverage area{RESET}"
            dist_m = geodesic((ais_lat, ais_lon), ground_center).meters
            dist_info = f"|  Distance to center: {dist_m:,.0f} m" if inside else ""

            print(
                f"AIS[{j:<2}]  {GREY}({ais_lat:>9.6f}, {ais_lon:>9.6f}){RESET}   "
                f"{status_text:<30} {dist_info}"
            )



            if inside:
                hits.append(j)
                hits_by_ais[j].append(i+1)

            csv_rows.append({
                "frame": i+1,
                "camera_lat": lat,
                "camera_lon": lon,
                "altitude": altitude,
                "azimuth": azimuth,
                "elevation": elevation,
                "hfov": hFOV,
                "vfov": vFOV,
                **corner_data,
                "ais_id": j,
                "ais_lat": ais_lat,
                "ais_lon": ais_lon,
                "inside": int(inside),
                "dist_to_center_m": round(dist_m, 2),
            })

        if hits:
            print(f"✅ {len(hits)} AIS hits in this frame: {hits}")
        else:
            print("ℹ️  No AIS hits in this frame.")

        inside_flags = [is_within_trapezoid(la, lo, trapezoid_corners) for (la, lo) in AIS_POINTS]
        save_frame_map(
            frame_idx=i+1,
            trapezoid_corners=trapezoid_corners,
            ground_center=ground_center,
            ais_points=AIS_POINTS,
            inside_flags=inside_flags,
            outdir="output/maps"
        )

    print("\n=== AIS recap across frames ===")
    for j in sorted(hits_by_ais):
        frames = hits_by_ais[j]
        print(f"AIS[{j}] hits frames: {frames if frames else 'none'}")

    csv_path = os.path.join(OUTPUT_DIR, "ais_trapezoid_results.csv")
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "frame","camera_lat","camera_lon","altitude","azimuth","elevation","hfov","vfov",
                "near_left_lat","near_left_lon","near_right_lat","near_right_lon",
                "far_left_lat","far_left_lon","far_right_lat","far_right_lon",
                "ais_id","ais_lat","ais_lon","inside","dist_to_center_m"
            ]
        )
        writer.writeheader()
        writer.writerows(csv_rows)

    print(f"\n📝 Saved CSV: {csv_path} ({len(csv_rows)} rows)")
