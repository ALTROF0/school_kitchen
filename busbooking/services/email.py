from email.message import EmailMessage
import smtplib

from flask import current_app


class EmailConfigurationError(RuntimeError):
    """Raised when booking email cannot be sent due to missing configuration."""


def send_booking_confirmation(booking):
    config = current_app.config
    server = config.get("MAIL_SERVER", "").strip()
    sender = config.get("MAIL_DEFAULT_SENDER", "").strip()
    recipient = booking.passenger.user.email.strip()
    if not server or not sender:
        raise EmailConfigurationError(
            "Configure MAIL_SERVER and MAIL_DEFAULT_SENDER to send booking emails."
        )
    if not recipient:
        raise EmailConfigurationError(
            f"Booking {booking.booking_reference} has no passenger email address."
        )
    if config.get("MAIL_USE_TLS") and config.get("MAIL_USE_SSL"):
        raise EmailConfigurationError("Choose either SMTP TLS or SMTP SSL, not both.")

    departure = booking.trip.departure_time
    departure_date = departure.strftime("%A, %d %B %Y")
    departure_time = departure.strftime("%H:%M")
    ticket_number = (
        booking.ticket.ticket_number
        if booking.ticket is not None
        else "See your booking details"
    )
    message = EmailMessage()
    message["Subject"] = f"Booking confirmed: {booking.booking_reference}"
    message["From"] = sender
    message["To"] = recipient
    message.set_content(
        f"""Hello {booking.passenger.full_name},

Your booking is confirmed.

Booking reference: {booking.booking_reference}
Journey: {booking.trip.route.origin} to {booking.trip.route.destination}
Departure date: {departure_date} (UTC)
Departure time: {departure_time} (UTC)
Seat: {booking.seat.seat_number}
Ticket: {ticket_number}

Please keep this email and your ticket details for your journey.

Wayfarer Bus Booking
"""
    )

    timeout = config.get("MAIL_TIMEOUT_SECONDS", 10)
    if config.get("MAIL_USE_SSL"):
        with smtplib.SMTP_SSL(server, config.get("MAIL_PORT", 465), timeout=timeout) as smtp:
            _authenticate_and_send(smtp, config, sender, recipient, message)
    else:
        with smtplib.SMTP(server, config.get("MAIL_PORT", 587), timeout=timeout) as smtp:
            if config.get("MAIL_USE_TLS"):
                smtp.starttls()
            _authenticate_and_send(smtp, config, sender, recipient, message)


def _authenticate_and_send(smtp, config, sender, recipient, message):
    username = config.get("MAIL_USERNAME", "").strip()
    password = config.get("MAIL_PASSWORD", "")
    if bool(username) != bool(password):
        raise EmailConfigurationError(
            "Set both MAIL_USERNAME and MAIL_PASSWORD, or leave both blank."
        )
    if username:
        smtp.login(username, password)
    smtp.send_message(message, from_addr=sender, to_addrs=[recipient])
