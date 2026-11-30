from io import BytesIO
import os
import re
import tempfile
import unittest
from unittest.mock import patch

from app import create_app
from demo_models import seed_demo_data
from extentions import db
from models import Booking, Bus, Operator, Route, Seat, SeatAvailability, Trip, User


class PassengerWebFlowTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app(
            {
                "TESTING": True,
                "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
                "WTF_CSRF_ENABLED": True,
                "MPESA_ENVIRONMENT": "sandbox",
                "MPESA_CONSUMER_KEY": "test-key",
                "MPESA_CONSUMER_SECRET": "test-secret",
                "MPESA_SHORTCODE": "174379",
                "MPESA_PASSKEY": "test-passkey",
                "MPESA_CALLBACK_URL": "https://example.test/payments/mpesa/callback",
                "DEBUG": True,
                "MPESA_DEMO_MODE": True,
            }
        )
        seed_demo_data(self.app)
        self.client = self.app.test_client()

        with self.app.app_context():
            available_seat = db.session.execute(
                db.select(SeatAvailability)
                .where(SeatAvailability.status == "available")
                .limit(1)
            ).scalar_one()
            self.trip_id = available_seat.trip_id
            self.availability_id = available_seat.id

    def csrf_token(self, path):
        response = self.client.get(path)
        self.assertEqual(response.status_code, 200)
        match = re.search(rb'name="csrf_token" value="([^"]+)"', response.data)
        self.assertIsNotNone(match, f"No CSRF token found on {path}")
        return match.group(1).decode()

    def login_as_demo_passenger(self):
        token = self.csrf_token("/auth/login")
        return self.client.post(
            "/auth/login",
            data={
                "csrf_token": token,
                "username_or_email": "jane",
                "password": "PassengerPass123!",
            },
        )

    def login_as_demo_operator(self):
        token = self.csrf_token("/auth/login")
        return self.client.post(
            "/auth/login",
            data={
                "csrf_token": token,
                "username_or_email": "quickcoach",
                "password": "OperatorPass123!",
            },
        )

    def create_admin(self, username="platformadmin", email="admin@example.test"):
        runner = self.app.test_cli_runner()
        result = runner.invoke(
            args=["create-admin", "--username", username, "--email", email],
            input="AdminPasswordLong123!\nAdminPasswordLong123!\n",
        )
        self.assertEqual(result.exit_code, 0, result.output)

    def login_as_admin(self):
        token = self.csrf_token("/auth/login")
        return self.client.post(
            "/auth/login",
            data={
                "csrf_token": token,
                "username_or_email": "platformadmin",
                "password": "AdminPasswordLong123!",
            },
        )

    def test_public_pages_and_json_api(self):
        for path in (
            "/",
            "/search",
            "/auth/login",
            "/auth/register",
            "/auth/operator-register",
            f"/trips/{self.trip_id}",
            "/api/trips",
            f"/api/trips/{self.trip_id}/availability",
        ):
            with self.subTest(path=path):
                response = self.client.get(path)
                try:
                    self.assertEqual(response.status_code, 200)
                finally:
                    response.close()

    def test_operator_application_requires_admin_approval_before_dashboard_access(self):
        token = self.csrf_token("/auth/operator-register")
        response = self.client.post(
            "/auth/operator-register",
            data={
                "csrf_token": token,
                "company_name": "North Star Coaches",
                "registration_number": "ns-2026",
                "phone": "+254700000001",
                "username": "northstar",
                "email": "ops@northstar.example",
                "password": "OperatorSecure123!",
                "confirm_password": "OperatorSecure123!",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/auth/login")

        with self.app.app_context():
            applicant = User.query.filter_by(username="northstar").one()
            self.assertEqual(applicant.role, "operator")
            self.assertFalse(applicant.is_active)
            self.assertEqual(applicant.operator.company_name, "North Star Coaches")
            self.assertEqual(applicant.operator.registration_number, "NS-2026")
            self.assertEqual(applicant.operator.approval_status, "pending")
            operator_id = applicant.operator.id

        login_token = self.csrf_token("/auth/login")
        login_response = self.client.post(
            "/auth/login",
            data={
                "csrf_token": login_token,
                "username_or_email": "northstar",
                "password": "OperatorSecure123!",
            },
        )
        self.assertEqual(login_response.status_code, 200)
        self.assertIn(b"awaiting administrator approval", login_response.data)
        self.assertEqual(self.client.get("/operator/").status_code, 302)

        self.create_admin()
        self.login_as_admin()
        dashboard = self.client.get("/admin/")
        self.assertEqual(dashboard.status_code, 200)
        self.assertIn(b"North Star Coaches", dashboard.data)
        approve_token = self.csrf_token("/admin/")
        approved = self.client.post(
            f"/admin/operators/{operator_id}/approve",
            data={"csrf_token": approve_token},
        )
        self.assertEqual(approved.status_code, 302)
        with self.app.app_context():
            applicant = User.query.filter_by(username="northstar").one()
            self.assertTrue(applicant.is_active)
            self.assertEqual(applicant.operator.approval_status, "approved")

        logout_token = self.csrf_token("/admin/")
        self.client.post("/auth/logout", data={"csrf_token": logout_token})
        login_token = self.csrf_token("/auth/login")
        login_response = self.client.post(
            "/auth/login",
            data={
                "csrf_token": login_token,
                "username_or_email": "northstar",
                "password": "OperatorSecure123!",
            },
        )
        self.assertEqual(login_response.headers["Location"], "/operator/")
        self.assertEqual(self.client.get("/operator/").status_code, 200)

    def test_operator_application_rejects_weak_password_and_duplicate_company(self):
        token = self.csrf_token("/auth/operator-register")
        response = self.client.post(
            "/auth/operator-register",
            data={
                "csrf_token": token,
                "company_name": "North Star Coaches",
                "registration_number": "QC-2026",
                "phone": "+254700000002",
                "username": "northstar",
                "email": "ops@northstar.example",
                "password": "short",
                "confirm_password": "short",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"at least 12 characters", response.data)
        with self.app.app_context():
            self.assertIsNone(User.query.filter_by(username="northstar").first())

        response = self.client.post(
            "/auth/operator-register",
            data={
                "csrf_token": token,
                "company_name": "North Star Coaches",
                "registration_number": "qc-2026",
                "phone": "+254700000002",
                "username": "northstar",
                "email": "ops@northstar.example",
                "password": "OperatorSecure123!",
                "confirm_password": "OperatorSecure123!",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"registration number is already in use", response.data)
        with self.app.app_context():
            self.assertIsNone(User.query.filter_by(username="northstar").first())

    def test_trip_search_matches_case_insensitive_partial_locations_and_links_to_details(self):
        response = self.client.get("/search?origin=nAi&destination=mb")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Nairobi", response.data)
        self.assertIn(b"Mombasa", response.data)
        self.assertIn(b"View trip", response.data)
        self.assertIn(b"seats available", response.data)
        self.assertIn(f"/trips/{self.trip_id}".encode(), response.data)

        self.login_as_demo_passenger()
        detail = self.client.get(f"/trips/{self.trip_id}")
        self.assertEqual(detail.status_code, 200)
        self.assertIn(b"Choose a seat", detail.data)

    def test_add_demo_trips_command_preserves_existing_data_and_is_idempotent(self):
        with self.app.app_context():
            original_user_count = User.query.count()
            original_trip_count = Trip.query.count()

        runner = self.app.test_cli_runner()
        first = runner.invoke(args=["add-demo-trips"])
        self.assertEqual(first.exit_code, 0, first.output)
        self.assertIn("Existing data was preserved", first.output)
        with self.app.app_context():
            self.assertEqual(User.query.count(), original_user_count)
            self.assertEqual(Trip.query.count(), original_trip_count + 7)
            self.assertEqual(Bus.query.filter(Bus.registration_number.like("QC-DEMO-%")).count(), 4)

        second = runner.invoke(args=["add-demo-trips"])
        self.assertEqual(second.exit_code, 0, second.output)
        self.assertIn("0 new trips", second.output)
        with self.app.app_context():
            self.assertEqual(Trip.query.count(), original_trip_count + 7)

        for path in (
            "/static/css/style.css",
            "/static/css/responsive.css",
            "/static/js/main.js",
            "/static/js/operator.js",
            "/static/js/auth.js",
            "/static/js/booking.js",
            "/static/js/trips.js",
        ):
            with self.subTest(asset=path):
                response = self.client.get(path)
                try:
                    self.assertEqual(response.status_code, 200)
                finally:
                    response.close()

    def test_registration_creates_hashed_user_and_passenger(self):
        token = self.csrf_token("/auth/register")
        response = self.client.post(
            "/auth/register",
            data={
                "csrf_token": token,
                "full_name": "Avery Example",
                "username": "avery",
                "email": "avery@example.test",
                "phone": "+15550001234",
                "password": "TravelSafe123!",
                "confirm_password": "TravelSafe123!",
            },
        )
        self.assertEqual(response.status_code, 302)
        with self.app.app_context():
            user = db.session.execute(
                db.select(User).where(User.username == "avery")
            ).scalar_one()
            self.assertTrue(user.check_password("TravelSafe123!"))
            self.assertNotEqual(user.password_hash, "TravelSafe123!")
            self.assertEqual(user.passenger.full_name, "Avery Example")

    def test_registration_rejects_mismatched_password_confirmation(self):
        token = self.csrf_token("/auth/register")
        response = self.client.post(
            "/auth/register",
            data={
                "csrf_token": token,
                "full_name": "Avery Example",
                "username": "avery",
                "email": "avery@example.test",
                "phone": "+15550001234",
                "password": "TravelSafe123!",
                "confirm_password": "DifferentPass123!",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"password confirmation does not match", response.data.lower())
        with self.app.app_context():
            user = db.session.execute(
                db.select(User).where(User.username == "avery")
            ).scalar_one_or_none()
            self.assertIsNone(user)

    def test_login_rejects_external_return_url(self):
        token = self.csrf_token("/auth/login")
        response = self.client.post(
            "/auth/login?next=https://example.com",
            data={
                "csrf_token": token,
                "username_or_email": "jane",
                "password": "PassengerPass123!",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/")

    def test_csrf_token_is_required_for_state_changes(self):
        response = self.client.post(
            "/auth/login",
            data={
                "username_or_email": "jane",
                "password": "PassengerPass123!",
            },
        )
        self.assertEqual(response.status_code, 400)

    def test_booking_and_cancellation_release_seat(self):
        self.login_as_demo_passenger()
        token = self.csrf_token(f"/bookings/new/{self.trip_id}")
        response = self.client.post(
            f"/bookings/new/{self.trip_id}",
            data={
                "csrf_token": token,
                "seat_availability_id": str(self.availability_id),
                "payment_method": "cash",
            },
        )
        self.assertEqual(response.status_code, 302)
        booking_url = response.headers["Location"]
        booking_id = int(booking_url.rsplit("/", 1)[-1])

        detail = self.client.get(booking_url)
        self.assertEqual(detail.status_code, 200)
        self.assertIn(b"pending", detail.data.lower())

        response = self.client.post(
            f"/bookings/{booking_id}/cancel",
            data={"csrf_token": token},
        )
        self.assertEqual(response.status_code, 302)

        with self.app.app_context():
            booking = db.session.get(Booking, booking_id)
            seat_status = db.session.execute(
                db.select(SeatAvailability.status).where(
                    SeatAvailability.id == self.availability_id
                )
            ).scalar_one()
            self.assertEqual(booking.status, "cancelled")
            self.assertEqual(booking.payment.status, "cancelled")
            self.assertEqual(booking.ticket.status, "cancelled")
            self.assertEqual(seat_status, "available")

    def test_mpesa_success_callback_verifies_payment_and_issues_ticket(self):
        self.login_as_demo_passenger()
        token = self.csrf_token(f"/bookings/new/{self.trip_id}")
        response = self.client.post(
            f"/bookings/new/{self.trip_id}",
            data={
                "csrf_token": token,
                "seat_availability_id": str(self.availability_id),
            },
        )
        self.assertEqual(response.status_code, 302)
        booking_id = int(response.headers["Location"].rsplit("/", 1)[-1])

        with patch(
            "blueprints.booking.routes.initiate_stk_push",
            return_value={
                "checkout_request_id": "ws_CO_test_checkout",
                "merchant_request_id": "test_merchant_request",
                "customer_message": "Prompt sent",
            },
        ):
            response = self.client.post(
                f"/bookings/{booking_id}/pay",
                data={"csrf_token": token, "phone_number": "0712345678"},
            )
        self.assertEqual(response.status_code, 302)

        callback_payload = {
            "Body": {
                "stkCallback": {
                    "CheckoutRequestID": "ws_CO_test_checkout",
                    "ResultCode": 0,
                    "ResultDesc": "The service request is processed successfully.",
                    "CallbackMetadata": {
                        "Item": [
                            {"Name": "Amount", "Value": 2500},
                            {"Name": "MpesaReceiptNumber", "Value": "QWE123ABC"},
                            {"Name": "PhoneNumber", "Value": 254712345678},
                        ]
                    },
                }
            }
        }
        with (
            patch(
                "blueprints.payments.routes.query_stk_push",
                return_value={
                    "CheckoutRequestID": "ws_CO_test_checkout",
                    "ResultCode": 0,
                    "ResultDesc": "The service request is processed successfully.",
                },
            ),
            patch("blueprints.payments.routes.send_booking_confirmation") as send_email,
        ):
            response = self.client.post(
                "/payments/mpesa/callback",
                json=callback_payload,
            )

        self.assertEqual(response.status_code, 200)
        send_email.assert_called_once()
        with self.app.app_context():
            booking = db.session.get(Booking, booking_id)
            self.assertEqual(booking.payment.status, "paid")
            self.assertEqual(booking.payment.transaction_reference, "QWE123ABC")
            self.assertEqual(booking.status, "confirmed")
            self.assertEqual(booking.ticket.status, "issued")

    def test_demo_payment_simulates_success_without_provider_request(self):
        self.login_as_demo_passenger()
        token = self.csrf_token(f"/bookings/new/{self.trip_id}")
        response = self.client.post(
            f"/bookings/new/{self.trip_id}",
            data={
                "csrf_token": token,
                "seat_availability_id": str(self.availability_id),
            },
        )
        self.assertEqual(response.status_code, 302)
        booking_id = int(response.headers["Location"].rsplit("/", 1)[-1])

        with (
            patch("blueprints.booking.routes.initiate_stk_push") as initiate,
            patch("blueprints.booking.routes.send_booking_confirmation") as send_email,
        ):
            response = self.client.post(
                f"/bookings/{booking_id}/pay/demo",
                data={"csrf_token": token},
            )
        self.assertEqual(response.status_code, 302)
        initiate.assert_not_called()
        send_email.assert_called_once()

        detail = self.client.get(response.headers["Location"])
        self.assertIn(b"No M-Pesa charge was made", detail.data)
        self.assertIn(b"Demo payment simulated", detail.data)
        with self.app.app_context():
            booking = db.session.get(Booking, booking_id)
            self.assertEqual(booking.payment.status, "paid")
            self.assertTrue(booking.payment.transaction_reference.startswith("DEMO-"))
            self.assertEqual(booking.payment.provider_result_code, "DEMO")
            self.assertEqual(booking.status, "confirmed")
            self.assertEqual(booking.ticket.status, "issued")

    def test_demo_payment_is_hidden_and_unavailable_without_debug_mode(self):
        self.app.config["DEBUG"] = False
        self.login_as_demo_passenger()
        token = self.csrf_token(f"/bookings/new/{self.trip_id}")
        response = self.client.post(
            f"/bookings/new/{self.trip_id}",
            data={
                "csrf_token": token,
                "seat_availability_id": str(self.availability_id),
            },
        )
        booking_url = response.headers["Location"]

        detail = self.client.get(booking_url)
        self.assertNotIn(b"Simulate successful payment", detail.data)
        response = self.client.post(
            f"{booking_url}/pay/demo",
            data={"csrf_token": token},
        )
        self.assertEqual(response.status_code, 404)

    def test_operator_can_create_fleet_route_trip_and_view_manifest(self):
        response = self.login_as_demo_operator()
        self.assertEqual(response.headers["Location"], "/operator/")

        response = self.client.get("/operator/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"QuickCoach", response.data)

        token = self.csrf_token("/operator/buses/new")
        response = self.client.post(
            "/operator/buses/new",
            data={
                "csrf_token": token,
                "name": "Development Coach",
                "registration_number": "DEV-001",
                "model": "Test Model",
                "capacity": "3",
            },
        )
        self.assertEqual(response.status_code, 302)

        token = self.csrf_token("/operator/routes/new")
        response = self.client.post(
            "/operator/routes/new",
            data={
                "csrf_token": token,
                "origin": "Nakuru",
                "destination": "Kisumu",
                "distance_km": "190.5",
                "estimated_duration_minutes": "240",
            },
        )
        self.assertEqual(response.status_code, 302)

        with self.app.app_context():
            bus = db.session.execute(
                db.select(Bus).where(Bus.registration_number == "DEV-001")
            ).scalar_one()
            route = db.session.execute(
                db.select(Route).where(Route.origin == "Nakuru")
            ).scalar_one()
            self.assertEqual(len(bus.seats), 3)

        token = self.csrf_token("/operator/trips/new")
        response = self.client.post(
            "/operator/trips/new",
            data={
                "csrf_token": token,
                "bus_id": str(bus.id),
                "route_id": str(route.id),
                "departure_time": "2099-04-15T08:00",
                "arrival_time": "2099-04-15T12:00",
                "price": "1200.00",
            },
        )
        self.assertEqual(response.status_code, 302)

        with self.app.app_context():
            trip = db.session.execute(
                db.select(Trip).where(Trip.bus_id == bus.id, Trip.route_id == route.id)
            ).scalar_one()
            self.assertEqual(len(trip.seat_availability), 3)
            trip_id = trip.id

        manifest = self.client.get(f"/operator/trips/{trip_id}/bookings")
        self.assertEqual(manifest.status_code, 200)
        self.assertIn(b"No reservations for this trip yet.", manifest.data)

    def test_passenger_cannot_access_operator_workspace(self):
        self.login_as_demo_passenger()
        self.assertEqual(self.client.get("/operator/").status_code, 403)
        self.assertEqual(self.client.get("/operator/buses/new").status_code, 403)

    def test_operator_cannot_schedule_with_another_company_bus_or_read_its_manifest(self):
        self.login_as_demo_operator()
        with self.app.app_context():
            seed_trip = db.session.get(Trip, self.trip_id)
            other_user = User(
                username="otheroperator",
                email="otheroperator@example.test",
                role="operator",
            )
            other_user.set_password("OperatorPass123!")
            other_operator = Operator(
                company_name="Other Coach",
                registration_number="OTHER-001",
            )
            other_user.operator = other_operator
            bus = Bus(
                operator=other_operator,
                registration_number="OTHER-BUS",
                name="Other Coach 1",
                capacity=1,
                status="active",
            )
            seat = Seat(bus=bus, seat_number="1")
            trip = Trip(
                route=seed_trip.route,
                bus=bus,
                departure_time=seed_trip.departure_time,
                arrival_time=seed_trip.arrival_time,
                price=seed_trip.price,
                status="scheduled",
            )
            trip.seat_availability = [SeatAvailability(seat=seat, status="available")]
            db.session.add_all([other_user, trip])
            db.session.commit()
            foreign_bus_id = bus.id
            foreign_trip_id = trip.id
            route_id = seed_trip.route_id

        token = self.csrf_token("/operator/trips/new")
        response = self.client.post(
            "/operator/trips/new",
            data={
                "csrf_token": token,
                "bus_id": str(foreign_bus_id),
                "route_id": str(route_id),
                "departure_time": "2099-04-15T08:00",
                "arrival_time": "2099-04-15T12:00",
                "price": "1200.00",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Choose an active bus owned by your company.", response.data)
        self.assertEqual(
            self.client.get(f"/operator/trips/{foreign_trip_id}/bookings").status_code,
            404,
        )

    def test_create_admin_command_and_platform_dashboard(self):
        self.create_admin()
        response = self.login_as_admin()
        self.assertEqual(response.headers["Location"], "/admin/")

        dashboard = self.client.get("/admin/")
        self.assertEqual(dashboard.status_code, 200)
        self.assertIn(b"Administration", dashboard.data)
        self.assertIn(b"overview", dashboard.data)
        self.assertIn(b"QuickCoach", dashboard.data)

        settings = self.client.get("/admin/settings")
        self.assertEqual(settings.status_code, 200)
        self.assertIn(b"Provider secrets stay", settings.data)

        duplicate = self.app.test_cli_runner().invoke(
            args=["create-admin", "--username", "anotheradmin", "--email", "other-admin@example.test"],
            input="AnotherPassword123!\nAnotherPassword123!\n",
        )
        self.assertNotEqual(duplicate.exit_code, 0)
        self.assertIn("only creates the first admin", duplicate.output)

    def test_admin_can_suspend_operator_and_self_suspension_is_blocked(self):
        self.create_admin()
        self.login_as_admin()
        token = self.csrf_token("/admin/")
        with self.app.app_context():
            operator_user = db.session.execute(
                db.select(User).where(User.username == "quickcoach")
            ).scalar_one()
            operator_user_id = operator_user.id

        response = self.client.post(
            f"/admin/accounts/{operator_user_id}/toggle",
            data={"csrf_token": token},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.client.get("/operator/").status_code, 403)

        with self.app.app_context():
            admin = db.session.execute(
                db.select(User).where(User.username == "platformadmin")
            ).scalar_one()
            admin_id = admin.id
        response = self.client.post(
            f"/admin/accounts/{admin_id}/toggle",
            data={"csrf_token": token},
        )
        self.assertEqual(response.status_code, 302)
        with self.app.app_context():
            self.assertTrue(db.session.get(User, admin_id).is_active)

    def test_admin_paid_volume_excludes_simulated_demo_payments(self):
        self.create_admin()
        self.login_as_admin()
        with self.app.app_context():
            booking = db.session.execute(db.select(Booking)).scalar_one()
            booking.payment.provider_result_code = "DEMO"
            db.session.commit()
        response = self.client.get("/admin/")
        self.assertIn(b"KES 0.00", response.data)

    def test_operator_settings_and_bus_image_upload_preview(self):
        self.login_as_demo_operator()
        token = self.csrf_token("/operator/settings")
        response = self.client.post(
            "/operator/settings",
            data={
                "csrf_token": token,
                "company_name": "QuickCoach Express",
                "registration_number": "QC-2026",
                "phone": "+254700000000",
                "email": "support@quickcoach.example",
            },
        )
        self.assertEqual(response.status_code, 302)
        settings_page = self.client.get("/operator/settings")
        self.assertIn(b"QuickCoach Express", settings_page.data)

        with self.app.app_context():
            bus = db.session.execute(db.select(Bus)).scalar_one()
            bus_id = bus.id

        token = self.csrf_token(f"/operator/buses/{bus_id}")
        with tempfile.TemporaryDirectory() as upload_dir:
            self.app.config["BUS_UPLOAD_FOLDER"] = upload_dir
            response = self.client.post(
                f"/operator/buses/{bus_id}",
                data={
                    "csrf_token": token,
                    "name": "QuickCoach 12",
                    "registration_number": "KCA-123A",
                    "model": "Coaster",
                    "vehicle_image": (BytesIO(b"\x89PNG\r\n\x1a\nvalid-test-png"), "coach.png"),
                },
            )
            self.assertEqual(response.status_code, 302)
            with self.app.app_context():
                bus = db.session.get(Bus, bus_id)
                self.assertIsNotNone(bus.vehicle_image_filename)
                image_filename = bus.vehicle_image_filename
            self.assertTrue(os.path.isfile(os.path.join(upload_dir, image_filename)))

            preview = self.client.get(f"/operator/buses/{bus_id}/image")
            self.assertEqual(preview.status_code, 200)
            self.assertTrue(preview.mimetype.startswith("image/"))
            preview.close()
            edit_page = self.client.get(f"/operator/buses/{bus_id}")
            self.assertIn(b"Seat layout preview", edit_page.data)
            self.assertIn(b"Vehicle photo", edit_page.data)
            edit_page.close()

    def test_operators_cannot_access_admin_and_admin_cannot_access_operator_settings(self):
        self.login_as_demo_operator()
        self.assertEqual(self.client.get("/admin/").status_code, 403)
        self.assertEqual(self.client.get("/admin/settings").status_code, 403)

        self.client.post(
            "/auth/logout",
            data={"csrf_token": self.csrf_token("/operator/")},
        )
        self.create_admin()
        self.login_as_admin()
        self.assertEqual(self.client.get("/operator/settings").status_code, 403)


if __name__ == "__main__":
    unittest.main()
