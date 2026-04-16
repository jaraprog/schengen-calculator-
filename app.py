from flask import Flask, render_template, request, jsonify
from datetime import date, timedelta

app = Flask(__name__)

SCHENGEN_COUNTRIES = {
    "Austria", "Belgium", "Croatia", "Czech Republic", "Denmark",
    "Estonia", "Finland", "France", "Germany", "Greece", "Hungary",
    "Iceland", "Italy", "Latvia", "Liechtenstein", "Lithuania",
    "Luxembourg", "Malta", "Netherlands", "Norway", "Poland",
    "Portugal", "Slovakia", "Slovenia", "Spain", "Sweden", "Switzerland",
}

NON_SCHENGEN_COUNTRIES = sorted([
    "Albania", "Andorra", "Armenia", "Azerbaijan", "Belarus",
    "Bosnia and Herzegovina", "Canada", "China", "Georgia",
    "Ireland", "Japan", "Kosovo", "Moldova", "Monaco",
    "Montenegro", "Morocco", "North Macedonia", "Russia",
    "San Marino", "Serbia", "Turkey", "Ukraine",
    "United Kingdom", "United States", "Vatican City",
])


@app.route("/")
def index():
    return render_template(
        "index.html",
        schengen_countries=sorted(SCHENGEN_COUNTRIES),
        non_schengen_countries=NON_SCHENGEN_COUNTRIES,
    )


@app.route("/calculate", methods=["POST"])
def calculate():
    data = request.get_json()
    trips = data.get("trips", [])

    today = date.today()
    window_start = today - timedelta(days=179)  # 180-day window, inclusive

    total_days = 0
    processed = []

    for trip in trips:
        try:
            arrival = date.fromisoformat(trip["arrival"])
            departure = date.fromisoformat(trip["departure"])
        except (KeyError, ValueError):
            continue

        if departure < arrival:
            continue

        country = trip.get("country", "")
        is_schengen = country in SCHENGEN_COUNTRIES
        trip_duration = (departure - arrival).days + 1

        days_in_window = 0
        if is_schengen:
            overlap_start = max(arrival, window_start)
            overlap_end = min(departure, today)
            if overlap_end >= overlap_start:
                days_in_window = (overlap_end - overlap_start).days + 1
                total_days += days_in_window

        processed.append({
            "id": trip.get("id"),
            "country": country,
            "arrival": trip["arrival"],
            "departure": trip["departure"],
            "is_schengen": is_schengen,
            "trip_duration": trip_duration,
            "days_in_window": days_in_window,
        })

    # Sort trips by arrival date descending
    processed.sort(key=lambda t: t["arrival"], reverse=True)

    days_remaining = 90 - total_days
    if total_days > 90:
        status = "over"
    elif total_days >= 75:
        status = "warning"
    else:
        status = "ok"

    return jsonify({
        "total_days": total_days,
        "days_remaining": max(0, days_remaining),
        "days_over": max(0, total_days - 90),
        "status": status,
        "window_start": window_start.isoformat(),
        "window_end": today.isoformat(),
        "trips": processed,
    })


@app.route("/plan", methods=["POST"])
def plan():
    data = request.get_json()
    past_trips = data.get("past_trips", [])
    planned_trips = data.get("planned_trips", [])

    def parse_trip(trip):
        try:
            arrival = date.fromisoformat(trip["arrival"])
            departure = date.fromisoformat(trip["departure"])
            if departure < arrival:
                return None
            return arrival, departure, trip.get("country", "")
        except (KeyError, ValueError):
            return None

    def schengen_overlap(arrival, departure, window_start, window_end):
        ov_s = max(arrival, window_start)
        ov_e = min(departure, window_end)
        return (ov_e - ov_s).days + 1 if ov_e >= ov_s else 0

    results = []

    for i, planned in enumerate(planned_trips):
        parsed = parse_trip(planned)
        if parsed is None:
            continue
        p_arrival, p_departure, p_country = parsed
        is_schengen = p_country in SCHENGEN_COUNTRIES
        trip_duration = (p_departure - p_arrival).days + 1

        arr_window_start = p_arrival - timedelta(days=179)
        dep_window_start = p_departure - timedelta(days=179)

        days_on_arrival = 0
        days_after_trip = 0

        for trip in past_trips:
            parsed_t = parse_trip(trip)
            if parsed_t is None:
                continue
            t_arr, t_dep, t_country = parsed_t
            if t_country not in SCHENGEN_COUNTRIES:
                continue
            days_on_arrival += schengen_overlap(t_arr, t_dep, arr_window_start, p_arrival)
            days_after_trip += schengen_overlap(t_arr, t_dep, dep_window_start, p_departure)

        for j, other in enumerate(planned_trips):
            if j == i:
                continue
            parsed_o = parse_trip(other)
            if parsed_o is None:
                continue
            o_arr, o_dep, o_country = parsed_o
            if o_country not in SCHENGEN_COUNTRIES:
                continue
            days_on_arrival += schengen_overlap(o_arr, o_dep, arr_window_start, p_arrival)
            days_after_trip += schengen_overlap(o_arr, o_dep, dep_window_start, p_departure)

        if is_schengen:
            days_after_trip += schengen_overlap(p_arrival, p_departure, dep_window_start, p_departure)

        if days_after_trip > 90:
            status = "over"
        elif days_after_trip >= 75:
            status = "warning"
        else:
            status = "ok"

        results.append({
            "id": planned.get("id"),
            "country": p_country,
            "arrival": planned["arrival"],
            "departure": planned["departure"],
            "is_schengen": is_schengen,
            "trip_duration": trip_duration,
            "days_on_arrival": days_on_arrival,
            "days_after_trip": days_after_trip,
            "days_remaining_after": max(0, 90 - days_after_trip),
            "status": status,
        })

    results.sort(key=lambda t: t["arrival"])
    return jsonify({"planned_trips": results})


@app.route("/forecast", methods=["POST"])
def forecast():
    data = request.get_json()
    past_trips = data.get("past_trips", [])
    planned_trips = data.get("planned_trips", [])

    try:
        effective_date = date.fromisoformat(data["effective_date"])
    except (KeyError, ValueError, TypeError):
        effective_date = date.today()

    window_start = effective_date - timedelta(days=179)

    def schengen_overlap(arrival, departure):
        ov_s = max(arrival, window_start)
        ov_e = min(departure, effective_date)
        return (ov_e - ov_s).days + 1 if ov_e >= ov_s else 0

    total_days = 0
    for trip in past_trips + planned_trips:
        try:
            arrival = date.fromisoformat(trip["arrival"])
            departure = date.fromisoformat(trip["departure"])
        except (KeyError, ValueError):
            continue
        if trip.get("country", "") in SCHENGEN_COUNTRIES:
            total_days += schengen_overlap(arrival, departure)

    days_remaining = 90 - total_days
    if total_days > 90:
        status = "over"
    elif total_days >= 75:
        status = "warning"
    else:
        status = "ok"

    return jsonify({
        "effective_date": effective_date.isoformat(),
        "window_start": window_start.isoformat(),
        "total_days": total_days,
        "days_remaining": max(0, days_remaining),
        "days_over": max(0, total_days - 90),
        "status": status,
    })


if __name__ == "__main__":
    app.run(debug=True)
