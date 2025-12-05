import requests
import time
import hashlib
import json
import os
import sys
import math
import polyline
from dotenv import load_dotenv

# Load .env file
load_dotenv()

# =========================================
#  LẤY API KEYS TỪ .env
# =========================================
ORS_API_KEY = os.getenv("ORS_API_KEY", "")
GRAPHHOPPER_API_KEY = os.getenv("GRAPHHOPPER_API_KEY", "")
MAPBOX_API_KEY = os.getenv("MAPBOX_API_KEY", "")

print(f"[CONFIG] ORS: {'✓' if ORS_API_KEY else '✗'} | GraphHopper: {'✓' if GRAPHHOPPER_API_KEY else '✗'} | Mapbox: {'✓' if MAPBOX_API_KEY else '✗'}")

# =========================================
#  DANH SÁCH ROUTING SERVER (FREE)
# =========================================
OSRM_SERVERS = [
    "https://router.project-osrm.org/route/v1/driving",
    "https://routing.openstreetmap.de/routed-car/route/v1/driving",
    "https://map.hsl.fi/osrm/route/v1/driving",
]

# Thêm header để tránh bị chặn
HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
    'Accept': 'application/json',
}

# Proxy (nếu cần - để trống nếu không dùng)
PROXIES = {
    # "http": "http://proxy.example.com:8080",
    # "https": "http://proxy.example.com:8080"
}


# =========================================
#  CACHE LƯU KẾT QUẢ ĐÃ TÍNH (A→B)
# =========================================
CACHE_FILE = "route_cache.json"

if os.path.exists(CACHE_FILE):
    with open(CACHE_FILE, "r") as f:
        CACHE = json.load(f)
else:
    CACHE = {}

# =========================================
#  HÀM SINH KEY CACHE
# =========================================
def cache_key(lat1, lon1, lat2, lon2):
    text = f"{lat1},{lon1}->{lat2},{lon2}"
    return hashlib.sha1(text.encode()).hexdigest()


# =========================================
#  FALLBACK: Nếu OSRM không hoạt động
# =========================================
def haversine_distance(lat1, lon1, lat2, lon2):
    """Tính khoảng cách trái đất bằng haversine (km)"""
    R = 6371  # bán kính trái đất (km)
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat/2)**2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon/2)**2
    c = 2 * math.asin(math.sqrt(a))
    return R * c

def generate_straight_line_route(lat1, lon1, lat2, lon2, num_points=50):
    """Tạo route thẳng để fallback khi OSRM không hoạt động"""
    route = []
    for i in range(num_points):
        t = i / (num_points - 1)
        lat = lat1 + t * (lat2 - lat1)
        lon = lon1 + t * (lon2 - lon1)
        route.append((lat, lon))
    return route

def get_fallback_route(lat1, lon1, lat2, lon2):
    """Fallback route khi OSRM fails"""
    # Tạo route thẳng
    route = generate_straight_line_route(lat1, lon1, lat2, lon2)
    
    # Tính khoảng cách
    dist_km = haversine_distance(lat1, lon1, lat2, lon2)
    
    # Ước tính thời gian (50 km/h)
    dur_min = (dist_km / 50) * 60
    
    return route, dist_km, dur_min


# =========================================
#  OPENROUTESERVICE (ORS) - FREE 40K/month
# =========================================
def get_ors_route(lat1, lon1, lat2, lon2, timeout=10):
    """Lấy route từ OpenRouteService với API key"""
    if not ORS_API_KEY:
        return None
    
    try:
        url = "https://api.openrouteservice.org/v2/directions/driving-car"
        
        # ORS uses [lon, lat] format
        coordinates = [[lon1, lat1], [lon2, lat2]]
        
        params = {
            'api_key': ORS_API_KEY
        }
        
        payload = {
            'coordinates': coordinates
        }
        
        headers_ors = HEADERS.copy()
        headers_ors['Content-Type'] = 'application/json'
        
        resp = requests.post(url, json=payload, params=params, timeout=timeout, headers=headers_ors)
        
        if resp.status_code == 200:
            data = resp.json()
            
            # ORS returns {bbox, routes, metadata}
            if 'routes' in data and len(data['routes']) > 0:
                route_data = data['routes'][0]
                
                # Get geometry from route - it's an encoded polyline string
                if 'geometry' in route_data:
                    geom_encoded = route_data['geometry']
                    
                    # Decode polyline string to coordinates
                    if isinstance(geom_encoded, str):
                        # polyline.decode returns [(lat, lon), ...]
                        route = polyline.decode(geom_encoded)
                    else:
                        return None
                    
                    # Extract distance and duration from summary
                    summary = route_data.get('summary', {})
                    dist_m = summary.get('distance', 0)
                    dur_s = summary.get('duration', 0)
                    
                    dist_km = dist_m / 1000
                    dur_min = dur_s / 60
                    
                    return route, dist_km, dur_min
            
            return None
        else:
            print(f"✗ HTTP {resp.status_code}")
            return None
            
    except Exception as e:
        print(f"✗ {type(e).__name__}")
        return None


# =========================================
#  GRAPHHOPPER - FREE 25K/month
# =========================================
def get_graphhopper_route(lat1, lon1, lat2, lon2, timeout=10):
    """Lấy route từ GraphHopper với API key"""
    if not GRAPHHOPPER_API_KEY:
        return None
    
    try:
        url = "https://graphhopper.com/api/1/route"
        
        params = {
            'key': GRAPHHOPPER_API_KEY,
            'point': [f"{lat1},{lon1}", f"{lat2},{lon2}"],
            'vehicle': 'car',
            'locale': 'en',
            'elevation': 'false'
        }
        
        resp = requests.get(url, params=params, timeout=timeout, headers=HEADERS)
        
        if resp.status_code == 200:
            data = resp.json()
            
            if 'paths' in data and len(data['paths']) > 0:
                path = data['paths'][0]
                
                # GraphHopper returns points object with coordinates
                if 'points' in path:
                    points_obj = path['points']
                    
                    # coordinates is list of [lat, lon]
                    route = [(lat, lon) for lat, lon in points_obj['coordinates']]
                else:
                    return None
                
                # Extract distance and duration
                dist_m = path.get('distance', 0)
                dur_ms = path.get('time', 0)
                
                dist_km = dist_m / 1000
                dur_min = dur_ms / 60000
                
                return route, dist_km, dur_min
            
            return None
        else:
            return None
            
    except Exception as e:
        print(f"✗ {type(e).__name__}")
        return None


# =========================================
#  MAPBOX - FREE 250K/month
# =========================================
def get_mapbox_route(lat1, lon1, lat2, lon2, timeout=10):
    """Lấy route từ Mapbox Directions API"""
    if not MAPBOX_API_KEY:
        return None
    
    try:
        # Mapbox format: /directions/v5/{profile}/{coordinates}
        url = f"https://api.mapbox.com/directions/v5/mapbox/driving/{lon1},{lat1};{lon2},{lat2}"
        
        params = {
            'access_token': MAPBOX_API_KEY,
            'geometries': 'geojson',
            'overview': 'full',
            'steps': 'false'
        }
        
        resp = requests.get(url, params=params, timeout=timeout, headers=HEADERS)
        
        if resp.status_code == 200:
            data = resp.json()
            
            if 'routes' in data and len(data['routes']) > 0:
                route_data = data['routes'][0]
                
                # Extract geometry (GeoJSON format [lon, lat])
                if 'geometry' in route_data:
                    coords = route_data['geometry']['coordinates']
                    route = [(lat, lon) for lon, lat in coords]
                    
                    # Extract distance and duration
                    dist_m = route_data.get('distance', 0)
                    dur_s = route_data.get('duration', 0)
                    
                    dist_km = dist_m / 1000
                    dur_min = dur_s / 60
                    
                    return route, dist_km, dur_min
            
            return None
        else:
            return None
            
    except Exception as e:
        return None


# =========================================
#  GỌI OSRM + CACHE + RETRY
# =========================================
def get_osrm_route(lat1, lon1, lat2, lon2, timeout=10, use_fallback=True):
    key = cache_key(lat1, lon1, lat2, lon2)

    # 1. CHECK CACHE TRƯỚC
    if key in CACHE:
        print(f"✓ Dùng cache: ({lat1:.4f}, {lon1:.4f}) → ({lat2:.4f}, {lon2:.4f})")
        return CACHE[key]["route"], CACHE[key]["distance"], CACHE[key]["duration"]

    # 2. GỬI REQUEST VỚI NHIỀU SERVER
    last_error = None
    for base_url in OSRM_SERVERS:
        url = f"{base_url}/{lon1},{lat1};{lon2},{lat2}?overview=full&steps=false"

        for attempt in range(2):  # 2 lần retry
            try:
                resp = requests.get(
                    url, 
                    timeout=timeout, 
                    headers=HEADERS,
                    proxies=PROXIES if PROXIES else None
                )
                
                if resp.status_code == 200:
                    data = resp.json()

                    if "routes" not in data or len(data["routes"]) == 0:
                        last_error = "No routes in response"
                        continue

                    route = [(c[1], c[0]) for c in data["routes"][0]["geometry"]["coordinates"]]
                    dist_km = data["routes"][0]["distance"] / 1000
                    dur_min = data["routes"][0]["duration"] / 60

                    # LƯU VÀO CACHE
                    CACHE[key] = {
                        "route": route,
                        "distance": dist_km,
                        "duration": dur_min
                    }
                    with open(CACHE_FILE, "w") as f:
                        json.dump(CACHE, f)

                    print(f"✓ Route: {dist_km:.1f} km")
                    return route, dist_km, dur_min
                else:
                    last_error = f"HTTP {resp.status_code}"

            except requests.exceptions.Timeout:
                last_error = f"Timeout"
                time.sleep(0.3)
            except requests.exceptions.ConnectionError as e:
                last_error = f"Connection error"
                time.sleep(0.3)
            except json.JSONDecodeError:
                last_error = "Invalid JSON"
                time.sleep(0.3)
            except Exception as e:
                last_error = type(e).__name__
                time.sleep(0.3)

    # 3. FALLBACK - Thử API keys từ .env
    if use_fallback:
        # Thử ORS
        ors_result = get_ors_route(lat1, lon1, lat2, lon2)
        if ors_result:
            route, dist_km, dur_min = ors_result
            CACHE[key] = {
                "route": route,
                "distance": dist_km,
                "duration": dur_min
            }
            with open(CACHE_FILE, "w") as f:
                json.dump(CACHE, f)
            return route, dist_km, dur_min
        
        # Thử GraphHopper
        gh_result = get_graphhopper_route(lat1, lon1, lat2, lon2)
        if gh_result:
            route, dist_km, dur_min = gh_result
            CACHE[key] = {
                "route": route,
                "distance": dist_km,
                "duration": dur_min
            }
            with open(CACHE_FILE, "w") as f:
                json.dump(CACHE, f)
            return route, dist_km, dur_min
        
        # Thử Mapbox
        mapbox_result = get_mapbox_route(lat1, lon1, lat2, lon2)
        if mapbox_result:
            route, dist_km, dur_min = mapbox_result
            CACHE[key] = {
                "route": route,
                "distance": dist_km,
                "duration": dur_min
            }
            with open(CACHE_FILE, "w") as f:
                json.dump(CACHE, f)
            return route, dist_km, dur_min
        
        # Fallback #4: Đường thẳng
        route, dist_km, dur_min = get_fallback_route(lat1, lon1, lat2, lon2)
        
        # Lưu vào cache luôn
        CACHE[key] = {
            "route": route,
            "distance": dist_km,
            "duration": dur_min
        }
        with open(CACHE_FILE, "w") as f:
            json.dump(CACHE, f)
        
        return route, dist_km, dur_min
    else:
        error_msg = f"OSRM không phản hồi sau {len(OSRM_SERVERS)} servers. Lỗi cuối: {last_error}"
        print(f"\n❌ {error_msg}")
        raise RuntimeError(error_msg)

