import base64
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
import os

from app.config import settings


def _get_key() -> bytes:
    # Expect base64-encoded 32 bytes
    return base64.b64decode(settings.aes256_key_base64)


def encrypt(plaintext: bytes, aad: bytes | None = None) -> bytes:
    key = _get_key()
    aesgcm = AESGCM(key)
    nonce = os.urandom(12)
    ct = aesgcm.encrypt(nonce, plaintext, aad)
    return nonce + ct


def decrypt(ciphertext: bytes, aad: bytes | None = None) -> bytes:
    key = _get_key()
    aesgcm = AESGCM(key)
    nonce, ct = ciphertext[:12], ciphertext[12:]
    return aesgcm.decrypt(nonce, ct, aad)


def encrypt_text(value: str) -> str:
    return base64.b64encode(encrypt(value.encode("utf-8"))).decode("ascii")


def decrypt_text(value_b64: str) -> str:
    data = base64.b64decode(value_b64)
    return decrypt(data).decode("utf-8")

