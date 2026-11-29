from app.core.security import (
    generate_session_token,
    hash_canonical_object,
    hash_password,
    hash_session_token,
    verify_password,
)


def test_password_hash_roundtrip() -> None:
    encoded = hash_password("my-secure-password")
    assert verify_password("my-secure-password", encoded)
    assert not verify_password("not-the-password", encoded)
    assert not verify_password("my-secure-password", "invalid-hash")


def test_session_tokens_are_unique_and_hashed() -> None:
    token_a, hash_a = generate_session_token()
    token_b, hash_b = generate_session_token()
    assert token_a != token_b
    assert hash_a != hash_b
    assert hash_session_token(token_a) == hash_a
    assert token_a not in hash_a


def test_canonical_hash_changes_with_content() -> None:
    original = {"b": 1, "a": {"y": 2, "x": 3}}
    reordered = {"a": {"x": 3, "y": 2}, "b": 1}
    changed = {"b": 1, "a": {"y": 99, "x": 3}}
    assert hash_canonical_object(original) == hash_canonical_object(reordered)
    assert hash_canonical_object(original) != hash_canonical_object(changed)
