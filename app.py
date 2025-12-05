# app.py
from flask import Flask, render_template, request
from ev_algorithm import plan_ev_route
from map_renderer import render_map_from_legs

app = Flask(__name__)

@app.route("/", methods=["GET", "POST"])
def index():
    result = None
    if request.method == "POST":
        try:
            latA = float(request.form['latA'])
            lonA = float(request.form['lonA'])
            latB = float(request.form['latB'])
            lonB = float(request.form['lonB'])
            cons_100 = float(request.form['consumption'])
            battery = float(request.form['battery'])

            cons_km = cons_100 / 100.0

            legs, stops, drive_min, charge_min, total_min = plan_ev_route((latA, lonA), (latB, lonB), battery, cons_km)

            if legs is None:
                result = {'error': True, 'message': charge_min}  # charge_min carries error string in failure
            else:
                # render map
                render_map_from_legs(legs, stops)
                actions = []
                for st in stops:
                    actions.append(f"Sạc tại {st['station']['name']} +{st['charge_kwh']:.1f} kWh (~{st['charge_min']:.1f} phút)")
                for leg in legs:
                    actions.append(f"Lái {leg['distance_km']:.2f} km (~{leg['drive_min']:.1f} phút)")

                result = {
                    'error': False,
                    'distance': round(sum(l['distance_km'] for l in legs),2),
                    'drive_time': round(drive_min,1),
                    'charge_time': round(charge_min,1),
                    'total_time': round(total_min,1),
                    'actions': actions
                }

        except Exception as e:
            result = {'error': True, 'message': str(e)}

    return render_template('index.html', result=result)

if __name__ == "__main__":
    app.run(debug=True)
