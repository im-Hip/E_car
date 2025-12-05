#!/usr/bin/env python
"""
Test script để kiểm tra API keys cấu hình
Dùng lệnh: python test_api_keys.py
"""

import sys
import os
from dotenv import load_dotenv
import requests

# Load .env
load_dotenv()

ORS_API_KEY = os.getenv("ORS_API_KEY", "").strip()
GRAPHHOPPER_API_KEY = os.getenv("GRAPHHOPPER_API_KEY", "").strip()
MAPBOX_API_KEY = os.getenv("MAPBOX_API_KEY", "").strip()

# Toa do test (Sai Gon center -> Ben Thanh market)
TEST_LAT1, TEST_LON1 = 10.776, 106.700
TEST_LAT2, TEST_LON2 = 10.800, 106.750

print("=" * 60)
print("TEST API KEYS FOR ROUTING")
print("=" * 60)

# 1. Check .env loaded
print("\n[1] .env Configuration:")
print(f"    ORS_API_KEY: {'[CONFIGURED]' if ORS_API_KEY else '[EMPTY]'}")
print(f"    GRAPHHOPPER_API_KEY: {'[CONFIGURED]' if GRAPHHOPPER_API_KEY else '[EMPTY]'}")
print(f"    MAPBOX_API_KEY: {'[CONFIGURED]' if MAPBOX_API_KEY else '[EMPTY]'}")

test_count = sum([bool(ORS_API_KEY), bool(GRAPHHOPPER_API_KEY), bool(MAPBOX_API_KEY)])
if test_count == 0:
    print("\n    WARNING: No API keys configured! Please fill .env file first.")
    print("    See SETUP_API_KEYS.md for instructions.")
    sys.exit(1)

# 2. Test OpenRouteService
if ORS_API_KEY:
    print("\n[2] Testing OpenRouteService (ORS)...")
    try:
        url = "https://api.openrouteservice.org/v2/directions/driving-car"
        payload = {
            'coordinates': [[TEST_LON1, TEST_LAT1], [TEST_LON2, TEST_LAT2]],
            'format': 'geojson'
        }
        params = {'api_key': ORS_API_KEY}
        headers = {'Content-Type': 'application/json'}
        
        resp = requests.post(url, json=payload, params=params, headers=headers, timeout=10)
        
        if resp.status_code == 200:
            data = resp.json()
            if 'features' in data and len(data['features']) > 0:
                route = data['features'][0]
                dist = route['properties'].get('distance', 0) / 1000
                print(f"    [OK] Route found: {dist:.2f} km")
            else:
                print(f"    [WARNING] Empty response from API")
        else:
            print(f"    [ERROR] HTTP {resp.status_code}: {resp.text[:100]}")
    except Exception as e:
        print(f"    [ERROR] {type(e).__name__}: {str(e)[:100]}")

# 3. Test GraphHopper
if GRAPHHOPPER_API_KEY:
    print("\n[3] Testing GraphHopper...")
    try:
        url = "https://graphhopper.com/api/1/route"
        params = {
            'key': GRAPHHOPPER_API_KEY,
            'point': [f"{TEST_LAT1},{TEST_LON1}", f"{TEST_LAT2},{TEST_LON2}"],
            'vehicle': 'car',
            'elevation': 'false'
        }
        
        resp = requests.get(url, params=params, timeout=10)
        
        if resp.status_code == 200:
            data = resp.json()
            if 'paths' in data and len(data['paths']) > 0:
                path = data['paths'][0]
                dist = path.get('distance', 0) / 1000
                print(f"    [OK] Route found: {dist:.2f} km")
            else:
                print(f"    [WARNING] Empty response from API")
        else:
            print(f"    [ERROR] HTTP {resp.status_code}: {resp.text[:100]}")
    except Exception as e:
        print(f"    [ERROR] {type(e).__name__}: {str(e)[:100]}")

# 4. Test Mapbox
if MAPBOX_API_KEY:
    print("\n[4] Testing Mapbox...")
    try:
        url = f"https://api.mapbox.com/directions/v5/mapbox/driving/{TEST_LON1},{TEST_LAT1};{TEST_LON2},{TEST_LAT2}"
        params = {
            'access_token': MAPBOX_API_KEY,
            'geometries': 'geojson',
            'overview': 'full'
        }
        
        resp = requests.get(url, params=params, timeout=10)
        
        if resp.status_code == 200:
            data = resp.json()
            if 'routes' in data and len(data['routes']) > 0:
                route = data['routes'][0]
                dist = route.get('distance', 0) / 1000
                print(f"    [OK] Route found: {dist:.2f} km")
            else:
                print(f"    [WARNING] Empty response from API")
        else:
            print(f"    [ERROR] HTTP {resp.status_code}: {resp.text[:100]}")
    except Exception as e:
        print(f"    [ERROR] {type(e).__name__}: {str(e)[:100]}")

print("\n" + "=" * 60)
print("Test completed. All working APIs ready to use!")
print("=" * 60)
