import base64
from datetime import datetime
from decimal import Decimal
import re
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import requests
from flask import current_app


class MpesaError(Exception):
    """Base error for configured or provider-reported Daraja failures."""


class MpesaConfigurationError(MpesaError):
    """Raised when required Daraja settings are absent or invalid."""


class MpesaProviderError(MpesaError):
    """Raised when Daraja definitely rejects a request."""


class MpesaUncertainError(MpesaError):
    """Raised when the app cannot determine whether Daraja accepted a request."""


def normalize_phone_number(phone_number):
    """Return a Kenyan mobile number in the 2547XXXXXXXX / 2541XXXXXXXX form."""
    raw_number = str(phone_number or "").strip()
    if not raw_number or not re.fullmatch(r"[+0-9().\-\s]+", raw_number):
        raise MpesaConfigurationError("Enter a valid Kenyan Safaricom mobile number.")
    digits = "".join(character for character in raw_number if character.isdigit())

    if digits.startswith("0") and len(digits) == 10:
        digits = "254" + digits[1:]
    elif len(digits) == 9 and digits.startswith(("7", "1")):
        digits = "254" + digits

    if len(digits) != 12 or not digits.startswith(("2547", "2541")):
        raise MpesaConfigurationError("Enter a valid Kenyan Safaricom mobile number.")

    return digits


def _settings():
    environment = current_app.config.get("MPESA_ENVIRONMENT", "sandbox")
    base_urls = {
        "sandbox": "https://sandbox.safaricom.co.ke",
        "production": "https://api.safaricom.co.ke",
    }
    if environment not in base_urls:
        raise MpesaConfigurationError("MPESA_ENVIRONMENT must be sandbox or production.")

    required = (
        "MPESA_CONSUMER_KEY",
        "MPESA_CONSUMER_SECRET",
        "MPESA_SHORTCODE",
        "MPESA_PASSKEY",
        "MPESA_CALLBACK_URL",
    )
    missing = [key for key in required if not current_app.config.get(key)]
    if missing:
        raise MpesaConfigurationError(
            "M-Pesa is not configured. Set: " + ", ".join(missing)
        )

    callback = urlsplit(current_app.config["MPESA_CALLBACK_URL"])
    if callback.scheme != "https" or not callback.netloc:
        raise MpesaConfigurationError(
            "MPESA_CALLBACK_URL must be a publicly reachable HTTPS URL."
        )

    return {
        "base_url": base_urls[environment],
        "consumer_key": current_app.config["MPESA_CONSUMER_KEY"],
        "consumer_secret": current_app.config["MPESA_CONSUMER_SECRET"],
        "shortcode": str(current_app.config["MPESA_SHORTCODE"]),
        "passkey": current_app.config["MPESA_PASSKEY"],
        "callback_url": current_app.config["MPESA_CALLBACK_URL"],
        "transaction_type": current_app.config.get(
            "MPESA_TRANSACTION_TYPE",
            "CustomerPayBillOnline",
        ),
        "timeout": current_app.config.get("MPESA_TIMEOUT_SECONDS", 15),
    }


def validate_stk_request(payment, phone_number):
    """Validate local request data before marking a payment as being sent."""
    settings = _settings()
    phone = normalize_phone_number(phone_number)

    amount = Decimal(str(payment.amount))
    if amount <= 0 or amount != amount.to_integral_value():
        raise MpesaConfigurationError(
            "M-Pesa STK Push requires a positive whole-number KES amount."
        )

    return settings, phone, int(amount)


def _get_access_token(settings):
    try:
        response = requests.get(
            f"{settings['base_url']}/oauth/v1/generate",
            params={"grant_type": "client_credentials"},
            auth=(settings["consumer_key"], settings["consumer_secret"]),
            timeout=settings["timeout"],
        )
    except requests.RequestException as error:
        raise MpesaProviderError(
            "Could not connect to M-Pesa authorization. No payment prompt was sent."
        ) from error

    if not response.ok:
        raise MpesaProviderError(
            f"M-Pesa authorization returned HTTP {response.status_code}."
        )

    try:
        access_token = response.json().get("access_token")
    except (ValueError, AttributeError) as error:
        raise MpesaProviderError("M-Pesa returned an invalid authorization response.") from error

    if not access_token:
        raise MpesaProviderError("M-Pesa did not provide an access token.")
    return access_token


def _timestamp():
    return datetime.now(ZoneInfo("Africa/Nairobi")).strftime("%Y%m%d%H%M%S")


def _password(settings, timestamp):
    payload = f"{settings['shortcode']}{settings['passkey']}{timestamp}".encode()
    return base64.b64encode(payload).decode("ascii")


def initiate_stk_push(payment, phone_number):
    """Send an STK Push and return Daraja's checkout correlation identifiers."""
    settings, phone, amount = validate_stk_request(payment, phone_number)
    access_token = _get_access_token(settings)
    timestamp = _timestamp()
    payload = {
        "BusinessShortCode": settings["shortcode"],
        "Password": _password(settings, timestamp),
        "Timestamp": timestamp,
        "TransactionType": settings["transaction_type"],
        "Amount": amount,
        "PartyA": phone,
        "PartyB": settings["shortcode"],
        "PhoneNumber": phone,
        "CallBackURL": settings["callback_url"],
        "AccountReference": payment.booking.booking_reference,
        "TransactionDesc": f"Bus booking {payment.booking.booking_reference}",
    }

    try:
        response = requests.post(
            f"{settings['base_url']}/mpesa/stkpush/v1/processrequest",
            json=payload,
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=settings["timeout"],
        )
    except requests.RequestException as error:
        raise MpesaUncertainError(
            "The payment request timed out. Check the booking status before trying again."
        ) from error

    if response.status_code >= 500:
        raise MpesaUncertainError(
            "M-Pesa returned a server error; the payment request outcome is unknown."
        )
    if not response.ok:
        raise MpesaProviderError(
            f"M-Pesa rejected the request with HTTP {response.status_code}."
        )

    try:
        result = response.json()
    except ValueError as error:
        raise MpesaUncertainError(
            "M-Pesa returned an unreadable response; check the booking status."
        ) from error
    if not isinstance(result, dict):
        raise MpesaUncertainError(
            "M-Pesa returned an unexpected response; check the booking status."
        )

    if str(result.get("ResponseCode")) != "0":
        raise MpesaProviderError(
            result.get("ResponseDescription")
            or result.get("errorMessage")
            or "M-Pesa rejected the payment request."
        )

    checkout_id = result.get("CheckoutRequestID")
    merchant_id = result.get("MerchantRequestID")
    if not checkout_id or not merchant_id:
        raise MpesaUncertainError(
            "M-Pesa did not return checkout identifiers; check the booking status."
        )

    return {
        "checkout_request_id": str(checkout_id),
        "merchant_request_id": str(merchant_id),
        "customer_message": result.get(
            "CustomerMessage",
            "Check your phone and enter your M-Pesa PIN to approve payment.",
        ),
    }


def query_stk_push(checkout_request_id):
    """Ask Daraja for the authoritative result associated with a checkout ID."""
    settings = _settings()
    access_token = _get_access_token(settings)
    timestamp = _timestamp()
    payload = {
        "BusinessShortCode": settings["shortcode"],
        "Password": _password(settings, timestamp),
        "Timestamp": timestamp,
        "CheckoutRequestID": checkout_request_id,
    }

    try:
        response = requests.post(
            f"{settings['base_url']}/mpesa/stkpushquery/v1/query",
            json=payload,
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=settings["timeout"],
        )
    except requests.RequestException as error:
        raise MpesaUncertainError(
            "Could not verify the M-Pesa callback with Daraja."
        ) from error

    if not response.ok:
        raise MpesaUncertainError(
            f"M-Pesa verification returned HTTP {response.status_code}."
        )

    try:
        result = response.json()
    except ValueError as error:
        raise MpesaUncertainError(
            "M-Pesa returned an invalid transaction verification response."
        ) from error
    if not isinstance(result, dict):
        raise MpesaUncertainError(
            "M-Pesa returned an unexpected transaction verification response."
        )
    return result
