import os
import unittest
from unittest.mock import patch

import httpx

from hse_canteen.cloud_client import CloudAIError, generate_json


class CloudClientTests(unittest.IsolatedAsyncioTestCase):
    async def test_missing_settings_are_rejected(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(CloudAIError):
                await generate_json("system", "user")

    async def test_successful_chat_completion(self):
        def handler(request: httpx.Request) -> httpx.Response:
            self.assertEqual(request.url.path, "/v1/chat/completions")
            self.assertEqual(request.headers["Authorization"], "Bearer test-key")
            body = __import__("json").loads(request.content)
            self.assertEqual(body["model"], "test-model")
            self.assertEqual(body["response_format"], {"type": "json_object"})
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": '{"max_price": 250}'}}]},
            )

        with patch.dict(os.environ, {
            "AI_API_BASE_URL": "https://example.test/v1",
            "AI_API_KEY": "test-key",
            "AI_MODEL": "test-model",
        }, clear=True):
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                result = await generate_json("system instructions", "find soup", client)

        self.assertEqual(result, '{"max_price": 250}')

    async def test_rate_limit_has_clear_error(self):
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(429, json={"error": {"message": "rate limit"}})

        with patch.dict(os.environ, {
            "AI_API_BASE_URL": "https://example.test/v1",
            "AI_API_KEY": "test-key",
            "AI_MODEL": "test-model",
        }, clear=True):
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                with self.assertRaisesRegex(CloudAIError, "лимит"):
                    await generate_json("system", "user", client)


if __name__ == "__main__":
    unittest.main()
