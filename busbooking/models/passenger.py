from extentions import db


class Passenger(db.Model):
    __tablename__ = "passengers"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, unique=True)
    full_name = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(30), unique=True, nullable=False)
    date_of_birth = db.Column(db.Date, nullable=True)

    user = db.relationship("User", back_populates="passenger", uselist=False)
    bookings = db.relationship("Booking", back_populates="passenger", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Passenger id={self.id} name={self.full_name!r}>"
