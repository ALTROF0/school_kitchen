import logging
from decimal import Decimal, InvalidOperation
import smtplib

from flask import Blueprint, current_app, jsonify, request
from sqlalchemy.exc import SQLAlchemyError

from extentions import csrf, db
from models.payment import Payment
from models.seat_availability import SeatAvailability
from services.email import EmailConfigurationError, send_booking_confirmation
from services.mpesa import MpesaError, query_stk_push


mpesa_bp = Blueprint("mpesa", __name__, url_prefix="/payments/mpesa")
logger = logging.getLogger(__name__)


def _callback_metadata(callback):
    callback_metadata = callback.get("CallbackMetadata") or {}
    if not isinstance(callback_metadata, dict):
        return {}
    metadata = callback_metadata.get("Item", [])
    if not isinstance(metadata, list):
        return {}
    return {
        item.get("Name"): item.get("Value")
        for item in metadata
        if isinstance(item, dict) and item.get("Name")
    }


@mpesa_bp.post("/callback")
@csrf.exempt
def callback():
    """Receive and independently query Daraja's STK Push result."""
    payload = request.get_json(silent=True) or {}
    callback_data = payload.get("Body", {}).get("stkCallback", {})
    checkout_id = callback_data.get("CheckoutRequestID")
    result_code = callback_data.get("ResultCode")

    if not checkout_id or result_code is None:
        logger.warning("Rejected M-Pesa callback without checkout/result identifiers")
        return jsonify({"ResultCode": 1, "ResultDesc": "Invalid callback payload"}), 400

    payment = Payment.query.filter_by(provider_checkout_id=str(checkout_id)).first()
    if payment is None:
        logger.warning("Received M-Pesa callback for unknown checkout %s", checkout_id)
        return jsonify({"ResultCode": 1, "ResultDesc": "Unknown checkout request"}), 404

    if payment.status in {"paid", "failed", "cancelled"}:
        return jsonify({"ResultCode": 0, "ResultDesc": "Callback already processed"}), 200

    try:
        provider_result = query_stk_push(str(checkout_id))
    except MpesaError:
        logger.exception("Could not verify M-Pesa checkout %s", checkout_id)
        return jsonify({"ResultCode": 1, "ResultDesc": "Payment verification is unavailable"}), 503

    if str(provider_result.get("CheckoutRequestID")) != str(checkout_id):
        logger.error("M-Pesa query returned a different checkout ID for %s", checkout_id)
        return jsonify({"ResultCode": 1, "ResultDesc": "Checkout verification mismatch"}), 503

    callback_code = str(result_code)
    if str(provider_result.get("ResultCode")) != callback_code:
        logger.warning("Daraja callback/query result mismatch for checkout %s", checkout_id)
        return jsonify({"ResultCode": 1, "ResultDesc": "Payment result is not yet verified"}), 503

    try:
        if callback_code == "0":
            metadata = _callback_metadata(callback_data)
            receipt = metadata.get("MpesaReceiptNumber")
            try:
                received_amount = Decimal(str(metadata.get("Amount")))
            except (InvalidOperation, TypeError):
                received_amount = None

            received_phone = str(metadata.get("PhoneNumber", ""))
            expected_phone = str(payment.phone_number or "")
            if (
                not receipt
                or received_amount != Decimal(str(payment.amount))
                or received_phone != expected_phone
            ):
                logger.error("M-Pesa callback data did not match payment %s", payment.id)
                return jsonify({"ResultCode": 1, "ResultDesc": "Payment details mismatch"}), 400

            payment.mark_paid(str(receipt))
            payment.provider_result_code = callback_code
            payment.provider_result_description = str(callback_data.get("ResultDesc", ""))[:255]
            payment.booking.status = "confirmed"
            if payment.booking.ticket is not None:
                from datetime import datetime, timezone

                payment.booking.ticket.status = "issued"
                payment.booking.ticket.issued_at = datetime.now(timezone.utc)
        else:
            payment.status = "failed"
            payment.provider_result_code = callback_code
            payment.provider_result_description = str(callback_data.get("ResultDesc", ""))[:255]
            payment.booking.status = "cancelled"
            if payment.booking.ticket is not None:
                payment.booking.ticket.status = "cancelled"
            availability = SeatAvailability.query.filter_by(
                trip_id=payment.booking.trip_id,
                seat_id=payment.booking.seat_id,
            ).first()
            if availability is not None:
                availability.status = "available"

        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        logger.exception("Could not persist M-Pesa callback for payment %s", payment.id)
        return jsonify({"ResultCode": 1, "ResultDesc": "Payment update failed"}), 500

    current_app.logger.info(
        "M-Pesa checkout %s finalized with result code %s",
        checkout_id,
        callback_code,
    )
    if callback_code == "0":
        try:
            send_booking_confirmation(payment.booking)
        except (EmailConfigurationError, OSError, smtplib.SMTPException):
            logger.exception(
                "Booking %s is confirmed, but its confirmation email could not be sent",
                payment.booking.booking_reference,
            )
    return jsonify({"ResultCode": 0, "ResultDesc": "Callback accepted"}), 200
