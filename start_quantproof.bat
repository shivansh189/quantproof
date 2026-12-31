@echo off
title QuantProof — Formal Verification & Adversarial LOB Fuzzer
cd /d "%~dp0"
echo ============================================================================
echo   Starting QuantProof Server (Offline-Ready Mode) on http://127.0.0.1:8000
echo ============================================================================
start "" http://127.0.0.1:8000
".venv\Scripts\python.exe" -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
pause
