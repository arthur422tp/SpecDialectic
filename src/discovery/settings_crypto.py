"""Encrypt platform model API keys at rest."""

import os

from cryptography.fernet import Fernet, InvalidToken

from .errors import UserInputError


def _fernet():
    raw = os.environ.get("PLATFORM_SETTINGS_KEY")
    if not raw:
        return None
    try:
        return Fernet(raw.encode() if isinstance(raw, str) else raw)
    except (ValueError, TypeError):
        raise UserInputError("PLATFORM_SETTINGS_KEY 無效，請重新產生 Fernet 金鑰。") from None


def encrypt_model_settings(settings):
    endpoint, model, api_key = settings["endpoint"], settings["model"], settings.get("api_key", "")
    if not api_key:
        return {"endpoint": endpoint, "model": model}
    fernet = _fernet()
    if fernet is None:
        raise UserInputError("請設定 PLATFORM_SETTINGS_KEY 後再儲存 API 金鑰。")
    return {
        "endpoint": endpoint,
        "model": model,
        "api_key_enc": fernet.encrypt(api_key.encode()).decode(),
    }


def decrypt_model_settings(stored):
    endpoint, model = stored["endpoint"], stored["model"]
    if "api_key_enc" in stored:
        fernet = _fernet()
        if fernet is None:
            raise UserInputError("請設定 PLATFORM_SETTINGS_KEY 以載入已加密的模型設定。")
        try:
            api_key = fernet.decrypt(stored["api_key_enc"].encode()).decode()
        except InvalidToken:
            raise UserInputError("模型金鑰無法解密，請確認 PLATFORM_SETTINGS_KEY 或重新設定模型。") from None
        return {"endpoint": endpoint, "model": model, "api_key": api_key}
    if "api_key" in stored:
        return {"endpoint": endpoint, "model": model, "api_key": stored["api_key"]}
    return {"endpoint": endpoint, "model": model, "api_key": ""}
