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


def verify_admin_secret(input_password: str, stored_hash: str | None, stored_plain: str | None) -> bool:
    # Prefer explicit plain secret if provided
    if stored_plain:
        return input_password == stored_plain
    if stored_hash:
        # If looks like argon2 hash
        if stored_hash.startswith("$argon2"):
            return verify_password_hash(input_password, stored_hash)
        # Fallback: compare as plain (backward compatibility)
        return input_password == stored_hash
    return False

