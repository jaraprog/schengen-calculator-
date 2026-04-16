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


if __name__ == "__main__":
    app.run(debug=True)
