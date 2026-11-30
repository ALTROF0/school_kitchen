from sqlalchemy import UniqueConstraint

from extentions import db


class Route(db.Model):
    __tablename__ = "routes"
    __table_args__ = (
        UniqueConstraint("origin", "destination", name="uq_route_origin_destination"),
    )

    id = db.Column(db.Integer, primary_key=True)
    origin = db.Column(db.String(100), nullable=False, index=True)
    destination = db.Column(db.String(100), nullable=False, index=True)
    distance_km = db.Column(db.Numeric(8, 2), nullable=True)
    estimated_duration_minutes = db.Column(db.Integer, nullable=True)

    trips = db.relationship("Trip", back_populates="route", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Route id={self.id} {self.origin!r}->{self.destination!r}>"
