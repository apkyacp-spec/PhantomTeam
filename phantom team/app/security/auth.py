from argon2 import PasswordHasher

_ph = PasswordHasher()


def verify_password_hash(password: str, password_hash: str) -> bool:
    try:
        _ph.verify(password_hash, password)
        return True
    except Exception:
        return False


def hash_password(password: str) -> str:
    return _ph.hash(password)

