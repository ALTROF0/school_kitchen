from datetime import datetime, timedelta, timezone


def seed_demo_data(app):
    from extentions import db
    from models import (
        Booking, Bus, Operator, Passenger, Payment, Route, Seat,
        SeatAvailability, Ticket, Trip, User,
    )

    with app.app_context():
        db.drop_all()
        db.create_all()

        operator_user = User(username="quickcoach", email="ops@quickcoach.example", role="operator")
        operator_user.set_password("OperatorPass123!")

        passenger_user = User(username="jane", email="jane@example.com", role="passenger")
        passenger_user.set_password("PassengerPass123!")

        operator = Operator(
            company_name="QuickCoach",
            registration_number="QC-2026",
            phone="+123456789",
        )
        operator_user.operator = operator

        passenger = Passenger(full_name="Jane Doe", phone="+198765432")
        passenger_user.passenger = passenger

        bus = Bus(
            operator=operator,
            registration_number="KCA-123A",
            name="QuickCoach 12",
            model="Coaster",
            capacity=2,
            status="active",
        )

        seats = [
            Seat(bus=bus, seat_number="1A", seat_type="window"),
            Seat(bus=bus, seat_number="1B", seat_type="aisle"),
        ]

        route = Route(
            origin="Nairobi",
            destination="Mombasa",
            distance_km=485.00,
            estimated_duration_minutes=480,
        )

        departure = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(days=1)
        trip = Trip(
            route=route,
            bus=bus,
            departure_time=departure,
            arrival_time=departure + timedelta(hours=8),
            price=2500.00,
            status="scheduled",
        )

        availability = [
            SeatAvailability(trip=trip, seat=seat, status="available")
            for seat in seats
        ]

        db.session.add_all([operator_user, passenger_user, route, trip, *availability])
        db.session.commit()

        chosen_seat = seats[0]
        chosen_availability = db.session.execute(
            db.select(SeatAvailability).where(
                SeatAvailability.trip_id == trip.id,
                SeatAvailability.seat_id == chosen_seat.id,
            )
        ).scalar_one()

        booking = Booking(
            passenger=passenger,
            trip=trip,
            seat=chosen_seat,
            total_amount=trip.price,
            status="confirmed",
        )
        chosen_availability.status = "reserved"

        payment = Payment(
            booking=booking,
            amount=trip.price,
            method="mobile_money",
            status="pending",
        )
        payment.mark_paid("TXN-DEMO-001")

        ticket = Ticket(booking=booking, status="issued")
        db.session.add_all([booking, payment, ticket])
        db.session.commit()

        return (
            "Demo data created: quickcoach/OperatorPass123! and "
            "jane/PassengerPass123!"
        )


def add_demo_trips(app):
    """Add repeatable demo fleet and departure inventory without deleting existing data."""
    from extentions import db
    from models import Bus, Operator, Route, Seat, SeatAvailability, Trip, User

    demo_buses = (
        ("QC-DEMO-201", "QuickCoach Explorer", "Volvo B8R", 12),
        ("QC-DEMO-202", "QuickCoach Coastliner", "Scania K-series", 16),
        ("QC-DEMO-203", "QuickCoach Lakeside", "Isuzu Journey", 12),
        ("QC-DEMO-204", "QuickCoach Highlander", "Mercedes-Benz Tourismo", 20),
    )
    demo_routes = (
        ("Nairobi", "Nakuru", 160, 180),
        ("Nairobi", "Kisumu", 345, 360),
        ("Nakuru", "Nairobi", 160, 180),
        ("Mombasa", "Nairobi", 485, 480),
    )
    departures = (
        ("QC-DEMO-201", "Nairobi", "Nakuru", 1, 7, 30, 1200),
        ("QC-DEMO-201", "Nairobi", "Nakuru", 3, 7, 30, 1200),
        ("QC-DEMO-202", "Nairobi", "Kisumu", 1, 8, 0, 1800),
        ("QC-DEMO-202", "Nairobi", "Kisumu", 4, 8, 0, 1800),
        ("QC-DEMO-203", "Nakuru", "Nairobi", 2, 9, 15, 1200),
        ("QC-DEMO-204", "Mombasa", "Nairobi", 2, 19, 0, 2500),
        ("QC-DEMO-204", "Mombasa", "Nairobi", 5, 19, 0, 2500),
    )

    with app.app_context():
        operator_user = User.query.filter_by(username="quickcoach").first()
        if operator_user is None or operator_user.operator is None:
            raise RuntimeError(
                "The demo operator is missing. Run `flask seed-demo` on a disposable database first."
            )
        operator = operator_user.operator
        route_lookup = {
            (route.origin.casefold(), route.destination.casefold()): route
            for route in Route.query.all()
        }
        created_routes = 0
        for origin, destination, distance, duration in demo_routes:
            key = (origin.casefold(), destination.casefold())
            if key not in route_lookup:
                route = Route(
                    origin=origin,
                    destination=destination,
                    distance_km=distance,
                    estimated_duration_minutes=duration,
                )
                db.session.add(route)
                route_lookup[key] = route
                created_routes += 1

        bus_lookup = {}
        created_buses = 0
        for registration_number, name, model, capacity in demo_buses:
            bus = Bus.query.filter_by(registration_number=registration_number).first()
            if bus is None:
                bus = Bus(
                    operator=operator,
                    registration_number=registration_number,
                    name=name,
                    model=model,
                    capacity=capacity,
                    status="active",
                )
                bus.seats = [
                    Seat(seat_number=str(number), seat_type="standard")
                    for number in range(1, capacity + 1)
                ]
                db.session.add(bus)
                created_buses += 1
            elif bus.operator_id != operator.id:
                raise RuntimeError(
                    f"Demo registration {registration_number} belongs to another operator."
                )
            bus_lookup[registration_number] = bus

        db.session.flush()
        today = datetime.now(timezone.utc).date()
        created_trips = 0
        for registration, origin, destination, day_offset, hour, minute, price in departures:
            departure = datetime.combine(
                today + timedelta(days=day_offset),
                datetime.min.time(),
                tzinfo=timezone.utc,
            ).replace(hour=hour, minute=minute)
            bus = bus_lookup[registration]
            route = route_lookup[(origin.casefold(), destination.casefold())]
            trip = Trip.query.filter_by(
                bus_id=bus.id,
                route_id=route.id,
                departure_time=departure,
            ).first()
            if trip is None:
                duration = route.estimated_duration_minutes or 180
                trip = Trip(
                    bus=bus,
                    route=route,
                    departure_time=departure,
                    arrival_time=departure + timedelta(minutes=duration),
                    price=price,
                    status="scheduled",
                )
                db.session.add(trip)
                db.session.flush()
                created_trips += 1

            existing_seat_ids = {
                row.seat_id
                for row in SeatAvailability.query.filter_by(trip_id=trip.id).all()
            }
            for seat in bus.seats:
                if seat.is_active and seat.id not in existing_seat_ids:
                    db.session.add(
                        SeatAvailability(trip=trip, seat=seat, status="available")
                    )

        db.session.commit()
        return (
            f"Demo inventory ready: added {created_buses} buses, "
            f"{created_routes} routes and {created_trips} new trips. "
            "Existing data was preserved."
        )


if __name__ == "__main__":
    from app import app

    print(seed_demo_data(app))
