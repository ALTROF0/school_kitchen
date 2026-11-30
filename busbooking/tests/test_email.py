import unittest
from unittest.mock import patch

from app import create_app
from demo_models import seed_demo_data
from extentions import db
from models import Booking
from services.email import send_booking_confirmation


class BookingEmailTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app(
            {
                "TESTING": True,
                "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
                "MAIL_SERVER": "smtp.example.test",
                "MAIL_PORT": 587,
                "MAIL_USE_TLS": True,
                "MAIL_USE_SSL": False,
                "MAIL_USERNAME": "",
                "MAIL_PASSWORD": "",
                "MAIL_DEFAULT_SENDER": "Wayfarer <bookings@example.test>",
            }
        )
        seed_demo_data(self.app)

    def test_booking_confirmation_email_contains_departure_date_and_time(self):
        with self.app.app_context():
            booking = db.session.execute(
                db.select(Booking).where(Booking.booking_reference == "BB-DEMO-001")
            ).scalar_one_or_none()
            if booking is None:
                booking = db.session.execute(db.select(Booking)).scalar_one()
            departure = booking.trip.departure_time
            with patch("services.email.smtplib.SMTP") as smtp_factory:
                send_booking_confirmation(booking)

        smtp = smtp_factory.return_value.__enter__.return_value
        message = smtp.send_message.call_args.args[0]
        body = message.get_content()
        self.assertEqual(message["To"], booking.passenger.user.email)
        self.assertEqual(message["From"], "Wayfarer <bookings@example.test>")
        self.assertIn(booking.booking_reference, message["Subject"])
        self.assertIn(booking.trip.route.origin, body)
        self.assertIn(booking.trip.route.destination, body)
        self.assertIn(departure.strftime("%A, %d %B %Y"), body)
        self.assertIn(departure.strftime("%H:%M"), body)
        self.assertIn("UTC", body)

    def test_missing_smtp_configuration_fails_explicitly(self):
        from services.email import EmailConfigurationError

        with self.app.app_context():
            self.app.config["MAIL_SERVER"] = ""
            booking = db.session.execute(db.select(Booking)).scalar_one()
            with self.assertRaises(EmailConfigurationError):
                send_booking_confirmation(booking)


if __name__ == "__main__":
    unittest.main()
