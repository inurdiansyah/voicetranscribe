"""Enkripsi nilai rahasia (API key) sebelum masuk DB: AES-256-GCM, master key dari env VT_SECRET_KEY."""
import base64
import hashlib
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

import config

_AAD = b"voicetranscribe:v1"


class SecretError(Exception):
    pass


def available():
    return bool(config.SECRET_KEY)


def _aes():
    if not config.SECRET_KEY:
        raise SecretError("VT_SECRET_KEY belum diset di server (.env).")
    return AESGCM(hashlib.sha256(config.SECRET_KEY.encode()).digest())


def encrypt(plain: str) -> str:
    nonce = os.urandom(12)
    return base64.b64encode(nonce + _aes().encrypt(nonce, plain.encode(), _AAD)).decode()


def decrypt(token: str) -> str:
    raw = base64.b64decode(token)
    try:
        return _aes().decrypt(raw[:12], raw[12:], _AAD).decode()
    except InvalidTag as e:
        raise SecretError("Gagal dekripsi: VT_SECRET_KEY berbeda dari saat disimpan. Masukkan ulang key.") from e
