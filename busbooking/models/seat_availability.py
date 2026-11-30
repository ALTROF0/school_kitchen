from sqlalchemy import UniqueConstraint

from extentions import db


class SeatAvailability(db.Model):
    __tablename__ = "seat_availability"
    __table_args__ = (
        UniqueConstraint("trip_id", "seat_id", name="uq_trip_seat"),
    )

    id = db.Column(db.Integer, primary_key=True)
    trip_id = db.Column(db.Integer, db.ForeignKey("trips.id"), nullable=False)
    seat_id = db.Column(db.Integer, db.ForeignKey("seats.id"), nullable=False)
    status = db.Column(db.String(20), nullable=False, default="available")

    trip = db.relationship("Trip", back_populates="seat_availability")
    seat = db.relationship("Seat", back_populates="availability")

    def __repr__(self):
        return f"<SeatAvailability trip={self.trip_id} seat={self.seat_id} status={self.status!r}>"
