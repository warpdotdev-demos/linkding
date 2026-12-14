from unittest.mock import patch

from django.http import HttpResponse
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse

from bookmarks.middlewares import ApiCorsMiddleware
from bookmarks.tests.helpers import BookmarkFactoryMixin

ALLOWED_ORIGIN = "https://client.example"


class ApiCorsMiddlewareTestCase(TestCase, BookmarkFactoryMixin):
    def setUp(self):
        self.api_url = reverse("linkding:bookmark-list")

    @override_settings(LD_CORS_ALLOWED_ORIGINS="")
    def test_disabled_preflight_uses_normal_authentication(self):
        response = self.client.options(
            self.api_url,
            headers={
                "Origin": ALLOWED_ORIGIN,
                "Access-Control-Request-Method": "GET",
            },
        )

        self.assertEqual(response.status_code, 401)
        self.assertNotIn("Access-Control-Allow-Origin", response)
        self.assertNotIn("Origin", response.get("Vary", "").split(", "))

    @override_settings(
        LD_CORS_ALLOWED_ORIGINS=ALLOWED_ORIGIN, LD_CONTEXT_PATH="linkding/"
    )
    def test_api_scope_respects_context_path_and_segment_boundary(self):
        middleware = ApiCorsMiddleware(lambda request: HttpResponse())
        factory = RequestFactory(headers={"Origin": ALLOWED_ORIGIN})

        response = middleware(factory.get("/linkding/api/bookmarks/"))
        self.assertEqual(response["Access-Control-Allow-Origin"], ALLOWED_ORIGIN)

        for path in ("/api/bookmarks/", "/linkding/api-other/"):
            with self.subTest(path=path):
                response = middleware(factory.get(path))
                self.assertNotIn("Access-Control-Allow-Origin", response)

    @override_settings(LD_CORS_ALLOWED_ORIGINS=ALLOWED_ORIGIN)
    def test_preflight_bypasses_authentication_and_allows_token_and_json_headers(self):
        with patch(
            "bookmarks.api.auth.LinkdingTokenAuthentication.authenticate",
            side_effect=AssertionError("Authentication must not run on preflight"),
        ) as auth:
            response = self.client.options(
                self.api_url,
                headers={
                    "Origin": ALLOWED_ORIGIN,
                    "Access-Control-Request-Method": "PATCH",
                    "Access-Control-Request-Headers": "authorization, content-type",
                },
            )

        auth.assert_not_called()
        self.assertEqual(response.status_code, 204)
        self.assertEqual(response["Access-Control-Allow-Origin"], ALLOWED_ORIGIN)
        self.assertIn("PATCH", response["Access-Control-Allow-Methods"].split(", "))
        self.assertCountEqual(
            response["Access-Control-Allow-Headers"].lower().split(", "),
            ["authorization", "content-type"],
        )
        self.assertNotIn("Access-Control-Allow-Credentials", response)

    @override_settings(LD_CORS_ALLOWED_ORIGINS=ALLOWED_ORIGIN)
    def test_actual_api_requests_keep_authentication_and_vary_on_origin(self):
        response = self.client.get(self.api_url, headers={"Origin": ALLOWED_ORIGIN})
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response["Access-Control-Allow-Origin"], ALLOWED_ORIGIN)
        self.assertIn("Accept", response["Vary"].split(", "))
        self.assertIn("Origin", response["Vary"].split(", "))

        token = self.setup_api_token()
        response = self.client.get(
            self.api_url,
            headers={"Origin": ALLOWED_ORIGIN, "Authorization": f"Token {token.key}"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Access-Control-Allow-Origin"], ALLOWED_ORIGIN)
        self.assertNotIn("Access-Control-Allow-Credentials", response)

        self.client.force_login(token.user)
        response = self.client.get(self.api_url)
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("Access-Control-Allow-Origin", response)
        self.assertIn("Origin", response["Vary"].split(", "))

        response = self.client.get(self.api_url, headers={"Origin": ALLOWED_ORIGIN})
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("Access-Control-Allow-Credentials", response)

    @override_settings(LD_CORS_ALLOWED_ORIGINS=ALLOWED_ORIGIN)
    def test_denied_origin_gets_no_cors_grant(self):
        response = self.client.options(
            self.api_url,
            headers={
                "Origin": f"{ALLOWED_ORIGIN}.other.example",
                "Access-Control-Request-Method": "PATCH",
            },
        )

        self.assertEqual(response.status_code, 204)
        self.assertNotIn("Access-Control-Allow-Origin", response)
        self.assertNotIn("Access-Control-Allow-Methods", response)
        self.assertIn("Origin", response["Vary"].split(", "))

    @override_settings(LD_CORS_ALLOWED_ORIGINS=ALLOWED_ORIGIN)
    def test_ordinary_options_and_non_api_paths_are_not_preflighted(self):
        response = self.client.options(self.api_url, headers={"Origin": ALLOWED_ORIGIN})
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response["Access-Control-Allow-Origin"], ALLOWED_ORIGIN)
        self.assertNotIn("Access-Control-Allow-Methods", response)

        response = self.client.options(
            reverse("login"),
            headers={
                "Origin": ALLOWED_ORIGIN,
                "Access-Control-Request-Method": "GET",
            },
        )
        self.assertNotIn("Access-Control-Allow-Origin", response)
        self.assertNotIn("Origin", response.get("Vary", "").split(", "))

    @override_settings(
        LD_CORS_ALLOWED_ORIGINS=(
            f"{ALLOWED_ORIGIN}, custom+scheme://client, https://[::1]:8080/, "
            "no-scheme, https:///no-host, https://*.example, null, "
            "https://client.example/path, https://client.example?, "
            "https://client.example#, https://user@client.example, "
            "https://client.example:65536, https://[::not-an-ip], "
            "https://invalid host.example"
        )
    )
    def test_config_accepts_valid_origins_and_logs_invalid_entries(self):
        with self.assertLogs("bookmarks.middlewares", "WARNING") as logs:
            response = self.client.get(self.api_url, headers={"Origin": ALLOWED_ORIGIN})
        self.assertEqual(response["Access-Control-Allow-Origin"], ALLOWED_ORIGIN)
        self.assertEqual(len(logs.records), 11)

        for origin in ("custom+scheme://client", "https://[::1]:8080"):
            with self.subTest(origin=origin):
                response = self.client.get(self.api_url, headers={"Origin": origin})
                self.assertEqual(response["Access-Control-Allow-Origin"], origin)

        response = self.client.get(self.api_url, headers={"Origin": "null"})
        self.assertNotIn("Access-Control-Allow-Origin", response)
