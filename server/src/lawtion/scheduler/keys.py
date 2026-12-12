"""`uv run lawtion-vapid-keys`: print a new VAPID key pair for LAWTION_VAPID_* in .env.

Keep the private key secret (a host's env settings, never the repo). Changing the pair
signs every phone out of notifications until it turns them on again.
"""

import base64

from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat


def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def new_pair() -> tuple[str, str]:
    """(public, private): the public key as browsers want it for `applicationServerKey`
    (an uncompressed P-256 point), the private key as the raw 32-byte scalar."""
    key = ec.generate_private_key(ec.SECP256R1())
    public = key.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
    private = key.private_numbers().private_value.to_bytes(32, "big")
    return _b64url(public), _b64url(private)


def main() -> None:
    public, private = new_pair()
    print(f"LAWTION_VAPID_PUBLIC_KEY={public}")
    print(f"LAWTION_VAPID_PRIVATE_KEY={private}")
