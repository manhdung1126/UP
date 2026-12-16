"""Bounded server-provider failover. Callers retain validation and transactions."""

from .common import Problem
from .observability import ai_failure


def generate_with_fallback(
    primary, backup, prompt, consume, *, third=None, repair_prompt=None
):
    """One validation repair across the chain; never retry auth/context failures."""
    repaired = False
    for provider, name in (
        (primary, "api-key"),
        (backup, "groq"),
        (third, "openrouter"),
    ):
        if provider is None or not provider.enabled or not provider.available():
            continue
        for model in provider.models:
            if not provider.available(model):
                continue
            attempt_prompt = prompt
            for _ in range(2):
                stage = "provider"
                try:
                    raw, usage = provider.generate(model, attempt_prompt)
                    stage = "draft-validation"
                    return consume(raw, usage, name, model)
                except Problem as error:
                    ai_failure(name, model, stage, error.status)
                    if error.status not in {422, 429, 503}:
                        raise
                    if (
                        stage == "draft-validation"
                        and error.status == 422
                        and not repaired
                        and repair_prompt
                    ):
                        corrected = repair_prompt(raw, error)
                        if corrected:
                            repaired = True
                            attempt_prompt = corrected
                            continue
                    break
    raise Problem(
        503, "Các dịch vụ AI chưa trả về lịch hợp lệ. Yêu cầu sẽ được giữ để thử lại."
    )
