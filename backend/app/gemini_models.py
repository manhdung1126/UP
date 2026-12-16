"""Fast multimodal Gemini routing for timetable extraction and planning."""

# Prefer lightweight models, escalating to Hydrogen and Neon only when needed.
# Availability and latency are account-specific; failures never reorder this list.
GEMINI_MODELS = (
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-3.5-flash",
    "gemini-3-flash-preview",
    "gemini-4-hydrogen",
    "gemini-4-neon",
)

DEFAULT_GEMINI_MODELS = ",".join(GEMINI_MODELS)
