"""Generate a new VAPID key pair for Web Push.

Printed secrets are shown once. Copy them into the local .env file only; never
commit them or paste them into shared logs.
"""

from __future__ import annotations

from cryptography.hazmat.primitives import serialization
from py_vapid import Vapid
from py_vapid.utils import b64urlencode


def main() -> None:
    vapid = Vapid()
    vapid.generate_keys()

    public_raw = vapid.public_key.public_bytes(
        encoding=serialization.Encoding.X962,
        format=serialization.PublicFormat.UncompressedPoint,
    )
    private_raw = vapid.private_key.private_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )

    print("Copy these values into the local .env file. They are shown once.")
    print(f"BEAST_VAPID_PUBLIC_KEY={b64urlencode(public_raw)}")
    print(f"BEAST_VAPID_PRIVATE_KEY={b64urlencode(private_raw)}")
    print("BEAST_VAPID_SUBJECT=mailto:owner@example.com")


if __name__ == "__main__":
    main()
