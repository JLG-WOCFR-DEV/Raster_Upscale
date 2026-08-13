# ADR 0001 — Wedge 1.0 document / text first

- Status: **proposed** (owner acceptance required; not in force)
- Date: 2026-08-13
- Package: R17 / `docs/ROADMAP_EXECUTION_2026H2.md` §7.4

## Context

The 1.0 gate currently treats documentary (S8) and portrait (S9) domains as
parallel blockers for their respective claims. The strongest measured evidence
in the lab is the OCR scale-gate on FUNSD / XFUND (EN/FR). Portrait identity
work is thinner and more expensive (alignment, extra face models, human
review).

## Decision (proposed)

The 1.0 product wedge is **document-text + archive** first:

- S8 remains blocking for 1.0 claims in that wedge;
- S9 leaves the 1.0 critical path; portraits stay opt-in `experimental` with
  the existing identity/anomaly gate unchanged for any portrait claim;
- general photo parity is after 1.0.

## Consequences

- Engineering sequence prefers R9 (second OCR), R10 (degradations), R11 (S8).
- No portrait preset may be presented as recommended before S9.
- Accepting this ADR does not invent quality rankings.

## Owner

- [ ] accepted
- [ ] rejected
- [ ] superseded
