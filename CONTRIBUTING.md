# Contributing to QuantProof

We welcome contributions across formal verification invariants, microstructure simulators, quantum finance algorithms, and broker risk-shield adapters.

## Development Setup
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate  |  Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
cd frontend && npm install && npm run build && cd ..
```

## Running Verification Before Opening a PR
```bash
python -m pytest -v
python tests/e2e_live_journey.py
python quantproof_cli.py audit --strategy avellaneda_stoikov --verify-shield
cd frontend && npx tsc --noEmit
```
