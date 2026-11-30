from sqlalchemy import UniqueConstraint

from extentions import db


class Seat(db.Model):
    __tablename__ = "seats"
    __table_args__ = (
        UniqueConstraint("bus_id", "seat_number", name="uq_bus_seat_number"),
    )

    id = db.Column(db.Integer, primary_key=True)
    bus_id = db.Column(db.Integer, db.ForeignKey("buses.id"), nullable=False)
    seat_number = db.Column(db.String(10), nullable=False)
    seat_type = db.Column(db.String(20), nullable=False, default="standard")
    is_active = db.Column(db.Boolean, nullable=False, default=True)

    bus = db.relationship("Bus", back_populates="seats")
    availability = db.relationship("SeatAvailability", back_populates="seat")
    bookings = db.relationship("Booking", back_populates="seat")

    def __repr__(self):
        return f"<Seat id={self.id} number={self.seat_number!r}>"
