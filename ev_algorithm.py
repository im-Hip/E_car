# ev_algorithm.py
from osrm_route import get_osrm_route
from stations import top_k_stations_by_route_distance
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


def plan_ev_route(start, goal, battery_now_kwh, cons_kwh_per_km):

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
    # 2) Chọn top-3 trạm gần tuyến A→B (không gọi OSRM)
    ###########################################
    top_candidates = top_k_stations_by_route_distance(route_ab, k=3)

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

    for stop_index in range(6):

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
        # 3b) CHỌN TRẠM TỐI ƯU dựa trên top-3
        ###########################################
        best = None
        best_time = float("inf")

        for s, approx_dist_km in top_candidates:

            # B1: ước lượng năng lượng để tới trạm (KHÔNG gọi OSRM)
            e_cs_approx = energy_for_distance_kwh(approx_dist_km, cons_kwh_per_km)

            # Nếu pin không đủ để tới trạm → bỏ
            if battery < e_cs_approx:
                continue

            # B2: Giờ mới gọi OSRM chính xác cho CURRENT → trạm S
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

            # B4: Lượng cần sạc
            charge_needed = max(0, e_sg + MIN_SAFE_SOC_KWH - energy_after_reach)
            charge_needed = min(charge_needed, BATTERY_CAPACITY_KWH - energy_after_reach)

            charge_min = charge_time_minutes(charge_needed, s["power"])

            # B5: Tổng thời gian
            total_time_if_s = dur_cs_min + charge_min + dur_sg_min

            if total_time_if_s < best_time:
                best_time = total_time_if_s
                best = {
                    "station": s,
                    "route_cs": route_cs,
                    "dist_cs_km": dist_cs_km,
                    "dur_cs_min": dur_cs_min,
                    "energy_after_reach": energy_after_reach,
                    "charge_kwh": charge_needed,
                    "charge_min": charge_min
                }

        if best is None:
            return None, None, None, None, "Pin quá thấp – không thể tới trạm nào."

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
