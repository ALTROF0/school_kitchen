from datetime import datetime, timezone

from flask import Blueprint, render_template, request
from sqlalchemy import func

from extentions import db
from models.route import Route
from models.seat_availability import SeatAvailability
from models.trip import Trip


main_bp = Blueprint("main", __name__)


@main_bp.route("/")
def home():
    upcoming_trips = Trip.query.filter(
        Trip.status == "scheduled",
        Trip.departure_time >= datetime.now(timezone.utc),
    ).order_by(Trip.departure_time.asc()).limit(20).all()
    return render_template("index.html", trips=upcoming_trips)


@main_bp.route("/search")
def search():
    origin = request.args.get("origin", "").strip()[:100]
    destination = request.args.get("destination", "").strip()[:100]

    query = Trip.query.join(Trip.route).filter(
        Trip.status == "scheduled",
        Trip.departure_time >= datetime.now(timezone.utc),
    )

    if origin:
        query = query.filter(func.lower(Route.origin).contains(origin.casefold(), autoescape=True))
    if destination:
        query = query.filter(
            func.lower(Route.destination).contains(destination.casefold(), autoescape=True)
        )

    trips = query.order_by(Trip.departure_time.asc()).limit(100).all()
    availability_counts = {}
    if trips:
        availability_counts = dict(
            db.session.execute(
                db.select(
                    SeatAvailability.trip_id,
                    func.count(SeatAvailability.id),
                )
                .where(
                    SeatAvailability.trip_id.in_([trip.id for trip in trips]),
                    SeatAvailability.status == "available",
                )
                .group_by(SeatAvailability.trip_id)
            ).all()
        )
    locations = [
        row[0]
        for row in db.session.execute(
            db.select(Route.origin)
            .union(db.select(Route.destination))
            .order_by(Route.origin)
        ).all()
    ]
    return render_template(
        "trips/search.html",
        trips=trips,
        origin=origin,
        destination=destination,
        availability_counts=availability_counts,
        locations=locations,
    )


@main_bp.route("/trips/<int:trip_id>")
def trip_detail(trip_id):
    trip = db_get_or_404(Trip, trip_id)
    return render_template("trips/detail.html", trip=trip)


def db_get_or_404(model, object_id):
    from flask import abort

    result = db.session.get(model, object_id)
    if result is None:
        abort(404)
    return result
