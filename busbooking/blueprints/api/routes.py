from datetime import datetime, timezone

from flask import Blueprint, jsonify

from extentions import db
from models.trip import Trip
from models.seat_availability import SeatAvailability


api_bp = Blueprint("api", __name__, url_prefix="/api")


def serialize_trip(trip):
    return {
        "id": trip.id,
        "origin": trip.route.origin,
        "destination": trip.route.destination,
        "departure_time": trip.departure_time.isoformat(),
        "arrival_time": trip.arrival_time.isoformat(),
        "price": str(trip.price),
        "status": trip.status,
        "bus": trip.bus.registration_number,
    }


@api_bp.route("/trips")
def trips():
    trips = Trip.query.filter(
        Trip.status == "scheduled",
        Trip.departure_time >= datetime.now(timezone.utc),
    ).order_by(Trip.departure_time.asc()).all()
    return jsonify([serialize_trip(trip) for trip in trips])


@api_bp.route("/trips/<int:trip_id>")
def trip_detail(trip_id):
    trip = db_get_or_404(Trip, trip_id)
    return jsonify(serialize_trip(trip))


@api_bp.route("/trips/<int:trip_id>/availability")
def availability(trip_id):
    trip = db_get_or_404(Trip, trip_id)
    rows = SeatAvailability.query.filter_by(trip_id=trip.id).join(
        SeatAvailability.seat
    ).all()

    return jsonify([
        {
            "seat_availability_id": row.id,
            "seat_number": row.seat.seat_number,
            "seat_type": row.seat.seat_type,
            "status": row.status,
        }
        for row in rows
    ])


def db_get_or_404(model, object_id):
    from flask import abort

    result = db.session.get(model, object_id)
    if result is None:
        abort(404)
    return result
