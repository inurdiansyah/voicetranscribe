"""Pengaturan runtime: tersimpan di DB; token & key dienkripsi. Env sebagai fallback."""
import os

import config
import db
import secrets_store

_SECRET_KEYS = {"replicate_token", "hf_token"}


def get(key, default=None):
    v = db.get_setting(key)
    if v is None:
        return default
    return secrets_store.decrypt(v) if key in _SECRET_KEYS else v


def put(key, value):
    value = (value or "").strip()
    if not value:
        db.delete_setting(key)
        return
    db.set_setting(key, secrets_store.encrypt(value) if key in _SECRET_KEYS else value)


def replicate_token():
    try:
        t = get("replicate_token")
    except secrets_store.SecretError:
        t = None
    return t or os.environ.get("REPLICATE_API_TOKEN", "") or None


def has(key):
    return db.get_setting(key) is not None


def model():
    return get("replicate_model") or config.REPLICATE_MODEL


def language():
    return get("language") or config.LANGUAGE


def live_segment():
    try:
        v = int(get("live_segment_s") or config.LIVE_SEGMENT_S)
    except (TypeError, ValueError):
        v = config.LIVE_SEGMENT_S
    return max(8, min(60, v))


def hf_token():
    try:
        return get("hf_token")
    except secrets_store.SecretError:
        return None


def mask(secret):
    return f"••••{secret[-4:]}" if secret and len(secret) > 8 else "••••"
