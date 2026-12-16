"""Offline protocol fixture: signed OIDC identities and completed Responses SSE.

Never selected by production code. Used by unit/integration/browser checks only.
"""

import json
import time
from urllib.parse import parse_qs

import httpx
import jwt
from app.chatgpt import ISSUER, JWKS, RESOURCE, REVOKE, SCOPES, TOKEN, ChatGPT
from app.rsa_jwt import RS256
from Cryptodome.PublicKey import RSA


class FixtureProvider:
    def __init__(self, key=None):
        self.key = key or RSA.generate(2048)
        self.nonce = None
        self.scopes = SCOPES
        self.claims = {}
        self.requests = []
        self.status = 200
        self.event = "complete"
        self.text = None
        self.on_generate = None
        self.refresh_error = None
        self.revocation_error = False
        self.token_number = 0
        self.bad_signature = False

    def handle(self, request):
        self.requests.append(request)
        url = str(request.url)
        if url == JWKS:
            key = RS256.to_jwk(self.key.publickey(), as_dict=True)
            return httpx.Response(
                200,
                json={
                    "keys": [{**key, "kid": "up-fixture", "alg": "RS256", "use": "sig"}]
                },
            )
        if url == TOKEN:
            form = parse_qs(request.content.decode())
            if form["grant_type"] == ["refresh_token"] and self.refresh_error:
                return httpx.Response(400, json={"error": self.refresh_error})
            self.token_number += 1
            claims = {
                "iss": ISSUER,
                "aud": form["client_id"][0],
                "sub": "fixture-person",
                "email": "ai-fixture@example.test",
                "iat": int(time.time()),
                "exp": int(time.time()) + 3600,
                "nonce": self.nonce,
                **self.claims,
            }
            identity = jwt.encode(
                claims, self.key, algorithm="RS256", headers={"kid": "up-fixture"}
            )
            if self.bad_signature:
                identity = identity[:-4] + "AAAA"
            return httpx.Response(
                200,
                json={
                    "token_type": "Bearer",
                    "access_token": f"FAKE_PRIVATE_ACCESS_{self.token_number}",
                    "refresh_token": f"FAKE_PRIVATE_REFRESH_{self.token_number}",
                    "id_token": identity,
                    "scope": self.scopes,
                    "expires_in": 3600,
                },
            )
        if url == REVOKE:
            return httpx.Response(503 if self.revocation_error else 200)
        if url == RESOURCE + "/models":
            return httpx.Response(
                200,
                json={
                    "models": [
                        {
                            "slug": "fixture-model",
                            "display_name": "Model kiểm thử",
                            "visibility": "list",
                        },
                        {
                            "slug": "hidden",
                            "display_name": "Hidden",
                            "visibility": "hidden",
                        },
                    ]
                },
            )
        if url == RESOURCE + "/responses":
            body = json.loads(request.content)
            if self.on_generate:
                self.on_generate(body)
            if self.status != 200:
                return httpx.Response(
                    self.status,
                    json={
                        "error": {
                            "code": "subscription_sharing_usage_limit_exceeded",
                            "message": "PRIVATE_PROVIDER_DIAGNOSTIC",
                        }
                    },
                )
            if self.event == "timeout":
                raise httpx.ReadTimeout("PRIVATE_PROVIDER_DIAGNOSTIC")
            if self.event == "incomplete":
                return httpx.Response(
                    200,
                    text='data: {"type":"response.created"}\n\n',
                    headers={"content-type": "text/event-stream"},
                )
            if self.event == "limit":
                return httpx.Response(
                    200,
                    text='data: {"type":"response.failed","response":{"error":{"code":"subscription_sharing_usage_limit_exceeded"}}}\n\n',
                    headers={"content-type": "text/event-stream"},
                )
            prompt = body["input"][0]["content"]
            prefix = prompt.split("\nUser request", 1)[0]
            context = json.loads(prefix[prefix.index("{") :])
            day = context["weekStart"]
            text = (
                self.text
                if self.text is not None
                else json.dumps(
                    {
                        "items": [
                            {
                                "kind": "task",
                                "title": "Ôn bài theo kế hoạch AI",
                                "dayDate": day,
                                "startAt": day + "T02:00:00Z",
                                "endAt": day + "T03:00:00Z",
                                "payload": {"priority": "high", "estimateMinutes": 60},
                            }
                        ],
                        "rationale": "Một mục để bạn xem trước và xác nhận.",
                    }
                )
            )
            event = {
                "type": "response.completed",
                "response": {
                    "status": "completed",
                    "output": [
                        {
                            "type": "message",
                            "content": [{"type": "output_text", "text": text}],
                        }
                    ],
                    "usage": {"input_tokens": 20, "output_tokens": 30},
                },
            }
            return httpx.Response(
                200,
                text="data: " + json.dumps(event) + "\n\n",
                headers={"content-type": "text/event-stream"},
            )
        raise AssertionError("Unexpected provider endpoint in offline fixture")


class FixtureChatGPT(ChatGPT):
    def __init__(self, directory, provider):
        super().__init__(
            directory, enabled=True, transport=httpx.MockTransport(provider.handle)
        )
        self.provider = provider

    def finish(self, attempt, query):
        self.provider.nonce = attempt["nonce"]
        return super().finish(attempt, query)
