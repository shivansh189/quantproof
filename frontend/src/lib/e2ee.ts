/**
 * QuantProof Browser-Side End-to-End Encryption (WebCrypto API)
 * Protocol: Ephemeral ECDH P-256 (secp256r1) + HKDF-SHA256 + AES-256-GCM (96-bit IV, 128-bit auth tag)
 *
 * Proprietary trading code, risk configs, and private CSV data are encrypted directly inside
 * the user's browser before hitting the network, decrypted only in volatile server RAM, and
 * re-encrypted with a fresh IV before returning.
 */

export interface E2EEState {
  ready: boolean;
  sessionId: string | null;
  fingerprint: string | null;
  cipherSuite: string;
  ed25519PublicKeyB64: string | null;
  encryptedCallsCount: number;
  lastTelemetry: {
    action: string;
    timestamp: string;
    reqIvB64: string;
    reqCipherPreview: string;
    reqBytes: number;
    resIvB64: string;
    resCipherPreview: string;
    resBytes: number;
  } | null;
}

function bytesToB64(bytes: Uint8Array): string {
  let bin = "";
  for (let i = 0; i < bytes.length; i++) {
    bin += String.fromCharCode(bytes[i]);
  }
  return btoa(bin);
}

function b64ToBytes(b64: string): Uint8Array {
  const bin = atob(b64);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) {
    out[i] = bin.charCodeAt(i);
  }
  return out;
}

class QuantProofE2EEClient {
  private aesKey: CryptoKey | null = null;
  private state: E2EEState = {
    ready: false,
    sessionId: null,
    fingerprint: null,
    cipherSuite: "ECDH-P256 + HKDF-SHA256 + AES-256-GCM",
    ed25519PublicKeyB64: null,
    encryptedCallsCount: 0,
    lastTelemetry: null,
  };
  private listeners = new Set<(s: E2EEState) => void>();
  private initPromise: Promise<E2EEState> | null = null;

  subscribe(fn: (s: E2EEState) => void): () => void {
    this.listeners.add(fn);
    fn({ ...this.state });
    return () => this.listeners.delete(fn);
  }

  private emit() {
    const snap = { ...this.state };
    this.listeners.forEach((fn) => fn(snap));
  }

  getState(): E2EEState {
    return { ...this.state };
  }

  async ensureSession(force = false): Promise<E2EEState> {
    if (!force && this.state.ready && this.aesKey && this.state.sessionId) {
      return this.getState();
    }
    if (!force && this.initPromise) {
      return this.initPromise;
    }

    this.initPromise = (async () => {
      if (!window.crypto?.subtle) {
        throw new Error("WebCrypto Subtle API unavailable (requires localhost or HTTPS).");
      }

      // 1. Generate ephemeral client ECDH P-256 keypair in browser RAM
      const kp = await window.crypto.subtle.generateKey(
        { name: "ECDH", namedCurve: "P-256" },
        true,
        ["deriveBits"]
      );
      const clientPubRaw = new Uint8Array(await window.crypto.subtle.exportKey("raw", kp.publicKey));
      const clientPubB64 = bytesToB64(clientPubRaw);

      // 2. Exchange ephemeral public keys with QuantProof server
      const res = await fetch("/api/crypto/handshake", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ client_public_key_b64: clientPubB64 }),
      });
      if (!res.ok) {
        throw new Error(`E2EE handshake failed (${res.status})`);
      }
      const hs = await res.json();

      // 3. Import server ephemeral P-256 public key & derive shared ECDH secret
      const serverPubBytes = b64ToBytes(hs.server_public_key_b64);
      const serverPubKey = await window.crypto.subtle.importKey(
        "raw",
        serverPubBytes.buffer as ArrayBuffer,
        { name: "ECDH", namedCurve: "P-256" },
        false,
        []
      );
      const sharedBits = await window.crypto.subtle.deriveBits(
        { name: "ECDH", public: serverPubKey },
        kp.privateKey,
        256
      );

      // 4. Derive AES-256-GCM session key via HKDF-SHA256
      const hkdfKey = await window.crypto.subtle.importKey("raw", sharedBits, "HKDF", false, ["deriveKey"]);
      const saltBytes = b64ToBytes(hs.salt_b64);
      const infoBytes = new TextEncoder().encode("quantproof-e2ee-v1");
      this.aesKey = await window.crypto.subtle.deriveKey(
        {
          name: "HKDF",
          hash: "SHA-256",
          salt: saltBytes.buffer as ArrayBuffer,
          info: infoBytes.buffer as ArrayBuffer,
        },
        hkdfKey,
        { name: "AES-GCM", length: 256 },
        false,
        ["encrypt", "decrypt"]
      );

      this.state = {
        ...this.state,
        ready: true,
        sessionId: hs.session_id,
        fingerprint: hs.session_fingerprint,
        cipherSuite: hs.cipher_suite,
        ed25519PublicKeyB64: hs.ed25519_public_key_b64,
      };
      this.emit();
      return this.getState();
    })().finally(() => {
      this.initPromise = null;
    });

    return this.initPromise;
  }

  /**
   * Send any sensitive action (`audit_full`, `audit_custom`, `replay_csv`, `compliance_certificate`)
   * inside a real AES-256-GCM encrypted envelope and decrypt the encrypted server response locally.
   */
  async invokeEncrypted<T>(action: string, payload: Record<string, unknown>): Promise<T> {
    await this.ensureSession();
    if (!this.aesKey || !this.state.sessionId) {
      throw new Error("E2EE session not initialized");
    }

    const aad = `qp:${action}`;
    const aadBytes = new TextEncoder().encode(aad);
    const reqIv = window.crypto.getRandomValues(new Uint8Array(12));
    const plainBytes = new TextEncoder().encode(JSON.stringify({ action, payload }));

    const reqCipherBuf = await window.crypto.subtle.encrypt(
      {
        name: "AES-GCM",
        iv: reqIv.buffer as ArrayBuffer,
        additionalData: aadBytes.buffer as ArrayBuffer,
        tagLength: 128,
      },
      this.aesKey,
      plainBytes.buffer as ArrayBuffer
    );
    const reqCipherBytes = new Uint8Array(reqCipherBuf);
    const reqIvB64 = bytesToB64(reqIv);
    const reqCipherB64 = bytesToB64(reqCipherBytes);

    let res = await fetch("/api/e2ee/invoke", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        session_id: this.state.sessionId,
        iv_b64: reqIvB64,
        ciphertext_b64: reqCipherB64,
        aad,
      }),
    });

    // If server restarted and forgot ephemeral session, auto-rehandshake once seamlessly
    if (res.status === 401 || res.status === 400) {
      const errBody = await res.clone().json().catch(() => ({}));
      if (String(errBody.detail || "").includes("re-handshake")) {
        await this.ensureSession(true);
        return this.invokeEncrypted<T>(action, payload);
      }
      throw new Error(errBody.detail || `Encrypted call failed (${res.status})`);
    }
    if (!res.ok) {
      const errBody = await res.json().catch(() => ({}));
      throw new Error(errBody.detail || `Encrypted call failed (${res.status})`);
    }

    const env = await res.json();
    const resIv = b64ToBytes(env.iv_b64);
    const resCipher = b64ToBytes(env.ciphertext_b64);
    const resAadBytes = new TextEncoder().encode(env.aad || aad);

    const decryptedBuf = await window.crypto.subtle.decrypt(
      {
        name: "AES-GCM",
        iv: resIv.buffer as ArrayBuffer,
        additionalData: resAadBytes.buffer as ArrayBuffer,
        tagLength: 128,
      },
      this.aesKey,
      resCipher.buffer as ArrayBuffer
    );

    const parsed = JSON.parse(new TextDecoder().decode(decryptedBuf)) as T;

    this.state = {
      ...this.state,
      encryptedCallsCount: this.state.encryptedCallsCount + 1,
      lastTelemetry: {
        action,
        timestamp: new Date().toLocaleTimeString(),
        reqIvB64,
        reqCipherPreview: reqCipherB64.slice(0, 64) + "...",
        reqBytes: reqCipherBytes.length,
        resIvB64: env.iv_b64,
        resCipherPreview: String(env.ciphertext_b64).slice(0, 64) + "...",
        resBytes: resCipher.length,
      },
    };
    this.emit();
    return parsed;
  }
}

export const e2eeClient = new QuantProofE2EEClient();
