"""Model-level failover, cooldowns and worker lease budgets without live calls."""

import json
from types import SimpleNamespace

import httpx
import pytest
from app.ai_fallback import generate_with_fallback
from app.ai_queue import chain_lease_seconds
from app.common import Problem
from app.gemini_models import GEMINI_MODELS
from app.llm_provider import APIKeyProvider


def provider(models, outcomes, calls, *, timeout=15):
    def handle(request):
        body = json.loads(request.content)
        model = body["model"]
        calls.append((model, body, request.extensions["timeout"]))
        outcome = outcomes[model]
        if outcome == "timeout":
            raise httpx.ReadTimeout("synthetic timeout")
        if isinstance(outcome, int):
            return httpx.Response(outcome, headers={"retry-after": "120"})
        return httpx.Response(
            200, json={"choices": [{"message": {"content": outcome}}]}
        )

    return APIKeyProvider(
        api_key="test-only",
        models=models,
        transport=httpx.MockTransport(handle),
        timeout_seconds=timeout,
    )


def consume(raw, usage, name, model):
    if raw != '{"valid":true}':
        raise Problem(422, "Invalid schedule")
    return name, model


@pytest.mark.parametrize("failure", [429, 503, 404, "timeout", "invalid schedule"])
def test_next_gemini_precedes_other_providers_and_stops_on_valid_result(failure):
    calls = []
    primary = provider(
        ["strong", "light", "unused"],
        {
            "strong": failure,
            "light": '{"valid":true}',
            "unused": 503,
        },
        calls,
    )
    backup = provider(["groq"], {"groq": '{"valid":true}'}, calls)
    third = provider(["openrouter"], {"openrouter": '{"valid":true}'}, calls)
    assert generate_with_fallback(primary, backup, "test", consume, third=third) == (
        "api-key",
        "light",
    )
    assert [c[0] for c in calls] == ["strong", "light"]
    assert calls[0][1]["reasoning_effort"] == "low"
    assert calls[0][2]["read"] == 15 and calls[0][2]["connect"] == 5


def test_every_gemini_is_tried_before_groq_then_openrouter():
    calls = []
    primary = provider(GEMINI_MODELS, dict.fromkeys(GEMINI_MODELS, 503), calls)
    backup = provider(["groq-a", "groq-b"], {"groq-a": 429, "groq-b": 503}, calls)
    third = provider(["openrouter"], {"openrouter": '{"valid":true}'}, calls)
    assert generate_with_fallback(primary, backup, "test", consume, third=third) == (
        "openrouter",
        "openrouter",
    )
    assert [c[0] for c in calls] == [*GEMINI_MODELS, "groq-a", "groq-b", "openrouter"]


def test_cooldown_affects_only_failed_model_and_expires(monkeypatch):
    clock = [1000]
    monkeypatch.setattr(
        "app.llm_provider.time", SimpleNamespace(monotonic=lambda: clock[0])
    )
    calls = []
    primary = provider(
        ["strong", "light"], {"strong": 429, "light": '{"valid":true}'}, calls
    )
    for _ in range(2):
        assert generate_with_fallback(primary, None, "test", consume)[1] == "light"
    assert [c[0] for c in calls] == ["strong", "light", "light"]
    assert not primary.available("strong") and primary.available("light")
    assert primary.available() and primary.cooldown_until == 0
    clock[0] += 121
    assert primary.available("strong")
    generate_with_fallback(primary, None, "test", consume)
    assert [c[0] for c in calls][-2:] == ["strong", "light"]
    primary.cool_down("light", 200)
    assert not primary.available() and primary.cooldown_until == clock[0] + 120


def test_validation_repair_stays_bounded_across_all_models():
    calls, repairs = [], []
    primary = provider(
        ["a", "b", "c"], dict.fromkeys(["a", "b", "c"], "invalid"), calls
    )
    backup = provider(["groq"], {"groq": '{"valid":true}'}, calls)

    def repair(*_):
        repairs.append(True)
        return "fixed prompt"

    assert (
        generate_with_fallback(primary, backup, "test", consume, repair_prompt=repair)[
            0
        ]
        == "groq"
    )
    assert [c[0] for c in calls] == ["a", "a", "b", "c", "groq"]
    assert len(repairs) == 1


def test_queue_lease_covers_full_chain_and_one_repair():
    calls = []
    primary = provider(GEMINI_MODELS, {}, calls)
    backup = provider(["groq"], {}, calls, timeout=25)
    third = provider(["openrouter"], {}, calls, timeout=30)
    app = SimpleNamespace(
        state=SimpleNamespace(
            llm_provider=primary,
            groq_provider=backup,
            openrouter_provider=third,
        )
    )
    lease = chain_lease_seconds(app)
    assert lease >= (len(GEMINI_MODELS) * 15 + 25 + 30) * 2 + 30 * 2 + 60
    assert lease > 240
