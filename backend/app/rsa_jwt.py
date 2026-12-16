"""RS256 plugin for PyJWT using maintained PyCryptodomex Intel wheels.

PyJWT continues to verify JWS signatures AND registered claims normally.
This uses the library's PKCS#1 v1.5/SHA-256 implementation, not custom crypto.
UP's own HS256 tokens are unaffected. No certificate-chain/decryption APIs.
"""

import json

import jwt
from Cryptodome.Hash import SHA256
from Cryptodome.PublicKey import RSA
from Cryptodome.Signature import pkcs1_15
from jwt.algorithms import Algorithm
from jwt.utils import from_base64url_uint, to_base64url_uint


class RS256(Algorithm):
    def prepare_key(self, key):
        if not isinstance(key, RSA.RsaKey) or not 2048 <= key.size_in_bits() <= 8192:
            raise jwt.InvalidKeyError("Expected a bounded RSA key")
        return key

    def sign(self, msg, key):
        return pkcs1_15.new(key).sign(SHA256.new(msg))

    def verify(self, msg, key, sig):
        try:
            pkcs1_15.new(key).verify(SHA256.new(msg), sig)
            return True
        except (ValueError, TypeError):
            return False

    @staticmethod
    def from_jwk(value):
        key = json.loads(value) if isinstance(value, str) else value
        if (
            key.get("kty") != "RSA"
            or key.get("alg", "RS256") != "RS256"
            or key.get("use", "sig") != "sig"
        ):
            raise jwt.InvalidKeyError("Expected an RSA signature key")
        if len(key["n"]) > 1400 or len(key["e"]) > 8:
            raise jwt.InvalidKeyError("RSA parameters exceed bounds")
        n, e = from_base64url_uint(key["n"]), from_base64url_uint(key["e"])
        if not 2048 <= n.bit_length() <= 8192 or not 3 <= e <= 2**32 - 1 or e % 2 == 0:
            raise jwt.InvalidKeyError("Invalid RSA public parameters")
        return RSA.construct((n, e))

    @staticmethod
    def to_jwk(key_obj, as_dict=False):
        value = {
            "kty": "RSA",
            "n": to_base64url_uint(key_obj.n).decode(),
            "e": to_base64url_uint(key_obj.e).decode(),
        }
        return value if as_dict else json.dumps(value)


try:
    jwt.unregister_algorithm("RS256")
except KeyError:
    pass
jwt.register_algorithm("RS256", RS256())
