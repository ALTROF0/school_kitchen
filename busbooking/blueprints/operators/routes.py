import logging
import os
import secrets
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    send_from_directory,
    url_for,
)
from flask_login import current_user, login_required
from sqlalchemy import func
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.datastructures import FileStorage

from extentions import db
from models.booking import Booking
from models.bus import Bus
from models.operator import Operator
from models.route import Route
from models.seat import Seat
from models.seat_availability import SeatAvailability
from models.trip import Trip
from models.user import User


operator_bp = Blueprint("operator", __name__, url_prefix="/operator")
logger = logging.getLogger(__name__)


def _current_operator():
    if not current_user.is_authenticated or current_user.role != "operator":
        abort(403)
    operator = current_user.operator
    if operator is None or operator.approval_status != "approved":
        abort(403)
    return operator


def _parse_utc_datetime(value):
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _validated_image_upload(upload: FileStorage):
    if not upload.filename:
        return None
    extension = os.path.splitext(upload.filename)[1].lower()
    signatures = {
        ".jpg": lambda data: data.startswith(b"\xff\xd8\xff"),
        ".jpeg": lambda data: data.startswith(b"\xff\xd8\xff"),
        ".png": lambda data: data.startswith(b"\x89PNG\r\n\x1a\n"),
        ".webp": lambda data: data.startswith(b"RIFF") and data[8:12] == b"WEBP",
    }
    if extension not in signatures:
        raise ValueError("Upload a JPG, PNG, or WebP image.")
    data = upload.stream.read(5 * 1024 * 1024 + 1)
    if len(data) > 5 * 1024 * 1024:
        raise ValueError("Bus images must be 5 MB or smaller.")
    if not data or not signatures[extension](data):
        raise ValueError("The uploaded file does not match a supported image format.")
    return extension, data


def _save_bus_image(upload: FileStorage):
    validated = _validated_image_upload(upload)
    if validated is None:
        return None
    extension, data = validated
    filename = f"{secrets.token_hex(16)}{extension}"
    directory = current_app.config["BUS_UPLOAD_FOLDER"]
    os.makedirs(directory, exist_ok=True)
    with open(os.path.join(directory, filename), "xb") as image_file:
        image_file.write(data)
    return filename


def _remove_bus_image(filename):
    if not filename:
        return
    path = os.path.join(current_app.config["BUS_UPLOAD_FOLDER"], filename)
    try:
        os.remove(path)
    except FileNotFoundError:
        pass
    except OSError:
        logger.exception("Could not remove old bus image %s", filename)


@operator_bp.get("/")
@login_required
def dashboard():
    operator = _current_operator()
    buses = Bus.query.filter_by(operator_id=operator.id).order_by(Bus.name.asc()).all()
    trips = (
        Trip.query.join(Trip.bus)
        .filter(Bus.operator_id == operator.id)
        .order_by(Trip.departure_time.desc())
        .all()
    )
    bookings = (
        Booking.query.join(Booking.trip)
        .join(Trip.bus)
        .filter(Bus.operator_id == operator.id)
        .order_by(Booking.created_at.desc())
        .limit(50)
        .all()
    )
    return render_template(
        "operators/dashboard.html",
        operator=operator,
        buses=buses,
        trips=trips,
        bookings=bookings,
    )


@operator_bp.route("/settings", methods=["GET", "POST"])
@login_required
def settings():
    operator = _current_operator()
    form = {
        "company_name": request.form.get("company_name", operator.company_name).strip(),
        "registration_number": request.form.get(
            "registration_number", operator.registration_number
        ).strip().upper(),
        "phone": request.form.get("phone", operator.phone or "").strip(),
        "email": request.form.get("email", operator.user.email).strip().lower(),
    }
    if request.method == "POST":
        if not form["company_name"] or not form["registration_number"] or not form["email"]:
            flash("Company name, registration number, and account email are required.", "danger")
        elif (
            len(form["company_name"]) > 120
            or len(form["registration_number"]) > 80
            or len(form["phone"]) > 30
            or len(form["email"]) > 120
            or "@" not in form["email"]
        ):
            flash("Check the company settings; one or more values are invalid or too long.", "danger")
        elif Operator.query.filter(
            func.lower(Operator.registration_number) == form["registration_number"].lower(),
            Operator.id != operator.id,
        ).first():
            flash("That company registration number is already in use.", "danger")
        elif User.query.filter(
            func.lower(User.email) == form["email"],
            User.id != current_user.id,
        ).first():
            flash("That account email is already in use.", "danger")
        else:
            operator.company_name = form["company_name"]
            operator.registration_number = form["registration_number"]
            operator.phone = form["phone"] or None
            current_user.email = form["email"]
            try:
                db.session.commit()
            except SQLAlchemyError:
                db.session.rollback()
                logger.exception("Could not update operator settings for %s", operator.id)
                flash("Company settings could not be saved.", "danger")
            else:
                flash("Company settings updated.", "success")
                return redirect(url_for("operator.settings"))
    return render_template("operators/settings.html", operator=operator, form=form)


@operator_bp.route("/buses/<int:bus_id>", methods=["GET", "POST"])
@login_required
def edit_bus(bus_id):
    operator = _current_operator()
    bus = Bus.query.filter_by(id=bus_id, operator_id=operator.id).first_or_404()
    form = {
        "name": request.form.get("name", bus.name).strip(),
        "registration_number": request.form.get(
            "registration_number", bus.registration_number
        ).strip().upper(),
        "model": request.form.get("model", bus.model or "").strip(),
    }
    if request.method == "POST":
        image_filename = None
        remove_image = request.form.get("remove_image") == "1"
        try:
            upload = request.files.get("vehicle_image")
            if upload and upload.filename:
                image_filename = _save_bus_image(upload)
        except ValueError as error:
            flash(str(error), "danger")
        except OSError:
            logger.exception("Could not store uploaded vehicle image for bus %s", bus.id)
            flash("The image could not be stored. Check the server's upload directory.", "danger")
        else:
            duplicate = Bus.query.filter(
                func.lower(Bus.registration_number) == form["registration_number"].lower(),
                Bus.id != bus.id,
            ).first()
            if not form["name"] or not form["registration_number"]:
                flash("Bus name and registration number are required.", "danger")
            elif len(form["name"]) > 100 or len(form["registration_number"]) > 30 or len(form["model"]) > 100:
                flash("One or more bus fields exceed the allowed length.", "danger")
            elif duplicate:
                flash("Another bus already uses that registration number.", "danger")
            else:
                old_image = bus.vehicle_image_filename
                bus.name = form["name"]
                bus.registration_number = form["registration_number"]
                bus.model = form["model"] or None
                if image_filename:
                    bus.vehicle_image_filename = image_filename
                elif remove_image:
                    bus.vehicle_image_filename = None
                try:
                    db.session.commit()
                except SQLAlchemyError:
                    db.session.rollback()
                    if image_filename:
                        _remove_bus_image(image_filename)
                    logger.exception("Could not update bus %s", bus.id)
                    flash("Bus settings could not be saved.", "danger")
                else:
                    if image_filename or remove_image:
                        _remove_bus_image(old_image)
                    flash("Bus settings updated.", "success")
                    return redirect(url_for("operator.edit_bus", bus_id=bus.id))
        if image_filename:
            _remove_bus_image(image_filename)
    return render_template("operators/edit_bus.html", bus=bus, form=form)


@operator_bp.get("/buses/<int:bus_id>/image")
def bus_image(bus_id):
    bus = db.session.get(Bus, bus_id)
    if bus is None or not bus.vehicle_image_filename:
        abort(404)
    return send_from_directory(
        current_app.config["BUS_UPLOAD_FOLDER"],
        bus.vehicle_image_filename,
        max_age=3600,
    )


@operator_bp.route("/buses/new", methods=["GET", "POST"])
@login_required
def new_bus():
    operator = _current_operator()
    form = {
        "registration_number": request.form.get("registration_number", "").strip().upper(),
        "name": request.form.get("name", "").strip(),
        "model": request.form.get("model", "").strip(),
        "capacity": request.form.get("capacity", "").strip(),
    }

    if request.method == "POST":
        try:
            capacity = int(form["capacity"])
        except ValueError:
            capacity = 0

        if not form["registration_number"] or not form["name"]:
            flash("Registration number and bus name are required.", "danger")
        elif len(form["registration_number"]) > 30 or len(form["name"]) > 100 or len(form["model"]) > 100:
            flash("One or more bus fields exceed the allowed length.", "danger")
        elif capacity < 1 or capacity > 100:
            flash("Capacity must be between 1 and 100 seats.", "danger")
        elif Bus.query.filter(func.lower(Bus.registration_number) == form["registration_number"].lower()).first():
            flash("A bus with that registration number already exists.", "danger")
        else:
            bus = Bus(
                operator_id=operator.id,
                registration_number=form["registration_number"],
                name=form["name"],
                model=form["model"] or None,
                capacity=capacity,
                status="active",
            )
            bus.seats = [
                Seat(seat_number=str(number), seat_type="standard")
                for number in range(1, capacity + 1)
            ]
            db.session.add(bus)
            try:
                db.session.commit()
            except SQLAlchemyError:
                db.session.rollback()
                logger.exception("Could not create bus for operator %s", operator.id)
                flash("The bus could not be saved. Check its registration number and try again.", "danger")
            else:
                flash(f"{bus.name} was added with {capacity} seats.", "success")
                return redirect(url_for("operator.dashboard"))

    return render_template("operators/new_bus.html", form=form)


@operator_bp.route("/routes/new", methods=["GET", "POST"])
@login_required
def new_route():
    _current_operator()
    form = {
        "origin": request.form.get("origin", "").strip(),
        "destination": request.form.get("destination", "").strip(),
        "distance_km": request.form.get("distance_km", "").strip(),
        "estimated_duration_minutes": request.form.get("estimated_duration_minutes", "").strip(),
    }

    if request.method == "POST":
        if not form["origin"] or not form["destination"]:
            flash("Origin and destination are required.", "danger")
        elif form["origin"].casefold() == form["destination"].casefold():
            flash("Origin and destination must be different.", "danger")
        elif len(form["origin"]) > 100 or len(form["destination"]) > 100:
            flash("Location names must be 100 characters or fewer.", "danger")
        else:
            try:
                distance = Decimal(form["distance_km"]) if form["distance_km"] else None
                duration = int(form["estimated_duration_minutes"]) if form["estimated_duration_minutes"] else None
            except (InvalidOperation, ValueError):
                flash("Enter a valid distance and estimated duration.", "danger")
            else:
                if distance is not None and (not distance.is_finite() or distance <= 0):
                    flash("Distance must be a positive number.", "danger")
                elif duration is not None and duration <= 0:
                    flash("Estimated duration must be a positive number of minutes.", "danger")
                elif Route.query.filter(
                    func.lower(Route.origin) == form["origin"].lower(),
                    func.lower(Route.destination) == form["destination"].lower(),
                ).first():
                    flash("That route already exists.", "danger")
                else:
                    route = Route(
                        origin=form["origin"],
                        destination=form["destination"],
                        distance_km=distance,
                        estimated_duration_minutes=duration,
                    )
                    db.session.add(route)
                    try:
                        db.session.commit()
                    except SQLAlchemyError:
                        db.session.rollback()
                        logger.exception("Could not create route %s to %s", form["origin"], form["destination"])
                        flash("The route could not be saved. It may already exist.", "danger")
                    else:
                        flash("Route added. It is now available when scheduling a trip.", "success")
                        return redirect(url_for("operator.dashboard"))

    return render_template("operators/new_route.html", form=form)


@operator_bp.route("/trips/new", methods=["GET", "POST"])
@login_required
def new_trip():
    operator = _current_operator()
    buses = (
        Bus.query.filter_by(operator_id=operator.id, status="active")
        .order_by(Bus.name.asc())
        .all()
    )
    routes = Route.query.order_by(Route.origin.asc(), Route.destination.asc()).all()
    form = {
        "bus_id": request.form.get("bus_id", ""),
        "route_id": request.form.get("route_id", ""),
        "departure_time": request.form.get("departure_time", ""),
        "arrival_time": request.form.get("arrival_time", ""),
        "price": request.form.get("price", "").strip(),
    }

    if request.method == "POST":
        try:
            bus_id = int(form["bus_id"])
            route_id = int(form["route_id"])
            departure = _parse_utc_datetime(form["departure_time"])
            arrival = _parse_utc_datetime(form["arrival_time"])
            price = Decimal(form["price"])
        except (ValueError, InvalidOperation):
            flash("Enter a valid bus, route, schedule, and fare.", "danger")
        else:
            bus = db.session.get(Bus, bus_id)
            route = db.session.get(Route, route_id)
            if bus is None or bus.operator_id != operator.id or bus.status != "active":
                flash("Choose an active bus owned by your company.", "danger")
            elif route is None:
                flash("Choose a valid route.", "danger")
            elif not bus.seats:
                flash("This bus has no seats. Add a bus with seat capacity before scheduling it.", "danger")
            elif departure <= datetime.now(timezone.utc):
                flash("Departure must be in the future (times are entered in UTC).", "danger")
            elif arrival <= departure:
                flash("Arrival must be after departure.", "danger")
            elif not price.is_finite() or price <= 0:
                flash("Fare must be greater than zero.", "danger")
            else:
                trip = Trip(
                    bus=bus,
                    route=route,
                    departure_time=departure,
                    arrival_time=arrival,
                    price=price,
                    status="scheduled",
                )
                trip.seat_availability = [
                    SeatAvailability(seat=seat, status="available")
                    for seat in bus.seats
                    if seat.is_active
                ]
                db.session.add(trip)
                try:
                    db.session.commit()
                except SQLAlchemyError:
                    db.session.rollback()
                    logger.exception("Could not create trip for operator %s", operator.id)
                    flash("The trip could not be saved. Please review the schedule and try again.", "danger")
                else:
                    flash("Trip scheduled and seats opened for booking.", "success")
                    return redirect(url_for("operator.dashboard"))

    return render_template("operators/new_trip.html", buses=buses, routes=routes, form=form)


@operator_bp.get("/trips/<int:trip_id>/bookings")
@login_required
def trip_bookings(trip_id):
    operator = _current_operator()
    trip = (
        Trip.query.join(Trip.bus)
        .filter(Trip.id == trip_id, Bus.operator_id == operator.id)
        .first_or_404()
    )
    bookings = (
        Booking.query.filter_by(trip_id=trip.id)
        .order_by(Booking.created_at.asc())
        .all()
    )
    return render_template("operators/trip_bookings.html", trip=trip, bookings=bookings)
