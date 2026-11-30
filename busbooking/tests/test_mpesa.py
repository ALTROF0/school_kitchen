import base64
from decimal import Decimal
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from app import create_app
from services.mpesa import (
    MpesaConfigurationError,
    initiate_stk_push,
    normalize_phone_number,
    query_stk_push,
)


class MpesaServiceTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app(
            {
                "TESTING": True,
                "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
                "MPESA_ENVIRONMENT": "sandbox",
                "MPESA_CONSUMER_KEY": "consumer-key",
                "MPESA_CONSUMER_SECRET": "consumer-secret",
                "MPESA_SHORTCODE": "174379",
                "MPESA_PASSKEY": "pass-key",
                "MPESA_CALLBACK_URL": "https://example.test/payments/mpesa/callback",
                "MPESA_TIMEOUT_SECONDS": 5,
            }
        )

    def test_phone_number_is_normalized_and_validated(self):
        self.assertEqual(normalize_phone_number("0712 345 678"), "254712345678")
        self.assertEqual(normalize_phone_number("+254 712 345 678"), "254712345678")
        with self.assertRaises(MpesaConfigurationError):
            normalize_phone_number("not a phone")

    def test_stk_push_uses_daraja_payload_and_returns_checkout_ids(self):
        auth_response = Mock(ok=True, status_code=200)
        auth_response.json.return_value = {"access_token": "temporary-token"}
        stk_response = Mock(ok=True, status_code=200)
        stk_response.json.return_value = {
            "ResponseCode": "0",
            "MerchantRequestID": "merchant-1",
            "CheckoutRequestID": "checkout-1",
            "CustomerMessage": "Prompt sent",
        }
        payment = SimpleNamespace(
            amount=Decimal("2500.00"),
            booking=SimpleNamespace(booking_reference="BB-TEST1234"),
        )

        with self.app.app_context(), patch(
            "services.mpesa.requests.get", return_value=auth_response
        ), patch("services.mpesa.requests.post", return_value=stk_response) as post:
            result = initiate_stk_push(payment, "0712345678")

        self.assertEqual(result["checkout_request_id"], "checkout-1")
        self.assertEqual(result["merchant_request_id"], "merchant-1")
        payload = post.call_args.kwargs["json"]
        self.assertEqual(payload["Amount"], 2500)
        self.assertEqual(payload["PhoneNumber"], "254712345678")
        self.assertEqual(payload["PartyA"], "254712345678")
        self.assertEqual(payload["AccountReference"], "BB-TEST1234")
        expected_password = base64.b64decode(payload["Password"]).decode()
        self.assertTrue(expected_password.startswith("174379"))
        self.assertEqual(post.call_args.kwargs["headers"]["Authorization"], "Bearer temporary-token")

    def test_stk_push_rejects_fractional_kes_amount(self):
        payment = SimpleNamespace(
            amount=Decimal("2500.50"),
            booking=SimpleNamespace(booking_reference="BB-TEST1234"),
        )
        with self.app.app_context(), self.assertRaises(MpesaConfigurationError):
            initiate_stk_push(payment, "0712345678")

    def test_stk_query_uses_checkout_reference(self):
        auth_response = Mock(ok=True, status_code=200)
        auth_response.json.return_value = {"access_token": "temporary-token"}
        query_response = Mock(ok=True, status_code=200)
        query_response.json.return_value = {
            "CheckoutRequestID": "checkout-1",
            "ResultCode": 0,
        }

        with self.app.app_context(), patch(
            "services.mpesa.requests.get", return_value=auth_response
        ), patch("services.mpesa.requests.post", return_value=query_response) as post:
            result = query_stk_push("checkout-1")

        self.assertEqual(result["ResultCode"], 0)
        self.assertEqual(post.call_args.kwargs["json"]["CheckoutRequestID"], "checkout-1")
        self.assertTrue(post.call_args.args[0].endswith("/mpesa/stkpushquery/v1/query"))


if __name__ == "__main__":
    unittest.main()
