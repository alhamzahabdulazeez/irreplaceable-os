# Changelog — `irreplaceable-os` (المهندس الذي لا يُستبدَل — طبعة 2027)

All notable updates to the Living Book companion repository and commercial PDF releases are documented here.

## [v1.0.0] — 2027 Commercial Edition Launch
### Added
- 22 production prompt templates (`prompts/01` through `prompts/22`) with automated schema and XML parity tests.
- Complete `context-kit/` starter (`AGENTS.md`, `progress.md`, `decisions.md`, `docs/atlas_schema.md`, `docs/PRD.md`, `docs/TASKS.md`, `docs/ui-guidelines.md`, and 4 modular `SKILL.md` packs including `/audit`).
- Hardened coding agent from scratch (`agent-from-scratch/agent.py`) with `shlex.split`, symlink-safe workspace jail, secret-file blocking (`.env`, `*.pem`, `credentials.json`), stripped subprocess environment, atomic disk checkpoints, and HITL resume.
- Read-only tenant-isolated MCP server (`mcp-server/atlas_mcp.py`, protocol `2025-06-18`) with server-bound `tenant_id` (IDOR-proof).
- Hybrid Arabic/Multilingual RAG kit (`rag-hybrid/normalize_arabic.py` preserving Iraqi/Persian letters `گ چ پ ی ک`, plus `schema.sql` with `hnsw.iterative_scan` and `to_tsquery` OR-matching).
- Production Eval CI kit (`evals/promptfooconfig.yaml`, `golden_dataset.json`, pinned `claude-sonnet-4-6` & `gpt-5.4-mini`) and root `.github/workflows/ci.yml`.
- Security & Cost module (`dual_llm.py`, `pii_redactor.py` supporting `00964`, spaced/dashed, and Arabic-Indic digits, and `cascade_router.py` with UTC daily/monthly quota rollover).
- MIT `LICENSE` and `ERRATA.md`.
