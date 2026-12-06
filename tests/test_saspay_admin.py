"""Contrôle d'accès aux routes de consultation du compte marchand SasPay."""
import os
import unittest
from unittest import mock

try:
    from fastapi.testclient import TestClient
    from server import main
except Exception:
    TestClient = None
    main = None

skip = unittest.skipIf(TestClient is None, "fastapi + httpx requis")


@skip
class SasPayAdminRoutesTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(main.app)
        self.env = mock.patch.dict(os.environ, {"SASPAY_ADMIN_TOKEN": "admin-token-test"})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.client.close()

    def test_admin_routes_reject_missing_or_invalid_token(self):
        self.assertEqual(self.client.get("/admin/saspay/transactions").status_code, 401)
        response = self.client.get(
            "/admin/saspay/transactions",
            headers={"X-SasPay-Admin-Token": "wrong-token"},
        )
        self.assertEqual(response.status_code, 401)

    def test_transactions_route_requires_admin_token_and_uses_provider_client(self):
        with mock.patch.object(main.saspay, "lister_transactions", return_value={"results": []}) as listing:
            response = self.client.get(
                "/admin/saspay/transactions?status=SUCCESS&page_size=25&search=DKX",
                headers={"X-SasPay-Admin-Token": "admin-token-test"},
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"results": []})
        listing.assert_called_once_with(status="SUCCESS", search="DKX", page_size=25, cursor="")

    def test_diagnostic_never_exposes_provider_secrets(self):
        with mock.patch.dict(os.environ, {
            "SASPAY_API_KEY": "sk_test_private",
            "SASPAY_WEBHOOK_SECRET": "whsec_private",
        }):
            response = self.client.get(
                "/admin/saspay/diagnostic",
                headers={"X-SasPay-Admin-Token": "admin-token-test"},
            )
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("private", response.text)
        self.assertTrue(response.json()["configured"])


if __name__ == "__main__":
    unittest.main()
