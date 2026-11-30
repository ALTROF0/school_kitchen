from datetime import datetime, timezone
import secrets

from extentions import db


def generate_booking_reference():
    return "BB-" + secrets.token_hex(4).upper()


class Booking(db.Model):
    __tablename__ = "bookings"

    id = db.Column(db.Integer, primary_key=True)
    passenger_id = db.Column(db.Integer, db.ForeignKey("passengers.id"), nullable=False)
    trip_id = db.Column(db.Integer, db.ForeignKey("trips.id"), nullable=False)
    seat_id = db.Column(db.Integer, db.ForeignKey("seats.id"), nullable=False)
    booking_reference = db.Column(db.String(20), nullable=False, unique=True, default=generate_booking_reference)
    status = db.Column(db.String(20), nullable=False, default="pending")
    total_amount = db.Column(db.Numeric(10, 2), nullable=False)
    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    passenger = db.relationship("Passenger", back_populates="bookings")
    trip = db.relationship("Trip", back_populates="bookings")
    seat = db.relationship("Seat", back_populates="bookings")
    ticket = db.relationship("Ticket", back_populates="booking", uselist=False, cascade="all, delete-orphan")
    payment = db.relationship("Payment", back_populates="booking", uselist=False, cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Booking id={self.id} reference={self.booking_reference!r}>"
