from datetime import datetime, timezone

from sqlalchemy import UniqueConstraint

from extentions import db


class Payment(db.Model):
    __tablename__ = "payments"
    __table_args__ = (
        UniqueConstraint("provider_checkout_id", name="uq_payment_provider_checkout_id"),
    )

    id = db.Column(db.Integer, primary_key=True)
    booking_id = db.Column(db.Integer, db.ForeignKey("bookings.id"), nullable=False, unique=True)
    amount = db.Column(db.Numeric(10, 2), nullable=False)
    method = db.Column(db.String(30), nullable=False)
    status = db.Column(db.String(20), nullable=False, default="pending")
    transaction_reference = db.Column(db.String(100), nullable=True, unique=True)
    provider_checkout_id = db.Column(db.String(100), nullable=True)
    provider_merchant_request_id = db.Column(db.String(100), nullable=True)
    phone_number = db.Column(db.String(20), nullable=True)
    provider_result_code = db.Column(db.String(20), nullable=True)
    provider_result_description = db.Column(db.String(255), nullable=True)
    paid_at = db.Column(db.DateTime(timezone=True), nullable=True)

    booking = db.relationship("Booking", back_populates="payment")

    def mark_paid(self, transaction_reference=None):
        self.status = "paid"
        self.paid_at = datetime.now(timezone.utc)
        if transaction_reference:
            self.transaction_reference = transaction_reference

    def __repr__(self):
        return f"<Payment id={self.id} status={self.status!r}>"
