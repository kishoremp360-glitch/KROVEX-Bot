# KROVEX Security — QA & Attack Simulation Plan (V3)

## 1. Executed & Verified Security Test Suites (`61dcd91`)
- `tests/test_security_cog.py` + `tests/test_security_whitelist_immunity.py` + `tests/test_security_attack_simulation.py` + `tests/test_phase_02_security_execution.py`: **43 passed, 0 failed**.
- `tests/test_threat_intel.py` + `tests/test_utility_cog.py` + `tests/test_sqlite_architecture.py` + `tests/test_vault_cog.py` + `tests/test_vault_key_protection.py` + `tests/test_vault_recovery.py`: **all passing** (verified in 111-test security+vault run).

## 2. Test Matrix

| Test ID | Category | Scenario | Expected Behaviour | Current Status |
|---|---|---|---|---|
| `QA-AUTH-01` | Authorization | Guild owner, bot owner, user whitelist, role whitelist bypass | Never punished; guild isolation preserved | **PASS** (`test_security_whitelist_immunity.py`) |
| `QA-AUTH-02` | Authorization | Non-admin / unauthorized user invokes security/mod commands | Rejected with permission error | **PASS** (`test_security_cog.py`) |
| `QA-NUKE-01` | Anti-Nuke | Delayed/mismatched audit log entries & normal member leave | Ignored safely; no false blame | **PASS** (`test_security_cog.py`) |
| `QA-NUKE-02` | Anti-Nuke | Role permission escalation & admin role grant | Logged as `role_perm_escalation` / `admin_role_grant` | **PASS** (`test_security_cog.py`) |
| `QA-NUKE-03` | Anti-Nuke | Response Levels `0–4` (`0`=monitor, `2`=timeout, `4`=lockdown+DM) | Enforced per guild level | **PASS** (`test_security_cog.py`) |
| `QA-RAID-01` | Anti-Raid | 20 rapid concurrent joins + auto-lockdown + pre-locked channel restore | `raid_detected` logged; `#announcements` remains `False` on unlock | **PASS** (`test_security_attack_simulation.py`, `test_security_cog.py`) |
| `QA-SPAM-01` | Anti-Spam | `on_message_edit` phishing, Unicode homoglyph (`discоrd.com`), `.exe` attachment, 3x duplicate | Deleted + timed out | **PASS** (`test_security_cog.py`) |
| `QA-REL-01` | Reliability | Discord `403 Forbidden`, `429`-like error, DB unavailable | Handled gracefully without crashing | **PASS** (`test_security_attack_simulation.py`) |
| `QA-VAULT-01` | Recovery | Corrupt backup, missing/wrong key, fail-closed DR, `!vault snapshot/diff` | Fail-closed; diff detects missing channels & escalated roles | **PASS** (`test_vault_recovery.py`, `test_security_cog.py`) |
| `QA-PEND-01` | Future | Cross-guild `DashboardAPI` & quarantine anti-bypass tests | Strictly isolated; role re-applied on unauthorized removal | **Planned (Phase A/D)** |
