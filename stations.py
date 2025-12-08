# stations.py
import math
import json
import os
from functools import lru_cache

STATIONS_FILE = "stations_data.json"

def load_stations():
    """Load stations from JSON file or create default"""
    if os.path.exists(STATIONS_FILE):
        with open(STATIONS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    else:
        # Default stations
        default = [
            {"name": "S1", "lat": 10.780398, "lon": 106.685717, "power": 50},
            {"name": "S2", "lat": 10.800000, "lon": 106.670000, "power": 50},
            {"name": "S3", "lat": 10.820000, "lon": 106.690000, "power": 150},
        ]
        save_stations(default)
        return default

def save_stations(stations):
    """Save stations to JSON file"""
    with open(STATIONS_FILE, "w", encoding="utf-8") as f:
        json.dump(stations, f, indent=2, ensure_ascii=False)

def add_station(name, lat, lon, power):
    """Add new station"""
    try:
        lat = float(lat)
        lon = float(lon)
    except ValueError:
        raise ValueError("Vĩ độ và Kinh độ phải là số thập phân (VD: 10.773470)")
    
    stations = load_stations()
    station = {"name": name, "lat": lat, "lon": lon, "power": power}
    stations.append(station)
    save_stations(stations)
    return station

def update_station(index, name, lat, lon, power):
    """Update existing station"""
    try:
        lat = float(lat)
        lon = float(lon)
    except ValueError:
        raise ValueError("Vĩ độ và Kinh độ phải là số thập phân (VD: 10.773470)")
    
    stations = load_stations()
    if 0 <= index < len(stations):
        stations[index] = {"name": name, "lat": lat, "lon": lon, "power": power}
        save_stations(stations)
        return True
    return False

def delete_station(index):
    """Delete station"""
    stations = load_stations()
    if 0 <= index < len(stations):
        stations.pop(index)
        save_stations(stations)
        return True
    return False

STATIONS = load_stations()

def haversine(lat1, lon1, lat2, lon2):
    R = 6371
    dlat = math.radians(lat2-lat1)
    dlon = math.radians(lon2-lon1)
    a = math.sin(dlat/2)**2 + math.cos(math.radians(lat1))*math.cos(math.radians(lat2))*math.sin(dlon/2)**2
    return 2 * R * math.asin(math.sqrt(a))

def point_line_distance(px, py, x1, y1, x2, y2):
    """km"""
    A = px - x1
    B = py - y1
    C = x2 - x1
    D = y2 - y1
    dot = A*C + B*D
    len_sq = C*C + D*D
    param = dot/len_sq if len_sq != 0 else -1
    if param < 0:
        xx, yy = x1, y1
    elif param > 1:
        xx, yy = x2, y2
    else:
        xx = x1 + param*C
        yy = y1 + param*D
    return haversine(px, py, xx, yy)

def find_stations_near_route(route, max_dist_km=3.0):
    """
    Trả về list ứng viên trạm (s, min_dist_km) trong radius max_dist_km quanh toàn tuyến.
    (max_dist_km mặc định 3km — bạn có thể giảm để chặt hơn)
    """
    candidates = []
    for s in STATIONS:
        min_dist = float("inf")
        for i in range(len(route)-1):
            lat1, lon1 = route[i]
            lat2, lon2 = route[i+1]
            d = point_line_distance(s["lat"], s["lon"], lat1, lon1, lat2, lon2)
            if d < min_dist:
                min_dist = d
        if min_dist <= max_dist_km:
            candidates.append((s, min_dist))
    return candidates

def route_bbox(route, pad_km=0.5):
    """Trả về bounding box (minlat, minlon, maxlat, maxlon) mở rộng pad_km (xấp xỉ)."""
    lats = [p[0] for p in route]
    lons = [p[1] for p in route]
    minlat, maxlat = min(lats), max(lats)
    minlon, maxlon = min(lons), max(lons)
    # convert pad_km to deg approx (1 deg lat ~111 km)
    pad_deg = pad_km / 111.0
    return (minlat - pad_deg, minlon - pad_deg, maxlat + pad_deg, maxlon + pad_deg)

def is_in_bbox(s, bbox):
    minlat, minlon, maxlat, maxlon = bbox
    return minlat <= s['lat'] <= maxlat and minlon <= s['lon'] <= maxlon

def top_k_stations_by_route_distance(route, k=3, stations=None):
    """
    Trả về top-k stations tính theo khoảng cách tối thiểu tới route (haversine-based).
    RẤT NHANH, không gọi OSRM.
    """
    if stations is None:
        stations = load_stations()  # Load từ file nếu không được truyền vào
    
    # nhanh: compute min haversine distance to sampled points of route
    # sample route: take every Nth point if route lớn
    n = max(1, len(route) // 200)  # sample down if route has many points
    sampled = route[::n]
    results = []
    for s in stations:
        # first quick bbox check to skip stations very far from route polyline
        bbox = route_bbox(route, pad_km=5.0)  # wide pad to not drop good ones
        if not is_in_bbox(s, bbox):
            continue
        # compute min distance to sampled polyline points (haversine, cheap)
        min_d = min(haversine(s['lat'], s['lon'], p[0], p[1]) for p in sampled)
        results.append((s, min_d))
    results.sort(key=lambda x: x[1])
    return results[:k]
