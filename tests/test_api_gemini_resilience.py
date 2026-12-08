"""Regression tests for API proxy handling and Gemini token accounting."""

import io
import json
import unittest
from email.message import Message
from unittest import mock
from urllib.error import HTTPError

from darkcodex import cli
from server import gemini


class FakeResponse:
    status = 200

    def __init__(self, body):
        self._body = body
        self.headers = {"Content-Type": "application/json"}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return self._body


class ApiClientTests(unittest.TestCase):
    def test_api_call_sends_json_accept_and_identifiable_user_agent(self):
        response = FakeResponse(b'{"ok":true}')
        class FakeOpener:
            def open(self, request, timeout=0):
                self.request = request
                return response

        opener = FakeOpener()
        with mock.patch.object(cli, "API_BASE", "https://api.example.test"), mock.patch(
            "urllib.request.build_opener", return_value=opener
        ) as build_opener:
            status, data = cli.api_call("/chat", method="POST", payload={"message": "salut"}, token="dkx_test")

        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])
        request = opener.request
        self.assertEqual(build_opener.call_args.args[0].proxies, {})
        self.assertEqual(request.get_header("Accept"), "application/json")
        self.assertIn("DarkCodex/", request.get_header("User-agent"))
        self.assertEqual(request.get_header("Authorization"), "Bearer dkx_test")
        self.assertEqual(json.loads(request.data.decode("utf-8")), {"message": "salut"})
 
    def test_api_call_reports_html_403_edge_headers_without_exposing_body(self):
        headers = Message()
        headers["Content-Type"] = "text/html"
        headers["Server"] = "edge-proxy"
        error = HTTPError(
            "https://api.example.test/chat",
            403,
            "Blocked",
            headers,
            io.BytesIO(b"<html><title>Blocked</title><body>private edge details</body></html>"),
        )

        class FakeOpener:
            def open(self, request, timeout=0):
                raise error

        with mock.patch.object(cli, "API_BASE", "https://api.example.test"), mock.patch(
            "urllib.request.build_opener", return_value=FakeOpener()
        ):
            status, data = cli.api_call("/chat", method="POST", payload={"message": "salut"})

        self.assertEqual(status, 403)
        self.assertIn("edge-proxy", data["detail"])
        self.assertIn("URL appelée: https://api.example.test", data["detail"])
        self.assertNotIn("private edge details", data["detail"])



class GeminiTokenTests(unittest.TestCase):
    def test_count_tokens_uses_local_estimate_when_proxy_returns_html_403(self):
        headers = Message()
        headers["Content-Type"] = "text/html"
        error = HTTPError(
            "https://generativelanguage.googleapis.com/countTokens",
            403,
            "Blocked",
            headers,
            io.BytesIO(b"<html><title>Blocked</title></html>"),
        )
        system = {"parts": [{"text": "You are DarkCodex."}]}
        contents = [{"role": "user", "parts": [{"text": "Explique ce projet."}]}]

        with mock.patch("urllib.request.urlopen", side_effect=error):
            count = gemini._compter_tokens("key", "gemini-2.5-flash", system, contents, 10)

        self.assertGreater(count, 0)
        self.assertEqual(count, gemini._estimer_tokens(system, contents))

    def test_count_tokens_uses_estimate_when_network_is_unavailable(self):
        system = {"parts": [{"text": "You are DarkCodex."}]}
        contents = [{"role": "user", "parts": [{"text": "Explique ce projet."}]}]

        with mock.patch("urllib.request.urlopen", side_effect=OSError("network down")):
            count = gemini._compter_tokens("key", "gemini-2.5-flash", system, contents, 10)

        self.assertEqual(count, gemini._estimer_tokens(system, contents))

    def test_count_tokens_request_does_not_put_model_inside_generate_request(self):
        system = {"parts": [{"text": "system"}]}
        contents = [{"role": "user", "parts": [{"text": "hello"}]}]
        response = FakeResponse(b'{"totalTokens":7}')

        with mock.patch("urllib.request.urlopen", return_value=response) as open_url:
            count = gemini._compter_tokens("key", "gemini-2.5-flash", system, contents, 10)

        request = open_url.call_args.args[0]
        body = json.loads(request.data.decode("utf-8"))
        self.assertEqual(count, 7)
        self.assertNotIn("model", body["generateContentRequest"])

    def test_generation_charges_estimated_tokens_when_usage_metadata_is_missing(self):
        payload = {
            "candidates": [{
                "content": {"parts": [{"text": "Réponse correcte."}]},
                "finishReason": "STOP",
            }]
        }
        response = FakeResponse(json.dumps(payload).encode("utf-8"))
        with mock.patch.dict("os.environ", {"GEMINI_API_KEY": "test-key"}), mock.patch.object(
            gemini, "_compter_tokens", return_value=10
        ), mock.patch("urllib.request.urlopen", return_value=response):
            answer, used = gemini.appeler_gemini("Bonjour", budget_tokens=1000)

        self.assertEqual(answer, "Réponse correcte.")
        self.assertGreater(used, 0)


if __name__ == "__main__":
    unittest.main()
