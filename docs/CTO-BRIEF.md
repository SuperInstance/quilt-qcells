# quilt-qcells — CTO Brief

## One-paragraph value statement

quilt-qcells is the fleet's proof that "computational acts deserve receipts
they can be challenged with" works at the mechanism level, not the slogan
level: a ~1,200-line, zero-dependency plugin that turns quantum circuits
into hash-chained ledgers where replay is bit-exact against the vendored
oracle, any single-byte tamper localizes to the exact row (proven
exhaustively, 4254/4254), and two independent runs produce byte-identical
receipt files. The claims were registered before the code ran, the harness
fails closed on any staleness, and the whole thing re-verifies in ~6
seconds on any machine. It is small, honest, and finished at prototype
grade — a pattern asset more than a product.

## What it does & for whom

- **Audit/compliance-minded engineers:** any micromoth quantum circuit can
  be wrapped at construction and turned into an append-only, tamper-evident,
  replayable ledger with published anchors.
- **Fleet lanes:** the canonical implementation of the CELL-MAPPING design
  (MicroMoth-quilt) and a reusable oracle-verified conformance pattern
  (register claims PENDING → seal files → run → verdict) other lanes copy.
- **Downstream consumers:** `jev-garden`'s qcells adapter reads the 16
  committed ledgers (1418 rows) as real soil for its retrieval substrate;
  the tamper-localization pattern (P3) is cited for porting to reference
  graphs (lode).

## Maturity assessment

**Working prototype, hardened process.** Evidence: P1–P4 all PASS under
pre-registered, fail-closed seal discipline; byte-identical receipts across
independent runs; re-verified live in wave 66 and wave 69 (identical counts
and receipt chain tip `73583aaef12b1d4d`); the honest "does NOT claim" list
in README/verdict is maintained alongside the claim list. It is not a
product: no UI, no packaging, single-file scope, deliberately unwrapped
surface (`measure_all`, `__add__`).

## Risks

| Risk | Status / mitigation |
|---|---|
| mtime-bound seals refuse in normal environments | Observed and receipted (waves 66, 69). Mitigation: one-command re-register; lesson recorded to prefer content-sha seals in future lanes. Contained: fail-closed, never false-green. |
| Direct `cc.qc.data` mutation bypasses the ledger | Documented; sync-based emission records what lands on next sync. Residual risk accepted for a plugin whose value is the pattern. |
| FNV-1a 64 for row ids is not collision-resistant | By design (fleet WAL convention, cheap re-derivation); collision-sensitive content (payloads, digests, anchors) uses sha256. |
| Wrapper gap surface (measure_all, __add__ unwrapped) | Explicitly listed in README's "does NOT claim"; refusal paths exist for the dangerous case (late initialize). |
| Security | Clean: no secrets, no network, no dependencies; pre-push keyscan receipted with 0 hits. |

## Cost profile

- Compute: a laptop CPU; full proof battery ~6 s. No services, no storage
  beyond the repo, no paid APIs, no network. Free-tier posture: total.
- Maintenance: near zero — the pins and seals watch the code; the docs
  layer (wave-69) makes zero-shot recovery cheap.

## Strategic options

- **Harvest-learnings (recommended):** the value is the pattern —
  registration-before-run, fail-closed seals, exhaustive tamper
  localization, byte-identical receipts, honest "not claimed" lists.
  Fleet lanes already reuse it (jev-garden adapter; proposed ports to lode
  reference graphs and AG-CoT verified traces). Keep the repo as the
  reference implementation.
- **Maintain:** trivially cheap; re-run the battery after any upstream
  micromoth change (the oracle pin forces the conversation).
- **Invest:** only if an org initiative needs a certifiable circuit-receipt
  standard (compliance angle) — then productize anchors + cross-language
  verifiers. Not indicated today.
- **Retire:** not indicated; it is the executed-law twin of a sealed design
  receipt and the soil for downstream substrates.

## Integration surface

- **Upstream:** `MicroMoth-quilt` (sealed CELL-MAPPING design; vendored
  oracle from @ 5eb1619), `SuperInstance/AI-Writings` `algebra.md`
  (opcode canon).
- **Downstream:** `jev-garden` (qcells adapter on the 16-ledger soil),
  decomposition atlas (wave-66 part inventory), proposed lode/AG-CoT ports.
- **Siblings (substrate family, wave 66):** `qthe`, `quilt-jepa`,
  `jev-quilt`.
- **Journal:** SuperInstance/superinstance-lab → worklog.md, grep
  'quilt-qcells' (wave-49 build: lines ~634–658; wave-57 paper hooks:
  lines ~848, ~855; wave-66 study/dog-food: lines ~1207–1220).
