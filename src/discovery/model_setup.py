"""Validate model settings shared by the browser and terminal entry points."""

import os

from .errors import UserInputError
from .llm import ChatCompletionsModel

MODE_OPTIONS = {"quick": "b", "review": "br"}


def session_strategy(data, default):
    mode = data.get("mode")
    if mode is None:
        return default
    if not isinstance(mode, str) or mode not in MODE_OPTIONS:
        raise UserInputError("請選擇探索方式。")
    return MODE_OPTIONS[mode]


def model_settings(data):
    if not isinstance(data, dict):
        raise UserInputError("模型設定格式有誤。")
    fields = {}
    for field, limit in (("endpoint", 2048), ("model", 256), ("api_key", 4096)):
        value = data.get(field, "")
        if not isinstance(value, str) or len(value) > limit or any(ord(char) < 32 for char in value):
            raise UserInputError("模型設定格式有誤。")
        fields[field] = value.strip()
    return fields


def make_model(settings, *, max_completion_tokens=8192):
    try:
        return ChatCompletionsModel(
            settings["endpoint"], settings["model"], api_key=settings["api_key"] or None,
            timeout=float(os.getenv("DISCOVERY_MODEL_TIMEOUT_SECONDS") or "20"),
            max_completion_tokens=max_completion_tokens,
        )
    except ValueError:
        raise UserInputError("請確認模型名稱和完整的 HTTP(S) API 網址。使用金鑰時須使用 HTTPS。") from None


def environment_model():
    endpoint = os.getenv("DISCOVERY_MODEL_ENDPOINT")
    model = os.getenv("DISCOVERY_MODEL_NAME")
    if not endpoint and not model:
        return None
    return make_model(model_settings({
        "endpoint": endpoint or "", "model": model or "",
        "api_key": os.getenv("DISCOVERY_MODEL_API_KEY", ""),
    }))
