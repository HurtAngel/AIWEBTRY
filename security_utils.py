import hashlib
import hmac
import os
import secrets

try:
    import bcrypt
except ImportError:
    bcrypt = None

BCRYPT_ROUNDS = 12
RECOVERY_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def is_hashed_secret(val):
    if not isinstance(val, str) or not val:
        return False
    return val.startswith(("$2a$", "$2b$", "$2y$", "scrypt$", "pbkdf2$"))


def hash_secret(plain_text):
    raw = str(plain_text or "").encode("utf-8")
    if bcrypt is not None:
        return bcrypt.hashpw(raw, bcrypt.gensalt(rounds=BCRYPT_ROUNDS)).decode("utf-8")
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", raw, salt.encode("utf-8"), 260000).hex()
    return f"pbkdf2$260000${salt}${dk}"


def verify_secret(plain_text, stored_hash):
    if not plain_text or not stored_hash or not isinstance(stored_hash, str):
        return False
    raw = str(plain_text).encode("utf-8")
    if stored_hash.startswith(("$2a$", "$2b$", "$2y$")):
        if bcrypt is None:
            return False
        try:
            return bcrypt.checkpw(raw, stored_hash.encode("utf-8"))
        except Exception:
            return False
    if stored_hash.startswith("pbkdf2$"):
        try:
            _, iters, salt, expected = stored_hash.split("$", 3)
            dk = hashlib.pbkdf2_hmac("sha256", raw, salt.encode("utf-8"), int(iters)).hex()
            return hmac.compare_digest(dk, expected)
        except Exception:
            return False
    return False


def normalize_recovery_key(key_str):
    cleaned = "".join(ch for ch in str(key_str or "").upper() if ch.isalnum())
    return cleaned


def generate_recovery_key():
    """Generate a cryptographically secure 16-char recovery key in XXXX-XXXX-XXXX-XXXX format."""
    chars = [secrets.choice(RECOVERY_ALPHABET) for _ in range(16)]
    formatted = "-".join("".join(chars[i:i + 4]) for i in range(0, 16, 4))
    return formatted


def hash_recovery_key(key_str):
    return hash_secret(normalize_recovery_key(key_str))


def verify_recovery_key(key_str, stored_hash):
    norm = normalize_recovery_key(key_str)
    if len(norm) < 12:
        return False
    return verify_secret(norm, stored_hash)


def migrate_users_security(db):
    """
    One-time safe migration: converts any plain-text user passwords to bcrypt password_hash,
    removes all plain-text 'password' keys, and ensures show_in_directory & preferences defaults exist.
    """
    changed = False
    users = db.setdefault("users", {})
    for uname, u in list(users.items()):
        if not isinstance(u, dict):
            continue
        plain_pw = u.pop("password", None)
        if not u.get("password_hash"):
            if plain_pw and is_hashed_secret(plain_pw):
                u["password_hash"] = plain_pw
            else:
                seed_pw = str(plain_pw) if plain_pw else ("456456456" if uname == "Admin" else "1234")
                u["password_hash"] = hash_secret(seed_pw)
            changed = True
        elif plain_pw is not None:
            # Plaintext key still lingered alongside hash -> already popped
            changed = True

        # Strip any accidental plaintext recovery key
        plain_rk = u.pop("recovery_key", None)
        if plain_rk and not u.get("recovery_key_hash"):
            u["recovery_key_hash"] = hash_recovery_key(plain_rk)
            changed = True
        elif plain_rk is not None:
            changed = True

        if "show_in_directory" not in u:
            u["show_in_directory"] = True
            changed = True
        if not isinstance(u.get("preferences"), dict):
            u["preferences"] = {}
            changed = True

    return changed


def sanitize_user_for_client(u, include_admin_fields=False):
    if not isinstance(u, dict):
        return {}
    out = {
        k: v for k, v in u.items()
        if k not in ("password", "password_hash", "recovery_key", "recovery_key_hash")
    }
    out["has_recovery_key"] = bool(u.get("recovery_key_hash"))
    out["needs_recovery_key"] = not bool(u.get("recovery_key_hash"))
    if include_admin_fields:
        out["password_status"] = "bcrypt" if str(u.get("password_hash", "")).startswith("$2") else "hashed"
    return out
