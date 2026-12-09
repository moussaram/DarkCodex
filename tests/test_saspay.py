"""Tests de non-régression pour l'intégration SasPay."""
import hashlib
import hmac
import json
import os
import unittest
from unittest import mock

from server import saspay


class FakeResponse:
    def __init__(self, status=200, body=None, headers=None):
        self.status_code = status
        self.ok = 200 <= status < 400
        self._body = body
        self.headers = headers or {}

    def json(self):
        if self._body is None:
            raise ValueError("not json")
        return self._body


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.trust_env = True
        self.calls = []
        self.closed = False

    def request(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    def close(self):
        self.closed = True


class SasPayConfigurationTests(unittest.TestCase):
    def test_test_key_selects_sandbox_automatically(self):
        with mock.patch.dict(os.environ, {"SASPAY_API_KEY": "sk_test_demo"}, clear=True):
            self.assertEqual(saspay.environnement(), "test")
            self.assertEqual(saspay.api_base(), saspay.TEST_API_BASE)

    def test_live_key_selects_live_automatically(self):
        with mock.patch.dict(os.environ, {"SASPAY_API_KEY": "sk_live_demo"}, clear=True):
            self.assertEqual(saspay.api_base(), saspay.LIVE_API_BASE)

    def test_legacy_key_name_remains_supported(self):
        with mock.patch.dict(os.environ, {"SASPAY_SECRET_KEY": "sk_test_legacy"}, clear=True):
            self.assertEqual(saspay.secret_key(), "sk_test_legacy")

    def test_environment_key_mismatch_is_rejected(self):
        with mock.patch.dict(os.environ, {
            "SASPAY_API_KEY": "sk_test_demo", "SASPAY_ENVIRONMENT": "live"
        }, clear=True):
            with self.assertRaises(saspay.SasPayError):
                saspay.api_base()

    def test_custom_api_base_cannot_redirect_secret_to_other_host(self):
        with mock.patch.dict(os.environ, {
            "SASPAY_API_KEY": "sk_live_demo",
            "SASPAY_API_BASE": "https://attacker.example/api/v1",
        }, clear=True):
            with self.assertRaises(saspay.SasPayError):
                saspay.api_base()

    def test_diagnostic_never_returns_api_key_or_webhook_secret(self):
        with mock.patch.dict(os.environ, {
            "SASPAY_API_KEY": "sk_test_supersecret",
            "SASPAY_WEBHOOK_SECRET": "whsec_supersecret",
        }, clear=True):
            diagnostic = saspay.configuration_publique_interne()
        serialized = json.dumps(diagnostic)
        self.assertTrue(diagnostic["configured"])
        self.assertNotIn("supersecret", serialized)


class SasPayRequestTests(unittest.TestCase):
    def test_checkout_uses_official_payload_and_https_provider_url(self):
        response = FakeResponse(body={
            "success": True,
            "data": {
                "id": "session-123",
                "checkout_url": "https://pay.saspay.me/checkout/abc",
            },
        })
        session = FakeSession([response])
        with mock.patch.dict(os.environ, {"SASPAY_API_KEY": "sk_test_demo"}, clear=True):
            with mock.patch("server.saspay.requests.Session", return_value=session):
                result = saspay.creer_session(
                    montant=2500, description="DarkCodex Pro",
                    email="client@example.com", nom="Client",
                    return_url="https://darkcodex.example/retour",
                    metadata={"plan": "pro"},
                )
        self.assertEqual(result["id"], "session-123")
        args, kwargs = session.calls[0]
        self.assertEqual(args[0], "POST")
        self.assertTrue(args[1].endswith("/checkout-sessions/"))
        self.assertEqual(kwargs["json"]["amount"], "2500.00")
        self.assertEqual(kwargs["json"]["country"], "BJ")
        self.assertEqual(kwargs["json"]["currency"], "XOF")
        self.assertEqual(kwargs["timeout"], (5, 20))
        self.assertFalse(session.trust_env)
        self.assertTrue(session.closed)

    def test_checkout_rejects_untrusted_redirect_host(self):
        response = FakeResponse(body={
            "id": "session-123", "checkout_url": "https://evil.example/pay"
        })
        session = FakeSession([response])
        with mock.patch.dict(os.environ, {"SASPAY_API_KEY": "sk_test_demo"}, clear=True):
            with mock.patch("server.saspay.requests.Session", return_value=session):
                with self.assertRaises(saspay.SasPayError):
                    saspay.creer_session(
                        montant=500, description="Plan", email="a@b.com", nom="A"
                    )

    def test_api_error_envelope_is_not_treated_as_success(self):
        response = FakeResponse(body={
            "success": False, "error": {"code": "merchant_suspended", "message": "Compte suspendu"}
        })
        session = FakeSession([response])
        with mock.patch.dict(os.environ, {"SASPAY_API_KEY": "sk_test_demo"}, clear=True):
            with mock.patch("server.saspay.requests.Session", return_value=session):
                with self.assertRaisesRegex(saspay.SasPayError, "Compte suspendu"):
                    saspay._appel("GET", "/countries/")

    def test_post_is_not_retried_after_server_error(self):
        response = FakeResponse(status=503, body={"error": {"message": "indisponible"}})
        session = FakeSession([response])
        with mock.patch.dict(os.environ, {"SASPAY_API_KEY": "sk_test_demo"}, clear=True):
            with mock.patch("server.saspay.requests.Session", return_value=session):
                with self.assertRaises(saspay.SasPayError):
                    saspay._appel("POST", "/checkout-sessions/", {"amount": "500.00"})
        self.assertEqual(len(session.calls), 1)

    def test_get_retries_temporary_429(self):
        session = FakeSession([
            FakeResponse(status=429, body={"error": {"message": "rate limited"}}, headers={"Retry-After": "0"}),
            FakeResponse(body={"success": True, "data": {"status": "PAID"}}),
        ])
        with mock.patch.dict(os.environ, {"SASPAY_API_KEY": "sk_test_demo"}, clear=True):
            with mock.patch("server.saspay.requests.Session", return_value=session):
                with mock.patch("server.saspay.time.sleep"):
                    result = saspay._appel("GET", "/checkout-sessions/x/status/")
        self.assertEqual(result["status"], "PAID")
        self.assertEqual(len(session.calls), 2)

    def test_non_json_error_is_reported_without_echoing_body(self):
        response = FakeResponse(status=403, body=None)
        session = FakeSession([response])
        with mock.patch.dict(os.environ, {"SASPAY_API_KEY": "sk_test_demo"}, clear=True):
            with mock.patch("server.saspay.requests.Session", return_value=session):
                with self.assertRaisesRegex(saspay.SasPayError, "non JSON"):
                    saspay._appel("GET", "/countries/")

    def test_transaction_listing_uses_official_filters_and_cursor_pagination(self):
        session = FakeSession([FakeResponse(body={
            "success": True,
            "data": {"next": "cursor-next", "results": [{"status": "SUCCESS"}]},
        })])
        with mock.patch.dict(os.environ, {"SASPAY_API_KEY": "sk_test_demo"}, clear=True):
            with mock.patch("server.saspay.requests.Session", return_value=session):
                result = saspay.lister_transactions(
                    status="success", search="DarkCodex", page_size=999, cursor="next-token"
                )
        self.assertEqual(result["results"][0]["status"], "SUCCESS")
        params = session.calls[0][1]["params"]
        self.assertEqual(params["status"], "SUCCESS")
        self.assertEqual(params["page_size"], 200)
        self.assertEqual(params["search"], "DarkCodex")
        self.assertEqual(params["cursor"], "next-token")

    def test_connection_test_checks_authenticated_rates_and_country(self):
        with mock.patch("server.saspay.mes_tarifs", return_value=[
            {"country_code": "BJ", "network_code": "mtn_bj"}
        ]) as rates, mock.patch("server.saspay.lister_pays", return_value=[
            {"iso_code": "BJ", "name": "Bénin"}
        ]):
            with mock.patch.dict(os.environ, {"SASPAY_API_KEY": "sk_test_demo"}, clear=True):
                result = saspay.tester_connexion()
        rates.assert_called_once()
        self.assertTrue(result["ok"])
        self.assertEqual(result["environment"], "test")
        self.assertTrue(result["benin_disponible"])
        self.assertEqual(result["reseaux_configures"], 1)

    def test_transaction_listing_rejects_unknown_status_filter(self):
        with self.assertRaises(saspay.SasPayError):
            saspay.lister_transactions(status="UNKNOWN")

    def test_list_endpoint_accepts_data_array_envelope(self):
        session = FakeSession([FakeResponse(body={"success": True, "data": [{"iso_code": "BJ"}]})])
        with mock.patch.dict(os.environ, {"SASPAY_API_KEY": "sk_test_demo"}, clear=True):
            with mock.patch("server.saspay.requests.Session", return_value=session):
                result = saspay.lister_pays()
        self.assertEqual(result, [{"iso_code": "BJ"}])

    def test_checkout_session_id_rejects_path_injection(self):
        for invalid in ("../transactions", "abc/def", "abc?x=1", "", "x" * 129):
            with self.subTest(invalid=invalid):
                with self.assertRaises(saspay.SasPayError):
                    saspay.statut_session(invalid)

    def test_checkout_session_id_accepts_safe_identifier(self):
        session = FakeSession([FakeResponse(body={"success": True, "data": {"status": "PAID"}})])
        with mock.patch.dict(os.environ, {"SASPAY_API_KEY": "sk_test_demo"}, clear=True):
            with mock.patch("server.saspay.requests.Session", return_value=session):
                result = saspay.statut_session("session_123-ABC")
        self.assertEqual(result["status"], "PAID")
        self.assertTrue(session.calls[0][0][1].endswith("/checkout-sessions/session_123-ABC/status/"))

    def test_amount_is_decimal_string_and_positive(self):
        self.assertEqual(saspay._montant_decimal(1250), "1250.00")
        with self.assertRaises(saspay.SasPayError):
            saspay._montant_decimal(0)


class SasPayWebhookTests(unittest.TestCase):
    def test_signature_uses_timestamp_dot_raw_body(self):
        body = b'{"event":"transaction.success","data":{"id":"abc"}}'
        timestamp = "1760000000"
        secret = "webhook-secret"
        signed = timestamp.encode() + b"." + body
        signature = hmac.new(secret.encode(), signed, hashlib.sha256).hexdigest()
        self.assertTrue(saspay.verifier_signature(body, signature, timestamp, secret, 1760000000))
        self.assertFalse(saspay.verifier_signature(body + b" ", signature, timestamp, secret, 1760000000))

    def test_old_webhook_is_rejected(self):
        self.assertFalse(saspay.verifier_signature(b"{}", "x", "100", "secret", 1000))


if __name__ == "__main__":
    unittest.main()
