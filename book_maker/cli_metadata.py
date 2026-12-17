"""Canonical provider, model, and reasoning-effort metadata shared by CLI and GUI.

Kept free of third-party imports so lightweight consumers (such as the desktop
GUI and stdlib-only tests) can import these tables directly without pulling in
SDK dependencies or maintaining fallback copies.
"""

# Where each format looks for a key when --key is absent. $BBM_API_KEY is the
# one this project asks for; the rest are the variables people already have
# exported for that vendor.
FORMAT_ENV_KEYS = {
    "openai": ("BBM_API_KEY", "OPENAI_API_KEY", "BBM_OPENAI_API_KEY"),
    "anthropic": ("BBM_API_KEY", "ANTHROPIC_API_KEY", "BBM_CLAUDE_API_KEY"),
    "gemini": ("BBM_API_KEY", "BBM_GOOGLE_GEMINI_KEY", "GEMINI_API_KEY"),
    "qwen": ("BBM_API_KEY", "BBM_QWEN_API_KEY", "DASHSCOPE_API_KEY"),
    "groq": ("BBM_API_KEY", "BBM_GROQ_API_KEY", "GROQ_API_KEY"),
    "xai": ("BBM_API_KEY", "BBM_XAI_API_KEY", "XAI_API_KEY"),
    "litellm": ("BBM_API_KEY", "BBM_LITELLM_API_KEY", "LITELLM_MASTER_KEY"),
    "caiyun": ("BBM_API_KEY", "BBM_CAIYUN_API_KEY"),
    "deepl": ("BBM_API_KEY", "BBM_DEEPL_API_KEY"),
}

# The model a format falls back to when the command names none. The anthropic
# format asks for an id; the other three name what their own route used to
# run by default, so `--api_format gemini` alone is a working command.
DEFAULT_MODELS = {
    "openai": "gpt-6-luna",
    "gemini": "gemini-flash-latest",
    "qwen": "qwen-mt-turbo",
}

# One id each endpoint actually serves, for the "--model is required"
# message. Naming a model from the wrong vendor there sends the reader to
# an id that endpoint will refuse.
MODEL_EXAMPLES = {
    "anthropic": "claude-sonnet-4-6",
    "groq": "llama-3.3-70b-versatile",
    "xai": "grok-4.3",
    "litellm": "<the model_name in your proxy's config>",
}

# Canonical reasoning effort levels accepted by --effort / --reasoning_effort.
REASONING_EFFORT_CHOICES = ("low", "medium", "high", "xhigh", "max")
