"""Explicit offline browser-test entrypoint; production never imports this file."""

import os
from pathlib import Path

from ai_provider_fixture import FixtureChatGPT, FixtureProvider
from app.main import create_app
from app.observability import configure_request_logging

configure_request_logging()
app = create_app()
app.state.chatgpt = FixtureChatGPT(
    Path(os.environ["UP_AI_DIRECTORY"]), FixtureProvider()
)
