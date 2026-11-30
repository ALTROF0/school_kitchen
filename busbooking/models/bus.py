from extentions import db


class Bus(db.Model):
    __tablename__ = "buses"

    id = db.Column(db.Integer, primary_key=True)
    operator_id = db.Column(db.Integer, db.ForeignKey("operators.id"), nullable=False)
    registration_number = db.Column(db.String(30), nullable=False, unique=True)
    name = db.Column(db.String(100), nullable=False)
    model = db.Column(db.String(100), nullable=True)
    capacity = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="active")
    vehicle_image_filename = db.Column(db.String(100), nullable=True)

    operator = db.relationship("Operator", back_populates="buses")
    seats = db.relationship("Seat", back_populates="bus", cascade="all, delete-orphan")
    trips = db.relationship("Trip", back_populates="bus")

    def __repr__(self):
        return f"<Bus id={self.id} registration={self.registration_number!r}>"
