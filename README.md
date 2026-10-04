# quilt-qcells

CELL-MAPPING implemented as a working modular plugin: **quantum ops as
quilt cells**. Wraps a `micromoth.QuantumCircuit`; as each primitive op
is appended, the corresponding cell row is emitted into an fnv1a-64
hash-chain ledger (genesis prev `0x0000000000000000`). **The ledger is
the circuit** — it replays to a byte-faithful `QuantumCircuit`.

Implements the DESIGN receipt at
`MicroMoth-quilt/docs/CELL-MAPPING.md` (op inventory
`init m x h rx rz cx crx swap`; algebra BIND · LINK · EFFECT · VIEW ·
TICK + adopted FORGET, PROOF). `y`/`z`/`ry`/`t` sugar decomposes at
append time and never enters a ledger.

## Files

- `qcells.py` — the plugin (`CellCircuit` wrapper, `CellLedger`,
  `verify_ledger`, `rebuild_from_rows`, `check_anchor`). Byte-level
  encoding choices the design left open are pinned as canon C1–C6 with
  receipted rationale in the module docstring.
- `conformance.py` — proof harness. `--register` seals claims P1–P4
  (PENDING) + sha256/mtime seals into `registration.json` BEFORE runs;
  runs refuse (fail-closed) on stale seals.
- `registration.json` — the pre-run claim registration (seal discipline).
- `verdict.md` — honest verdict: P1–P4 **PASS**, counts, limits.
- `receipts/` — raw outputs: fnv1a-64 receipt chain, summary with
  per-ledger anchors, 16 raw circuit ledgers.
- `micromoth.py` — vendored byte-identical oracle
  (sha256 `bbd10ac2ffd4dd8b…`, from `SuperInstance/MicroMoth-quilt`
  @ `5eb1619`); pin-checked at every run.

## Run

```bash
python3 conformance.py --register   # once, before the first run
python3 conformance.py              # ALL GREEN or exit 1 (fail-closed)
```

## What it proves / does NOT claim

Proves (P1–P4, all PASS): replay == oracle exactly; chain verifies from
genesis; exhaustive single-byte tamper (4254/4254) localizes to the
exact row; byte-identical determinism across builds and across full
conformance runs.

Does NOT claim: physical erasure (FORGET is receipted tombstone
semantics — the chain is never edited); tail-truncation detection
without the published `(tip, rows)` anchor; exact-amplitude PROOF
witnesses (rounded, digest-pinned); seeded sampling without the global
RNG wrapper; support for ops outside the nine-primitive inventory.
Unseeded counts remain the design's honest hole: they are minted
`EFFECT/UNSEALED` (seed: null) and excluded from every determinism claim.

Python 3 stdlib + `micromoth.py` only. No network calls.

## Documentation

Wave-69 docs layer (added; nothing above was changed). Route by audience:

- Zero-shot agent entry point: [docs/ONBOARDING.md](docs/ONBOARDING.md)
- End users of the cell-ledger wrapper and conformance harness: [docs/USER-GUIDE.md](docs/USER-GUIDE.md)
- Developers extending the code: [docs/DEVELOPER-GUIDE.md](docs/DEVELOPER-GUIDE.md)
- Engineers operating / reviewing the system: [docs/ENGINEERING-NOTES.md](docs/ENGINEERING-NOTES.md)
- Executives deciding investment: [docs/CTO-BRIEF.md](docs/CTO-BRIEF.md)
- Index of all deeper knowledge: [docs/KNOWLEDGE-MAP.md](docs/KNOWLEDGE-MAP.md)
