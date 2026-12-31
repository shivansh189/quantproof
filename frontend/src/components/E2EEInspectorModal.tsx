import React, { useState } from "react";
import {
  CheckCircle2,
  KeyRound,
  Lock,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  X,
} from "lucide-react";
import type { E2EEState } from "../lib/e2ee";
import { e2eeClient } from "../lib/e2ee";
import type { ComplianceCertificateReport } from "../types";

export default function E2EEInspectorModal({
  open,
  onClose,
  e2ee,
  cert,
}: {
  open: boolean;
  onClose: () => void;
  e2ee: E2EEState;
  cert: ComplianceCertificateReport | null;
}) {
  const [rotating, setRotating] = useState(false);
  const [verifyMsg, setVerifyMsg] = useState<{ valid: boolean; text: string } | null>(null);

  if (!open) return null;

  const handleRotateKeys = async () => {
    setRotating(true);
    try {
      await e2eeClient.ensureSession(true);
    } finally {
      setRotating(false);
    }
  };

  const handleVerifyCert = async (tamper: boolean) => {
    if (!cert || !cert.ed25519_signature_b64) return;
    const digest = tamper
      ? (cert.sha256_digest[0] === "a" ? "b" : "a") + cert.sha256_digest.slice(1)
      : cert.sha256_digest;
    const res = await fetch("/api/crypto/verify-certificate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        certificate_id: cert.certificate_id,
        sha256_digest: digest,
        signature_b64: cert.ed25519_signature_b64,
        public_key_b64: cert.ed25519_public_key_b64,
      }),
    });
    const data = await res.json();
    setVerifyMsg({ valid: Boolean(data.valid), text: data.message });
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 backdrop-blur-sm p-4">
      <div className="w-full max-w-2xl rounded-2xl border border-emerald-500/35 bg-[#080E1B] shadow-2xl overflow-hidden">
        {/* Header */}
        <div className="px-5 py-4 border-b border-slate-800 flex items-center justify-between bg-gradient-to-r from-emerald-950/50 via-[#0B1222] to-[#0B1222]">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-lg bg-emerald-500/15 border border-emerald-500/40 flex items-center justify-center">
              <Lock className="w-4 h-4 text-emerald-400" />
            </div>
            <div>
              <h2 className="text-sm font-bold text-white">End-to-End Encryption &amp; Cryptographic Telemetry</h2>
              <p className="text-[11px] font-mono text-emerald-300">{e2ee.cipherSuite}</p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="p-1.5 rounded-lg hover:bg-slate-800 text-slate-400 hover:text-white"
            aria-label="Close E2EE Inspector"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-5 space-y-4 max-h-[80vh] overflow-y-auto">
          {/* Active Session Summary */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 font-mono">
            <div className="rounded-xl border border-slate-800 bg-slate-950/80 p-3">
              <div className="text-[10px] text-slate-500">EPHEMERAL SESSION</div>
              <div className="text-xs font-bold text-emerald-300 mt-1 truncate">
                {e2ee.sessionId || "Initializing..."}
              </div>
              <div className="text-[10px] text-slate-400 mt-0.5">FP: {e2ee.fingerprint || "—"}</div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-950/80 p-3">
              <div className="text-[10px] text-slate-500">E2EE PAYLOADS SENT</div>
              <div className="text-lg font-bold text-white mt-0.5">{e2ee.encryptedCallsCount}</div>
              <div className="text-[10px] text-cyan-300">Zero plaintext strategies</div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-950/80 p-3 flex flex-col justify-between">
              <div className="text-[10px] text-slate-500">VAULT AT REST</div>
              <div className="text-xs font-bold text-emerald-300">AES-256-GCM</div>
              <button
                onClick={handleRotateKeys}
                disabled={rotating}
                className="mt-1.5 px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 text-[10px] text-cyan-200 flex items-center justify-center gap-1"
              >
                <RefreshCw className={`w-3 h-3 ${rotating ? "animate-spin" : ""}`} />
                Rotate ECDH Keypair
              </button>
            </div>
          </div>

          {/* Live Wire Ciphertext Inspector */}
          <div className="rounded-xl border border-slate-800 bg-slate-950/80 p-4 space-y-2.5">
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold text-white flex items-center gap-1.5">
                <KeyRound className="w-3.5 h-3.5 text-cyan-400" />
                Live Wire Envelope Proof (Latest Encrypted RPC)
              </span>
              {e2ee.lastTelemetry && (
                <span className="text-[10px] font-mono text-emerald-400">
                  {e2ee.lastTelemetry.action} · {e2ee.lastTelemetry.timestamp}
                </span>
              )}
            </div>

            {e2ee.lastTelemetry ? (
              <div className="space-y-2 font-mono text-[11px]">
                <div className="rounded-lg bg-[#05080F] border border-slate-800 p-2.5">
                  <div className="text-[10px] text-cyan-400 mb-1">
                    CLIENT → SERVER AES-256-GCM ({e2ee.lastTelemetry.reqBytes.toLocaleString()} bytes) · IV: {e2ee.lastTelemetry.reqIvB64}
                  </div>
                  <div className="text-slate-400 break-all">{e2ee.lastTelemetry.reqCipherPreview}</div>
                </div>
                <div className="rounded-lg bg-[#05080F] border border-slate-800 p-2.5">
                  <div className="text-[10px] text-emerald-400 mb-1">
                    SERVER → CLIENT AES-256-GCM ({e2ee.lastTelemetry.resBytes.toLocaleString()} bytes) · IV: {e2ee.lastTelemetry.resIvB64}
                  </div>
                  <div className="text-slate-400 break-all">{e2ee.lastTelemetry.resCipherPreview}</div>
                </div>
              </div>
            ) : (
              <div className="text-xs text-slate-500 font-mono">
                Waiting for first encrypted audit invocation...
              </div>
            )}
          </div>

          {/* Ed25519 Certificate Verification Lab */}
          {cert && cert.ed25519_signature_b64 && (
            <div className="rounded-xl border border-indigo-500/30 bg-indigo-950/20 p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div className="text-xs font-bold text-white flex items-center gap-1.5">
                    <ShieldCheck className="w-4 h-4 text-indigo-400" />
                    Ed25519 Digital Signature Verification ({cert.certificate_id})
                  </div>
                  <div className="text-[10px] font-mono text-slate-400 mt-0.5 break-all">
                    PubKey: {cert.ed25519_public_key_b64}
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    onClick={() => handleVerifyCert(false)}
                    className="px-3 py-1.5 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-bold text-[11px]"
                  >
                    Verify Signature
                  </button>
                  <button
                    onClick={() => handleVerifyCert(true)}
                    className="px-3 py-1.5 rounded-lg bg-rose-500/20 hover:bg-rose-500/30 border border-rose-500/40 text-rose-200 font-semibold text-[11px]"
                  >
                    Simulate 1-Bit Tamper
                  </button>
                </div>
              </div>

              {verifyMsg && (
                <div
                  className={`rounded-lg px-3 py-2 text-xs font-mono flex items-center gap-2 border ${
                    verifyMsg.valid
                      ? "bg-emerald-500/15 border-emerald-500/40 text-emerald-300"
                      : "bg-rose-500/15 border-rose-500/40 text-rose-300"
                  }`}
                >
                  {verifyMsg.valid ? (
                    <CheckCircle2 className="w-4 h-4 shrink-0" />
                  ) : (
                    <ShieldAlert className="w-4 h-4 shrink-0" />
                  )}
                  <span>{verifyMsg.text}</span>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
