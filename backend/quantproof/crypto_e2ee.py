from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

DATA_DIR = (
    Path("/tmp/quantproof_data")
    if os.environ.get("VERCEL") or os.environ.get("AWS_LAMBDA_FUNCTION_NAME")
    else Path(__file__).resolve().parent.parent.parent / "data"
)
VAULT_KEY_PATH = DATA_DIR / ".vault_master.key"
ED25519_KEY_PATH = DATA_DIR / ".signing_ed25519.key"
HKDF_INFO = b"quantproof-e2ee-v1"
# Deterministic fallback ticket key for stateless multi-container serverless deployments
_DEFAULT_TICKET_SEED = os.environ.get("QUANTPROOF_TICKET_SECRET", "quantproof-stateless-e2ee-ticket-v2")
_TICKET_KEY = hashlib.sha256(_DEFAULT_TICKET_SEED.encode("utf-8")).digest()


def _b64e(b: bytes) -> str:
    return base64.b64encode(b).decode("ascii")


def _b64d(s: str) -> bytes:
    return base64.b64decode(s.encode("ascii"))


def _seal_session_ticket(aes_key: bytes, fingerprint: str) -> str:
    """Seal ephemeral ECDH-derived AES key into a stateless AES-256-GCM session ticket (TLS 1.3 style)."""
    iv = os.urandom(12)
    payload = json.dumps({"k": _b64e(aes_key), "fp": fingerprint, "ts": int(time.time())}).encode("utf-8")
    ct = AESGCM(_TICKET_KEY).encrypt(iv, payload, b"qp-ticket-v2")
    return "e2ee_" + base64.urlsafe_b64encode(iv + ct).decode("ascii")


def _unseal_session_ticket(session_id: str) -> Optional[Tuple[bytes, str]]:
    if not session_id.startswith("e2ee_"):
        return None
    try:
        raw = base64.urlsafe_b64decode(session_id[5:].encode("ascii"))
        if len(raw) < 28:
            return None
        iv, ct = raw[:12], raw[12:]
        pt = AESGCM(_TICKET_KEY).decrypt(iv, ct, b"qp-ticket-v2")
        obj = json.loads(pt.decode("utf-8"))
        if time.time() - float(obj.get("ts", 0)) > 14400:
            return None
        return _b64d(obj["k"]), str(obj["fp"])
    except Exception:
        return None


@dataclass
class E2EESession:
    session_id: str
    aes_key: bytes
    created_at: float
    fingerprint: str
    client_pub_b64: str
    server_pub_b64: str
    messages_encrypted: int = 0


class QuantProofCryptoManager:
    """
    Production-grade End-to-End Encryption & Digital Signature Manager:
      1) Ephemeral ECDH P-256 (secp256r1) + HKDF-SHA256 + AES-256-GCM transport envelopes
         protecting proprietary trading strategies & private CSVs in transit.
      2) AES-256-GCM Vault Encryption-at-Rest for local SQLite audit payloads.
      3) Ed25519 asymmetric digital signatures for tamper-evident Compliance Certificates.
    """

    def __init__(self) -> None:
        self._sessions: Dict[str, E2EESession] = {}
        self._vault_key = self._load_or_create_vault_key()
        self._ed25519_priv = self._load_or_create_ed25519_key()

    def _load_or_create_vault_key(self) -> bytes:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        if VAULT_KEY_PATH.exists():
            raw = VAULT_KEY_PATH.read_bytes()
            if len(raw) == 32:
                return raw
        key = AESGCM.generate_key(bit_length=256)
        VAULT_KEY_PATH.write_bytes(key)
        return key

    def _load_or_create_ed25519_key(self) -> ed25519.Ed25519PrivateKey:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        if ED25519_KEY_PATH.exists():
            try:
                return serialization.load_pem_private_key(ED25519_KEY_PATH.read_bytes(), password=None)  # type: ignore[return-value]
            except Exception:
                pass
        priv = ed25519.Ed25519PrivateKey.generate()
        pem = priv.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
        ED25519_KEY_PATH.write_bytes(pem)
        return priv

    @property
    def ed25519_public_key_pem(self) -> str:
        return (
            self._ed25519_priv.public_key()
            .public_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PublicFormat.SubjectPublicKeyInfo,
            )
            .decode("ascii")
        )

    @property
    def ed25519_public_key_b64(self) -> str:
        raw = self._ed25519_priv.public_key().public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw,
        )
        return _b64e(raw)

    # --- 1. Ephemeral ECDH P-256 + HKDF-SHA256 Handshake ---
    def perform_handshake(self, client_public_key_b64: str) -> Dict[str, Any]:
        # Evict expired sessions (> 2 hours)
        now = time.time()
        self._sessions = {k: v for k, v in self._sessions.items() if now - v.created_at < 7200}

        try:
            client_raw = _b64d(client_public_key_b64)
            client_pub = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), client_raw)
        except Exception as exc:
            raise ValueError(f"Invalid ECDH P-256 client public key: {exc}") from exc

        server_priv = ec.generate_private_key(ec.SECP256R1())
        server_pub_raw = server_priv.public_key().public_bytes(
            encoding=serialization.Encoding.X962,
            format=serialization.PublicFormat.UncompressedPoint,
        )
        shared_secret = server_priv.exchange(ec.ECDH(), client_pub)
        salt = os.urandom(32)
        aes_key = HKDF(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            info=HKDF_INFO,
        ).derive(shared_secret)

        fingerprint = hashlib.sha256(client_raw + server_pub_raw + salt).hexdigest()[:16].upper()
        session_id = _seal_session_ticket(aes_key, fingerprint)
        self._sessions[session_id] = E2EESession(
            session_id=session_id,
            aes_key=aes_key,
            created_at=now,
            fingerprint=fingerprint,
            client_pub_b64=client_public_key_b64,
            server_pub_b64=_b64e(server_pub_raw),
        )
        return {
            "session_id": session_id,
            "server_public_key_b64": _b64e(server_pub_raw),
            "salt_b64": _b64e(salt),
            "cipher_suite": "ECDH-P256 + HKDF-SHA256 + AES-256-GCM",
            "session_fingerprint": fingerprint,
            "ed25519_public_key_b64": self.ed25519_public_key_b64,
            "ed25519_public_key_pem": self.ed25519_public_key_pem,
        }

    def _resolve_session(self, session_id: str) -> Tuple[bytes, str]:
        sess = self._sessions.get(session_id)
        if sess is not None:
            sess.messages_encrypted += 1
            return sess.aes_key, sess.fingerprint
        unsealed = _unseal_session_ticket(session_id)
        if unsealed is not None:
            return unsealed
        raise ValueError("E2EE session expired or unknown; please re-handshake.")

    def decrypt_envelope(self, session_id: str, iv_b64: str, ciphertext_b64: str, aad: str = "") -> Dict[str, Any]:
        aes_key, _ = self._resolve_session(session_id)
        try:
            iv = _b64d(iv_b64)
            ct = _b64d(ciphertext_b64)
            if len(iv) != 12:
                raise ValueError("AES-GCM IV must be exactly 12 bytes (96 bits).")
            plaintext = AESGCM(aes_key).decrypt(iv, ct, aad.encode("utf-8") if aad else None)
            return json.loads(plaintext.decode("utf-8"))
        except InvalidTag as exc:
            raise ValueError("AES-256-GCM authentication tag verification failed (tampered ciphertext).") from exc
        except Exception as exc:
            raise ValueError(f"Failed to decrypt E2EE envelope: {exc}") from exc

    def encrypt_envelope(self, session_id: str, payload: Dict[str, Any], aad: str = "") -> Dict[str, Any]:
        aes_key, fingerprint = self._resolve_session(session_id)
        iv = os.urandom(12)
        raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        ct = AESGCM(aes_key).encrypt(iv, raw, aad.encode("utf-8") if aad else None)
        return {
            "session_id": session_id,
            "cipher": "AES-256-GCM",
            "iv_b64": _b64e(iv),
            "ciphertext_b64": _b64e(ct),
            "aad": aad,
            "plaintext_bytes": len(raw),
            "ciphertext_bytes": len(ct),
            "session_fingerprint": fingerprint,
        }

    # --- 2. Vault Encryption-at-Rest (AES-256-GCM) ---
    def encrypt_vault_text(self, plaintext: str) -> str:
        iv = os.urandom(12)
        ct = AESGCM(self._vault_key).encrypt(iv, plaintext.encode("utf-8"), b"quantproof-vault-v1")
        return f"ENC:v1:{_b64e(iv)}:{_b64e(ct)}"

    def decrypt_vault_text(self, stored: str) -> str:
        if not stored.startswith("ENC:v1:"):
            # Backward-compatible read for pre-encryption rows
            return stored
        parts = stored.split(":", 3)
        if len(parts) != 4:
            raise ValueError("Malformed encrypted vault record.")
        iv = _b64d(parts[2])
        ct = _b64d(parts[3])
        pt = AESGCM(self._vault_key).decrypt(iv, ct, b"quantproof-vault-v1")
        return pt.decode("utf-8")

    # --- 3. Ed25519 Digital Signatures for Compliance Certificates ---
    def sign_certificate_digest(self, certificate_id: str, sha256_digest: str) -> Dict[str, str]:
        msg = f"{certificate_id}:{sha256_digest}".encode("utf-8")
        sig = self._ed25519_priv.sign(msg)
        return {
            "algorithm": "Ed25519",
            "signature_b64": _b64e(sig),
            "public_key_b64": self.ed25519_public_key_b64,
            "public_key_pem": self.ed25519_public_key_pem,
        }

    def verify_certificate_signature(
        self,
        certificate_id: str,
        sha256_digest: str,
        signature_b64: str,
        public_key_b64: Optional[str] = None,
    ) -> Tuple[bool, str]:
        try:
            msg = f"{certificate_id}:{sha256_digest}".encode("utf-8")
            sig = _b64d(signature_b64)
            if public_key_b64:
                pub = ed25519.Ed25519PublicKey.from_public_bytes(_b64d(public_key_b64))
            else:
                pub = self._ed25519_priv.public_key()
            pub.verify(sig, msg)
            return True, "Ed25519 cryptographic signature VALID — certificate authentic & untampered."
        except InvalidSignature:
            return False, "INVALID Ed25519 signature — certificate or digest was tampered!"
        except Exception as exc:
            return False, f"Verification error: {exc}"

    def status_summary(self) -> Dict[str, Any]:
        return {
            "e2ee_enabled": True,
            "transport_cipher": "ECDH-P256 + HKDF-SHA256 + AES-256-GCM",
            "vault_encryption_at_rest": "AES-256-GCM (256-bit local master key)",
            "certificate_signing": "Ed25519 Asymmetric Digital Signature",
            "active_sessions": len(self._sessions),
            "ed25519_public_key_b64": self.ed25519_public_key_b64,
            "ed25519_public_key_pem": self.ed25519_public_key_pem,
        }


crypto_manager = QuantProofCryptoManager()
