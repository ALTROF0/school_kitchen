from sqlalchemy import UniqueConstraint

from extentions import db


class Trip(db.Model):
    __tablename__ = "trips"

    id = db.Column(db.Integer, primary_key=True)
    route_id = db.Column(db.Integer, db.ForeignKey("routes.id"), nullable=False)
    bus_id = db.Column(db.Integer, db.ForeignKey("buses.id"), nullable=False)
    departure_time = db.Column(db.DateTime(timezone=True), nullable=False)
    arrival_time = db.Column(db.DateTime(timezone=True), nullable=False)
    price = db.Column(db.Numeric(10, 2), nullable=False)
    status = db.Column(db.String(20), nullable=False, default="scheduled")

    route = db.relationship("Route", back_populates="trips")
    bus = db.relationship("Bus", back_populates="trips")
    bookings = db.relationship("Booking", back_populates="trip")
    seat_availability = db.relationship(
        "SeatAvailability",
        back_populates="trip",
        cascade="all, delete-orphan",
    )

    def __repr__(self):
        return f"<Trip id={self.id} departure={self.departure_time!r}>"
