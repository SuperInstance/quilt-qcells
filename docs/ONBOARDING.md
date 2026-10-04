# quilt-qcells — Agent Onboarding
> Zero-shot entry point. Clone → competent in ~10 minutes.

## Identity (2 sentences)

quilt-qcells is a working modular plugin that turns quantum operations into
quilt cells: it wraps a `micromoth.QuantumCircuit` and, as each primitive op
is appended, emits a cell row into an fnv1a-64 hash-chain ledger with genesis
prev `0x0000000000000000`. The ledger IS the circuit — it replays to a
byte-faithful `QuantumCircuit` that micromoth's own simulator treats
identically — and a registered conformance harness proves replay equality,
chain integrity, exact tamper localization, and byte-identical determinism.

## Why it exists (the fleet problem it solves)

The sibling repo `SuperInstance/MicroMoth-quilt` sealed a DESIGN receipt
(`docs/CELL-MAPPING.md`, 2026-09-28) specifying quantum-ops-as-cells — the
five-opcode algebra BIND / LINK / EFFECT / VIEW / TICK plus adopted FORGET
and PROOF — but explicitly left it unimplemented. Wave 49 (task 49-c) built
this repo to execute that design as law: every byte-level choice the design
left open (canonical JSON, row shape, single-chain-over-all-opcodes, FNV
rendering, opcode mapping, seed plumbing) is pinned as canon C1–C6 with
receipted rationale in the `qcells.py` docstring, and claims P1–P4 were
registered (PENDING, sha256/mtime/size seals) BEFORE the first conformance
run. The fleet problem solved: "a circuit is a receipt" went from design
language to a fail-closed, tamper-localizing, replay-verified mechanism —
16 circuits, 1418 rows, 4254/4254 tamper cases localized exactly.

## Verify it works (exact commands)

```bash
git clone https://github.com/SuperInstance/quilt-qcells.git && cd quilt-qcells

# 1. The conformance harness. Seal discipline: registration.json (committed)
#    binds claims P1-P4 and file seals. On a fresh clone whose file mtimes
#    differ from the registration (any normal environment), the run
#    REFUSES fail-closed — this is the mechanism working:
python3 conformance.py
#    -> "FATAL: seal stale for <file> (mtime moved since registration) —
#        re-register and re-run", exit 2.

# 2. The documented remedy (re-register + re-run):
python3 conformance.py --register
python3 conformance.py
#    -> ALL GREEN: 16 circuits, 1418 ledger rows, 4254 tamper cases
#       (4254 localized exact), 5 negatives, P1-P4 PASS,
#       receipt chain tip 73583aaef12b1d4d (21 rows). ~6 s.
#    CAUTION: this rewrites registration.json and receipts/ in your clone.
#    To keep the committed seals pristine, copy the repo to a scratch dir
#    and register/run there (the receipts are byte-identical either way —
#    no wall-clock values enter any receipt).

# 3. Zero-dependency smoke of the ledger itself (no seal involvement):
python3 -c "
from qcells import CellCircuit, verify_ledger
cc = CellCircuit(2, 2, name='hello')
cc.h(0); cc.cx(0, 1); cc.measure(0, 0); cc.measure(1, 1)
cc.seal(); cc.sample(64, seed=42)
cc.view('counts', __import__('hashlib').sha256(b'x').hexdigest())
print(verify_ledger(cc.ledger.export()))
"
#    -> (True, None, 'N rows verified from genesis 0000000000000000')
```

No dependencies beyond Python 3 stdlib + the vendored `micromoth.py` (pinned
sha256 `bbd10ac2…`, checked fail-closed at every run). No network calls, no
credentials anywhere.

## Reading order (paths, not vibes)

1. `README.md` — what it is, what it proves, and — equally important — the
   "does NOT claim" list.
2. `qcells.py` docstring — canon C1–C6: every encoding choice and its
   receipted rationale. This is the real spec.
3. `verdict.md` — the honest verdict: claim table P1–P4, counts, negative
   controls, limits (FORGET is tombstone-append; anchors are mandatory).
4. `conformance.py` — the proof harness: seal discipline, the 16-circuit
   battery, tamper machinery, five negative controls.
5. `registration.json` — claims registered PENDING before runs; the seals.
6. `receipts/summary.json` + one ledger (`receipts/ledgers/bell.jsonl`) —
   per-ledger anchors and what a raw ledger actually looks like.
7. Upstream design: `MicroMoth-quilt/docs/CELL-MAPPING.md` (in the sibling
   repo) — the DESIGN receipt this repo implements.
8. `docs/KNOWLEDGE-MAP.md` — the index of everything deeper.

## The things that will bite you (gotchas)

- **The seal is mtime-bound.** Copying the repo, cloning fresh, or any
  filesystem that normalizes mtimes makes `conformance.py` refuse (exit 2)
  even though nothing changed. The remedy is re-register + re-run; the
  wave-66 dog-food lane verified this refusal LIVE and called it "the
  mechanism working, not a defect". Prefer running in a scratch copy if you
  must keep committed receipts untouched.
- **You cannot re-wrap a circuit after the fact.** `CellCircuit` must wrap
  from birth: emission is sync-based over `qc.data`, and `initialize()` is
  refused once any gate exists (it would clear the program from under the
  chain). `measure_all()` and circuit `__add__` are deliberately not wrapped.
- **Sugar is forwarded, never recorded.** `cc.z(q)`, `cc.t(q)`, `cc.y(q)`,
  `cc.ry(th,q)` emit one BIND per decomposed primitive (rz / rz / rz+x /
  rx,rz,rx); the ledger never contains sugar ops, and `bind_gate` raises if
  you hand it one.
- **FORGET is a tombstone append.** The chain is never edited; the FORGET
  row receipts the erasure; `collapse_records(serve=True)` filters. Counts
  are retained. If you expected physical excision, that is the strictest-
  honest-reading choice receipted in C5 — deleting rows would break every
  downstream link.
- **A chain alone cannot detect tail truncation or well-formed tail
  extension.** That is what the published `(tip, row_count)` anchors in
  `receipts/summary.json` and `check_anchor()` are for (negative controls
  N1/N3 prove both directions).
- **Unseeded sampling stays unsealed.** `sample(shots)` without a seed mints
  `EFFECT/UNSEALED` (seed: null) rows carrying no replayability claim, and
  the conformance's N5 control checks the hole is real (4 unsealed runs must
  disagree). Only seeded sampling is sealed.
- **The micromoth oracle is pinned.** `conformance.py` refuses (exit 2) if
  the vendored `micromoth.py` sha256 moves; re-sealing the oracle is a
  deliberate act, not an accident.

## Where deeper knowledge lives

- Knowledge map: [docs/KNOWLEDGE-MAP.md](./KNOWLEDGE-MAP.md)
- Fleet journal: SuperInstance/superinstance-lab → worklog.md (grep
  'quilt-qcells': wave-49 build entries at lines ~634–658; wave-66
  substrate decomposition at lines ~1207–1220, including the live
  stale-mtime refusal and the scratch-copy ALL GREEN)
- `receipts/` — conformance.jsonl (the 21-row fnv1a-64 receipt chain),
  summary.json (claims, totals, per-ledger anchors), ledgers/*.jsonl (the
  16 raw circuit ledgers), keyscan.txt (pre-push secret scan, 0 hits)
- `MicroMoth-quilt` — sibling repo: the sealed CELL-MAPPING design, the
  upstream micromoth.py (@ 5eb1619, byte-identical vendored here), and the
  collapse-ledger wrapper for the receipt-lane variant
- `SuperInstance/AI-Writings` `algebra.md` — the canonical cell algebra
  (five opcodes + adopted) the mapping obeys

## Current frontier (what is open right now)

- No open defects: P1–P4 all PASS as of the verdict and re-verified live in
  wave 66 and wave 69 (this documentation lane re-ran the full battery in a
  scratch copy: identical counts, identical receipt chain tip).
- Extensions the code deliberately leaves open: wrapping `measure_all()` and
  circuit `__add__`; a native-seed `simulate()` upstream (which would retire
  the global-RNG wrapper C6); PORT-style tamper localization on reference
  graphs (the wave-57 snowball item "CIVeX → port P3 tamper localization to
  the lode reference graph"); the AG-CoT × qcells verified-trace corpus idea
  (Clifford-circuit traces with the oracle as exact verifier).
- The multi-reader/negative-control story (two_reader-style) exists for qthe;
  an equivalent adversarial reader for qcells ledgers is unwritten.
