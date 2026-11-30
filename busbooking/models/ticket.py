from datetime import datetime, timezone
import secrets

from extentions import db


def generate_ticket_number():
    return "TK-" + secrets.token_hex(5).upper()


class Ticket(db.Model):
    __tablename__ = "tickets"

    id = db.Column(db.Integer, primary_key=True)
    booking_id = db.Column(db.Integer, db.ForeignKey("bookings.id"), nullable=False, unique=True)
    ticket_number = db.Column(db.String(30), nullable=False, unique=True, default=generate_ticket_number)
    issued_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    status = db.Column(db.String(20), nullable=False, default="issued")

    booking = db.relationship("Booking", back_populates="ticket")

    def __repr__(self):
        return f"<Ticket id={self.id} number={self.ticket_number!r}>"
