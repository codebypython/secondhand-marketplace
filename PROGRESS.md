# PROGRESS.md — Secondhand Marketplace Revival

## Handoff Anchor
- **Active Task:** SECONDHAND-REVIVAL-V2 (Auth Reset & SSRF/Traversal Security Hardening, Data-Driven AI Classifier, 60 Tests & Governance)
- **Current State:** VERIFIED_PASS
- **Active Environment:** Python 3.11 (`pytest`, FastAPI, SQLAlchemy)
- **Target Files:** `DESIGN.md`, `tokens.json`, `docs/REVIVAL_PLAN.md`, `backend/app/core/config.py`, `backend/app/api/v1/endpoints/auth.py`, `backend/app/services/ai.py`, `backend/tests/test_security_hardening.py`, `ai-service/main.py`, `ai-service/tests/test_ai_service.py`, `README.md`
- **Last Verification:** `verify_ast.py` (`backend` `76/76`, `ai-service` `3/3`, `tokens.json` `1/1` `[AST_PASS]`, exit `0`); `ai-service` `pytest -v` (`30 passed in 1.36s`, exit `0`); `backend` `pytest -v` (`30 passed in 7.64s`, exit `0`); static scan (`emoji=0`, `reset_prints=0`, `raw_token_audit=0`).
- **Next Immediate Action:** Complete (pushed to `origin/main`).
- **Blockers / Risks:** None

---

## Verification Ledger (Default-FAIL Contract)

| Task ID | Description | Status | Command | Exit Code | Output Digest | Date |
|---|---|---|---|---:|---|---|
| **SH-01** | Governance (`DESIGN.md`, `tokens.json`, `REVIVAL_PLAN.md`) | [x] PASS | `verify_ast.py` | `0` | `76/76 + 3/3 + 1/1 [AST_PASS]` | 2026-12-17 |
| **SH-02** | `ai-service` data-driven `CATEGORY_RULES` & `test_ai_service.py` | [x] PASS | `py -3.11 -m pytest -v` (`ai-service/`) | `0` | `30 passed in 1.36s` | 2026-12-17 |
| **SH-03** | `backend` auth/SSRF/traversal hardening & full `pytest` suite | [x] PASS | `py -3.11 -m pytest -v` (`backend/`) | `0` | `30 passed in 7.64s` | 2026-12-17 |
| **SH-04** | Static security/anti-slop scan & zero-emoji `README.md` | [x] PASS | Python static scan | `0` | `0` violations | 2026-12-17 |
