import os
import unittest
from unittest.mock import patch

import httpx
from fastapi import FastAPI

from backend.routers.auth import router


# Test the real endpoint without starting the graphs or connecting to Postgres.
app = FastAPI()
app.include_router(router, prefix="/auth")
AsyncClient = httpx.AsyncClient
USER_ID = "c5036749-5e80-41b2-bf2b-126ed38e6329"


class AuthTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        env = patch.dict(os.environ, {
            "SUPABASE_URL": "https://example.supabase.co",
            "SUPABASE_PUBLISHABLE_KEY": "test-publishable-key",
        })
        env.start()
        self.addCleanup(env.stop)
        self.client = AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")
        self.addAsyncCleanup(self.client.aclose)

    async def request_with_provider(self, handler, token="test-access-token"):
        transport = httpx.MockTransport(handler)
        with patch(
            "backend.services.auth_service.httpx.AsyncClient",
            side_effect=lambda **kwargs: AsyncClient(transport=transport, **kwargs),
        ):
            return await self.client.get(
                "/auth/me", headers={"Authorization": f"Bearer {token}"}
            )

    async def test_valid_token_returns_only_verified_identity(self):
        def provider(request):
            self.assertEqual(str(request.url), "https://example.supabase.co/auth/v1/user")
            self.assertEqual(request.headers["apikey"], "test-publishable-key")
            self.assertEqual(request.headers["Authorization"], "Bearer test-access-token")
            return httpx.Response(200, json={
                "id": USER_ID, "email": "user@example.com",
                "user_metadata": {"private_field": "not returned"},
            })

        response = await self.request_with_provider(provider)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"id": USER_ID, "email": "user@example.com"})

    async def test_missing_or_wrong_auth_scheme_never_contacts_provider(self):
        with patch("backend.services.auth_service.httpx.AsyncClient") as client:
            for header in ({}, {"Authorization": "Basic abc"}, {"Authorization": "Bearer"}):
                response = await self.client.get("/auth/me", headers=header)
                self.assertEqual(response.status_code, 401)
                self.assertEqual(response.headers["www-authenticate"], "Bearer")
            client.assert_not_called()

    async def test_rejected_tokens_return_401_without_provider_details(self):
        for status in (401, 403):
            response = await self.request_with_provider(
                lambda request: httpx.Response(status, json={"secret": "upstream detail"})
            )
            self.assertEqual(response.status_code, 401)
            self.assertNotIn("upstream detail", response.text)

    async def test_provider_failure_returns_503(self):
        for status in (429, 500, 503, 302):
            response = await self.request_with_provider(
                lambda request: httpx.Response(status)
            )
            self.assertEqual(response.status_code, 503)

    async def test_provider_timeout_returns_503(self):
        def provider(request):
            raise httpx.ReadTimeout("sensitive connection details", request=request)

        response = await self.request_with_provider(provider)
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("sensitive", response.text)

    async def test_invalid_provider_payload_cannot_authenticate(self):
        for payload in ({}, {"id": "not-a-user-id"}, {"id": USER_ID, "email": 123}):
            response = await self.request_with_provider(
                lambda request: httpx.Response(200, json=payload)
            )
            self.assertEqual(response.status_code, 503)
        response = await self.request_with_provider(
            lambda request: httpx.Response(200, text="not JSON")
        )
        self.assertEqual(response.status_code, 503)

    async def test_missing_configuration_returns_503_without_network(self):
        with patch.dict(os.environ, {"SUPABASE_URL": ""}):
            with patch("backend.services.auth_service.httpx.AsyncClient") as client:
                response = await self.client.get(
                    "/auth/me", headers={"Authorization": "Bearer token"}
                )
                self.assertEqual(response.status_code, 503)
                client.assert_not_called()

    async def test_each_request_uses_its_own_token(self):
        tokens = []

        def provider(request):
            tokens.append(request.headers["Authorization"])
            return httpx.Response(200, json={"id": USER_ID})

        for token in ("first-user", "second-user"):
            response = await self.request_with_provider(provider, token)
            self.assertEqual(response.status_code, 200)
        self.assertEqual(tokens, ["Bearer first-user", "Bearer second-user"])


if __name__ == "__main__":
    unittest.main()
