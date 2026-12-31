# Security Policy & Cryptographic Architecture

## Cryptographic Guarantees in QuantProof v2.0
1. **End-to-End Encrypted Transport (`backend/quantproof/crypto_e2ee.py`, `frontend/src/lib/e2ee.ts`):**
   - Ephemeral **ECDH P-256 (`secp256r1`)** key agreement per browser session.
   - **HKDF-SHA256** key derivation (`info = "quantproof-e2ee-v1"`).
   - **AES-256-GCM** authenticated encryption with fresh 96-bit random IVs and 128-bit GCM tags for proprietary trading code, private CSV uploads, and audit payloads.
2. **Encryption at Rest (`backend/quantproof/vault.py`):**
   - Local SQLite audit vault encrypts strategy configurations with a 256-bit **AES-256-GCM** master key stored locally in `data/.vault_master.key` (gitignored).
3. **Asymmetric Digital Signatures (`backend/quantproof/compliance.py`):**
   - Every regulatory risk compliance certificate is signed with **Ed25519** over `certificate_id:sha256_digest` and independently verifiable via `/api/crypto/verify-certificate`.
4. **Hardened Custom Strategy Sandbox (`backend/quantproof/ast_analyzer.py`):**
   - Blocks `import`, `while` loops, `with`, `global`/`nonlocal`, dunder attribute traversal, dangerous builtins (`eval`, `exec`, `open`, `__import__`), dynamic/large exponentiation (`** > 6`), and payloads > 20 KB.

## Reporting a Vulnerability
Please open a private security advisory on GitHub or contact the maintainers directly before public disclosure.
