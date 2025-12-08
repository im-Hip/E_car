# ev_algorithm.py
from osrm_route import get_osrm_route
from stations import top_k_stations_by_route_distance, load_stations
import math

AVG_SPEED_KMH = 40.0          # tốc độ ước tính khi chưa gọi OSRM
BATTERY_CAPACITY_KWH = 60.0
MIN_SAFE_SOC_KWH = 2.0
CHARGE_EFFICIENCY = 0.95


def energy_for_distance_kwh(distance_km, cons_kwh_per_km):
    return distance_km * cons_kwh_per_km


def charge_time_minutes(energy_kwh, power_kw, eff=CHARGE_EFFICIENCY):
    if power_kw <= 0:
        return float("inf")
    return (energy_kwh / (power_kw * eff)) * 60.0


def plan_ev_route_single(start, goal, battery_now_kwh, cons_kwh_per_km, mode='time', stations=None):
    """
    Plan EV route with single optimization mode (internal function)
    """
    if stations is None:
        stations = load_stations()

    ###########################################
    # 1) Route A → B trực tiếp
    ###########################################
    route_ab, dist_ab_km, dur_ab_min = get_osrm_route(
        start[0], start[1], goal[0], goal[1]
    )

    energy_ab = energy_for_distance_kwh(dist_ab_km, cons_kwh_per_km)

    if battery_now_kwh >= energy_ab + MIN_SAFE_SOC_KWH:
        return (
            [{
                "route": route_ab,
                "from": start,
                "to": goal,
                "distance_km": dist_ab_km,
                "drive_min": dur_ab_min
            }],
            [],
            dur_ab_min,
            0.0,
            dur_ab_min
        )

    ###########################################
    # 2) Chọn top-5 trạm gần tuyến A→B
    ###########################################
    top_candidates = top_k_stations_by_route_distance(route_ab, k=5, stations=stations)

    if not top_candidates:
        return None, None, None, None, "Không có trạm sạc gần tuyến."

    ###########################################
    # 3) Greedy: A → S1 → S2 ... → B
    ###########################################
    legs = []
    stops = []
    total_drive = 0.0
    total_charge = 0.0

    current = start
    battery = battery_now_kwh

    for stop_index in range(10):

        ###########################################
        # Route CURRENT → B
        ###########################################
        route_rem, dist_rem_km, dur_rem_min = get_osrm_route(
            current[0], current[1], goal[0], goal[1]
        )

        energy_need_rem = energy_for_distance_kwh(dist_rem_km, cons_kwh_per_km)

        # Nếu đủ pin → done
        if battery >= energy_need_rem + MIN_SAFE_SOC_KWH:
            legs.append({
                "route": route_rem,
                "from": current,
                "to": goal,
                "distance_km": dist_rem_km,
                "drive_min": dur_rem_min
            })
            total_drive += dur_rem_min
            return legs, stops, total_drive, total_charge, total_drive + total_charge

        ###########################################
        # 3b) CHỌN TRẠM TỐI ƯU dựa trên MODE
        ###########################################
        best = None
        best_metric = float("inf")

        for s, approx_dist_km in top_candidates:

            # B1: ước lượng năng lượng để tới trạm
            e_cs_approx = energy_for_distance_kwh(approx_dist_km, cons_kwh_per_km)

            # Nếu pin không đủ để tới trạm → bỏ
            if battery < e_cs_approx:
                continue

            # B2: Gọi OSRM chính xác cho CURRENT → trạm S
            try:
                route_cs, dist_cs_km, dur_cs_min = get_osrm_route(
                    current[0], current[1],
                    s["lat"], s["lon"]
                )
            except:
                continue

            e_cs = energy_for_distance_kwh(dist_cs_km, cons_kwh_per_km)

            if battery < e_cs:
                continue

            energy_after_reach = battery - e_cs

            # B3: Route trạm → đích
            try:
                _, dist_sg_km, dur_sg_min = get_osrm_route(
                    s["lat"], s["lon"],
                    goal[0], goal[1]
                )
            except:
                continue

            e_sg = energy_for_distance_kwh(dist_sg_km, cons_kwh_per_km)

            # B4: Tính lượng cần sạc theo MODE
            if mode == 'time':
                # MODE: Tổng thời gian ít nhất
                # Chỉ sạc đủ để tới trạm tiếp theo nếu có công suất cao hơn
                # Nếu không thì sạc đủ để tới đích
                
                next_station_energy = None
                for s2, _ in top_candidates:
                    if s2["name"] != s["name"] and s2["power"] > s["power"]:
                        try:
                            _, dist_s2_km, _ = get_osrm_route(s["lat"], s["lon"], s2["lat"], s2["lon"])
                            e_s2 = energy_for_distance_kwh(dist_s2_km, cons_kwh_per_km)
                            if next_station_energy is None or e_s2 < next_station_energy:
                                next_station_energy = e_s2
                        except:
                            pass
                
                if next_station_energy:
                    charge_needed = max(0, next_station_energy + MIN_SAFE_SOC_KWH - energy_after_reach)
                else:
                    charge_needed = max(0, e_sg + MIN_SAFE_SOC_KWH - energy_after_reach)
            
            else:  # mode == 'distance'
                # MODE: Quãng đường ngắn nhất
                # Chỉ sạc đủ để tới đích (tránh lặp trạm)
                charge_needed = max(0, e_sg + MIN_SAFE_SOC_KWH - energy_after_reach)

            charge_needed = min(charge_needed, BATTERY_CAPACITY_KWH - energy_after_reach)
            charge_min = charge_time_minutes(charge_needed, s["power"])

            # B5: Tính metric dựa trên mode
            # Xem xét cả thời gian di chuyển và thời gian sạc
            if mode == 'time':
                # Metric cho time mode: thời gian thực tế = thời gian di tới trạm + thời gian sạc + thời gian từ trạm tới đích
                metric = dur_cs_min + charge_min + dur_sg_min
            else:  # distance
                # Metric cho distance mode: chỉ xem xét quãng đường
                metric = dist_cs_km + dist_sg_km

            if metric < best_metric:
                best_metric = metric
                best = {
                    "station": s,
                    "route_cs": route_cs,
                    "dist_cs_km": dist_cs_km,
                    "dur_cs_min": dur_cs_min,
                    "energy_after_reach": energy_after_reach,
                    "charge_kwh": charge_needed,
                    "charge_min": charge_min,
                }

        if best is None:
            return None, None, None, None, f"Không tìm được lộ trình hợp lệ (dừng tại bước {stop_index + 1})."

        ###########################################
        # 3c) THỰC HIỆN STOP
        ###########################################
        s = best["station"]

        legs.append({
            "route": best["route_cs"],
            "from": current,
            "to": (s["lat"], s["lon"]),
            "distance_km": best["dist_cs_km"],
            "drive_min": best["dur_cs_min"]
        })

        total_drive += best["dur_cs_min"]

        stops.append({
            "station": s,
            "charge_kwh": best["charge_kwh"],
            "charge_min": best["charge_min"]
        })

        total_charge += best["charge_min"]

        # cập nhật pin sau khi sạc
        battery = best["energy_after_reach"] + best["charge_kwh"]

        current = (s["lat"], s["lon"])

    return None, None, None, None, "Không tìm được lộ trình hợp lệ."


def plan_ev_route(start, goal, battery_now_kwh, cons_kwh_per_km, mode='both'):
    """
    Plan EV route - calculates both optimization modes and returns the best options
    - mode='time': Only return time-optimized route
    - mode='distance': Only return distance-optimized route  
    - mode='both': Calculate both and return top 2 options
    
    Returns: (results_list, error_msg)
    - results_list: list of dicts with {mode, legs, stops, drive_min, charge_min, total_min, distance_km}
    - error_msg: error message if no valid routes found
    """
    stations = load_stations()
    
    if mode == 'both':
        # Calculate both optimization modes
        time_result = plan_ev_route_single(start, goal, battery_now_kwh, cons_kwh_per_km, 'time', stations)
        dist_result = plan_ev_route_single(start, goal, battery_now_kwh, cons_kwh_per_km, 'distance', stations)
        
        results = []
        
        if time_result[0] is not None:
            results.append({
                'mode': 'time',
                'legs': time_result[0],
                'stops': time_result[1],
                'drive_min': time_result[2],
                'charge_min': time_result[3],
                'total_min': time_result[4],
                'distance_km': sum(l['distance_km'] for l in time_result[0])
            })
        
        if dist_result[0] is not None:
            results.append({
                'mode': 'distance',
                'legs': dist_result[0],
                'stops': dist_result[1],
                'drive_min': dist_result[2],
                'charge_min': dist_result[3],
                'total_min': dist_result[4],
                'distance_km': sum(l['distance_km'] for l in dist_result[0])
            })
        
        if not results:
            return None, "Không tìm được lộ trình nào."
        
        # Sort by total_min to get fastest option, then by distance for tie-breaking
        results_sorted = sorted(results, key=lambda x: (x['total_min'], x['distance_km']))
        
        # Return top 2 or all available
        return results_sorted[:2], None
    else:
        # Single mode (backward compatibility)
        result = plan_ev_route_single(start, goal, battery_now_kwh, cons_kwh_per_km, mode, stations)
        if result[0] is None:
            return None, result[4]
        
        return [{
            'mode': mode,
            'legs': result[0],
            'stops': result[1],
            'drive_min': result[2],
            'charge_min': result[3],
            'total_min': result[4],
            'distance_km': sum(l['distance_km'] for l in result[0])
        }], None


def simulate_ev(route, battery_kwh, cons_kwh_per_km):
    """Legacy function for CLI"""
    pass
