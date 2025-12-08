# map_renderer.py
import folium
import os
from stations import STATIONS

def render_default_map(filename="ev_route_map.html"):
    """Render default map with all charging stations (always fresh)"""
    from stations import load_stations
    stations = load_stations()  # Always reload latest stations
    
    # Center map on Saigon
    center = (10.776, 106.700)
    m = folium.Map(location=center, zoom_start=13)
    
    # Draw all stations
    for s in stations:
        folium.Marker(
            (s['lat'], s['lon']),
            popup=f"<b>{s['name']}</b><br>Power: {s['power']} kW",
            tooltip=s['name'],
            icon=folium.Icon(color="blue", icon="plug")
        ).add_to(m)
    
    out_path = os.path.join("static", filename)
    m.save(out_path)

def render_map_from_legs(legs, stops, output_file="static/ev_route_map.html"):
    # legs: list of leg dicts with 'route' list of (lat,lon)
    # stops: list of {'station': s, 'charge_kwh':.., 'charge_min':..}
    # output_file: full path including filename
    # build full polyline concatenating legs (avoid duplicate points)
    full_coords = []
    for leg in legs:
        for p in leg['route']:
            if not full_coords or full_coords[-1] != p:
                full_coords.append(p)

    center = full_coords[len(full_coords)//2] if full_coords else (10.776, 106.700)
    m = folium.Map(location=center, zoom_start=13)

    # draw full route
    folium.PolyLine(full_coords, color="blue", weight=6, opacity=0.8).add_to(m)

    # markers start and end
    if full_coords:
        folium.Marker(full_coords[0], popup="Start", icon=folium.Icon(color="green")).add_to(m)
        folium.Marker(full_coords[-1], popup="End", icon=folium.Icon(color="red")).add_to(m)

    # show all stations (purple), mark stops (green)
    from stations import load_stations
    all_stations = load_stations()
    for s in all_stations:
        folium.Marker(
            (s['lat'], s['lon']),
            popup=f"{s['name']} – {s['power']} kW",
            icon=folium.Icon(color="purple")
        ).add_to(m)

    for idx, stop in enumerate(stops):
        s = stop['station']
        popup = f"{s['name']} (stop #{idx+1})<br>Charge: {stop['charge_kwh']:.1f} kWh<br>{stop['charge_min']:.1f} min"
        folium.Marker(
            (s['lat'], s['lon']),
            popup=popup,
            icon=folium.Icon(color="darkgreen", icon="flash")
        ).add_to(m)

    m.save(output_file)
