from src.core.security import hash_password, verify_password


def test_hash_and_verify_short_password() -> None:
    password = "abc123"

    password_hash = hash_password(password)

    assert verify_password(password, password_hash)


def test_hash_and_verify_long_password_uses_bcrypt_legacy_limit() -> None:
    prefix = "a" * 72
    password = prefix + "tail-one"
    equivalent_password = prefix + "tail-two"

    password_hash = hash_password(password)

    assert verify_password(password, password_hash)
    assert verify_password(equivalent_password, password_hash)
