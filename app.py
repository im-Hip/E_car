# app.py
from flask import Flask, render_template, request, redirect, jsonify
from ev_algorithm import plan_ev_route
from map_renderer import render_map_from_legs, render_default_map
from stations import load_stations, add_station, update_station, delete_station

app = Flask(__name__)

# Render default map on startup
render_default_map()

@app.route("/", methods=["GET", "POST"])
def index():
    result = None
    # Always render default map (updated with latest stations)
    render_default_map()
    
    if request.method == "POST":
        try:
            latA = float(request.form['latA'])
            lonA = float(request.form['lonA'])
            latB = float(request.form['latB'])
            lonB = float(request.form['lonB'])
            cons_100 = float(request.form['consumption'])
            battery = float(request.form['battery'])

            cons_km = cons_100 / 100.0

            results, error = plan_ev_route((latA, lonA), (latB, lonB), battery, cons_km, mode='both')

            if error:
                result = {'error': True, 'message': error}
            elif results is None:
                result = {'error': True, 'message': 'Không tìm được lộ trình nào.'}
            else:
                # Format results for display
                formatted_results = []
                for route_result in results:
                    actions = []
                    for st in route_result['stops']:
                        actions.append(f"Sạc tại {st['station']['name']} +{st['charge_kwh']:.1f} kWh (~{st['charge_min']:.1f} phút)")
                    for leg in route_result['legs']:
                        actions.append(f"Lái {leg['distance_km']:.2f} km (~{leg['drive_min']:.1f} phút)")
                    
                    mode_label = "⏱️ Tổng thời gian ít nhất" if route_result['mode'] == 'time' else "📏 Quãng đường ngắn nhất"
                    
                    formatted_results.append({
                        'mode': route_result['mode'],
                        'mode_label': mode_label,
                        'distance': round(route_result['distance_km'], 2),
                        'drive_time': round(route_result['drive_min'], 1),
                        'charge_time': round(route_result['charge_min'], 1),
                        'total_time': round(route_result['total_min'], 1),
                        'actions': actions,
                        'legs': route_result['legs'],
                        'stops': route_result['stops']
                    })
                
                # Render only the best route map
                if len(formatted_results) > 0:
                    render_map_from_legs(formatted_results[0]['legs'], formatted_results[0]['stops'], output_file='static/ev_route_map_1.html')
                
                result = {
                    'error': False,
                    'routes': formatted_results
                }

        except Exception as e:
            result = {'error': True, 'message': str(e)}

    return render_template('index.html', result=result)

@app.route("/stations", methods=["GET", "POST"])
def manage_stations():
    """Manage charging stations"""
    stations = load_stations()
    message = None
    
    if request.method == "POST":
        action = request.form.get('action')
        
        if action == "add":
            try:
                name = request.form['name']
                lat = float(request.form['lat'])
                lon = float(request.form['lon'])
                power = float(request.form['power'])
                add_station(name, lat, lon, power)
                message = f"✅ Thêm trạm '{name}' thành công!"
            except Exception as e:
                message = f"❌ Lỗi: {str(e)}"
        
        elif action == "update":
            try:
                index = int(request.form['index'])
                name = request.form['name']
                lat = float(request.form['lat'])
                lon = float(request.form['lon'])
                power = float(request.form['power'])
                if update_station(index, name, lat, lon, power):
                    message = f"✅ Cập nhật trạm '{name}' thành công!"
                else:
                    message = "❌ Trạm không tồn tại!"
            except Exception as e:
                message = f"❌ Lỗi: {str(e)}"
        
        elif action == "delete":
            try:
                index = int(request.form['index'])
                old_name = stations[index]['name']
                if delete_station(index):
                    message = f"✅ Xóa trạm '{old_name}' thành công!"
                else:
                    message = "❌ Trạm không tồn tại!"
            except Exception as e:
                message = f"❌ Lỗi: {str(e)}"
        
        # Reload stations after modification
        stations = load_stations()
    
    return render_template('stations.html', stations=stations, message=message)

if __name__ == "__main__":
    app.run(debug=True)
