# quilt-qcells — Developer Guide

## Code layout

Small by design — two source files, one harness, receipts:

| Path | What it is |
|---|---|
| `qcells.py` (~590 lines) | The plugin. Canon C1–C6 in the docstring; `CellLedger` (chain core + opcode emissions + tombstones + export), `CellCircuit` (the wrapper), `verify_ledger` / `parse_ledger` / `check_anchor` / `rebuild_from_rows`. |
| `conformance.py` (~620 lines) | The proof harness. Seal discipline (`--register`, `check_registration`), the 16-circuit `BATTERY`, `tamper_variants` + `_reforge_from`, five negative controls, claim attribution, receipt + summary writers. |
| `micromoth.py` | Vendored oracle, byte-identical to `MicroMoth-quilt@5eb1619`; sha256 pinned in code and registration. |
| `registration.json` | Claims P1–P4 (status PENDING) + sha256/mtime/size seals for the three source files; written by `--register`, re-verified before every run. |
| `verdict.md` | The honest verdict: claim table, counts, negative controls, proven-vs-not-claimed lists. |
| `receipts/conformance.jsonl` | The conformance receipt chain (21 fnv1a-64 rows from genesis, tip `73583aaef12b1d4d`). |
| `receipts/summary.json` | Claims, totals, per-ledger anchors (`rows`/`tip`/`sha256`/`gates`/`collapses`/`ticks`), conventions block. |
| `receipts/ledgers/*.jsonl` | The 16 raw circuit ledgers (canonical JSONL, one canon row + id per line). |
| `receipts/keyscan.txt` | Pre-push secret scan record (regex + env-name probes; total hits 0). |
| `docs/` (wave-69) | This documentation layer. |

## Core concepts

Named exactly as the code names them:

1. **Canon C1–C6** (`qcells.py` docstring). The design receipt left byte-level
   encoding open; these six pinned choices close it: C1 canonical JSON
   encoding; C2 row shape `{seq, op, kind, args, prev}` with derived `id`
   = fnv1a-64 over the id-less body; C3 ONE linear chain over all rows
   regardless of opcode; C4 standard FNV-1a 64 (basis `0xcbf29ce484222325`,
   prime `0x100000001b3`, lowercase hex); C5 the opcode mapping (below);
   C6 seed plumbing = `random.seed()` on the global RNG before `simulate()`
   (micromoth.py unmodified).
2. **The seven opcodes** (`OPCODES`): LINK (one circuit-boundary row: name,
   n, m, shots_plan, simulator sha256 pin), BIND (one gate row; `init`
   carries payload + payload_sha256), EFFECT (two kinds: "readout" for the
   non-collapsing `m` op, "collapse" per shot with seed; `seed: null` rows
   are EFFECT/UNSEALED), VIEW (`get` + digest; counts views also carry
   shots/seed/noise/counts), TICK (closes a qubit-disjoint moment; depth =
   TICK count), PROOF (statevector witness at the current TICK: rounded
   amplitude pairs, sha256 digest only), FORGET (tombstone append naming
   erased ids).
3. **Sync-based emission** (`CellCircuit._sync`). The wrapper forwards each
   call to the wrapped `QuantumCircuit`, then absorbs any new `qc.data`
   tuples into the ledger. The ledger is therefore faithful to the circuit
   by construction — it never invents rows, it records what actually landed.
4. **Greedy TICK layering** (`_layer_touch`). Gates are assigned to the open
   layer unless their qubits intersect it; a conflict closes the layer with
   a TICK row and opens the next. Only BIND gate rows drive layering
   (`m` readouts are records, not gates). `seal()` closes the open layer.
   TICK is monotonic — rows append even when the state returns home (x·x).
5. **Fail-closed verification.** `verify_ledger` recomputes the chain from
   genesis over exported bytes and returns `(ok, first_bad_row, why)` with
   named reasons (`id_mismatch@i`, `chain_break@i`, sequence break,
   non-canonical line, truncated file). `check_anchor` adds the
   `(tip, row_count)` out-of-band check. `rebuild_from_rows` re-derives the
   circuit and refuses a doctored `init` payload via its sha256 pin
   (depth-2 defense).
6. **Seal discipline** (`conformance.py`). Claims are registered PENDING
   with sha256+mtime+size seals BEFORE any run; every run re-verifies and
   exits 2 on any staleness (sha moved, mtime moved, oracle moved). The
   remedy is always "re-register and re-run" — never bypass.

## How to extend

### Add a circuit to the battery

```python
def _mycase(cc):
    cc.h(0); cc.rx(0.3, 0); cc.cx(0, 1)
    cc.measure(0, 0); cc.measure(1, 1)

BATTERY.append({
    "name": "mycase", "n": 2, "m": 2, "build": _mycase,
    "shots": 64, "seed": 101, "views": ["statevector"],
    # optional pins: "expect_heads": ["h","rx","cx"], "expect_ticks": 2,
    # "noise": 0.02, "forget": {...}, "unsealed": True
})
```

Then re-register and re-run (`--register` first — your edit changed
`conformance.py`'s seal). A battery entry automatically gets: chain check,
genesis check, no-sugar check, replay fidelity, statevector equality, PROOF
digest re-derivation, VIEW digest re-derivation, sealed counts replay +
EFFECT-row fold, double-build determinism, and the exhaustive 3-variant
single-byte tamper sweep over every row.

### Add a new opcode emission

Only do this by amending the canon first: the algebra says "do not add
opcodes" casually — an adopted opcode needs a CELL-MAPPING-style rationale.
If you proceed: add the name to `OPCODES`, teach `CellLedger` an emission
method that ends in `self._append(op, kind, args)`, decide whether
`rebuild_from_rows` consumes it or ignores it (event rows must extend no
program), add a battery case that exercises it, and re-register. Note that
`verify_ledger` rejects unknown opcodes by design, so exported old ledgers
stay verifiable while new ones move forward.

### Wrap more QuantumCircuit surface

`measure_all()` and `__add__` are unwrapped on purpose. To wrap one: forward
the call, then `self._sync()`; but first decide the ledger semantics —
`measure_all` creates clbits (a LINK-level fact, not a gate), and `__add__`
concatenates two chains (which would need cross-ledger LINK rows). Both are
listed in the README's "does NOT claim" block; change the block in the same
commit as the code.

### Consume ledgers from another language

The export format is canonical JSONL: each line is
`canon({seq, op, kind, args, prev, id})` — sorted keys, compact separators,
`ensure_ascii`, UTF-8. A verifier in any language: parse each line, re-can
it to confirm byte form, recompute `id = fnv1a64(canon({seq,op,kind,args,prev}))`,
check `prev` linkage from `"0000000000000000"`. That is the entire protocol;
`crossimpl/`-style cross-language ports are welcome.

## Testing

There is no pytest suite; `conformance.py` IS the test suite:

```bash
python3 conformance.py --register   # re-seal after any source edit
python3 conformance.py              # ALL GREEN, exit 0; else exit 1 (failures) / 2 (stale seals)
```

ALL GREEN means, concretely (verified live in wave 69): 16 circuits, 1418
ledger rows, P1 replay==oracle 16/16, P2 chain-from-genesis + no-sugar
16/16, P3 exhaustive tamper 4254/4254 localized at exactly the tampered row,
P4 byte-identical double builds 15/15 (the unsealed case honestly excluded),
5/5 negative controls, receipt chain tip `73583aaef12b1d4d` (21 rows), and
byte-identical `receipts/conformance.jsonl` + `summary.json` across runs
(no wall-clock values enter receipts — that is what makes the crown
checkable). Runtime ~6 s.

## Conventions

- **Fail-closed everywhere.** Every anomaly raises `LedgerError` or exits
  with a named message; nothing is ever silently repaired, skipped, or
  faked green.
- **No wall-clock in receipts.** Determinism is byte-identity of receipt
  files; timestamps live in registration (`created_utc`) only.
- **Honest splits are receipted inline.** Non-obvious semantic choices
  (m-as-readout-EFFECT, FORGET-as-tombstone, payload pins) carry their
  rationale in the code where the next reader will trip over them.
- **Named seeds in the battery** (42, 7, 11, 3, 5, 13, 17, 21, 23, 29, 31,
  37, 41, 43, 99; `None` only for the unsealed honesty case).
- **Commit style:** history starts `49-c:` per the verdict; keep messages
  task-prefixed and receipt-referencing.

## Gotchas for editors

- Editing `qcells.py`, `conformance.py`, or `micromoth.py` invalidates the
  registration seals — that is the intended workflow (edit → `--register`
  → run), but forgetting it produces exit 2, not a green run.
- `receipts/` are generated deterministically; if your run changes them,
  something in the sources changed semantics — investigate, never hand-edit.
- `tamper_variants` depends on the exact canonical line layout (`"id":"`
  marker positions); changing C2/C3 breaks the exhaustive sweep's
  assumptions, and with them P3's meaning.
- The `m`-as-EFFECT choice means `expect_heads` never contains `'m'`; if you
  change readouts to BIND rows, update the battery pins, the no-sugar check
  semantics, and the verdict text together.
- Do not add dependencies. The value proposition (stdlib + one vendored
  file, no network) is pinned in README and verdict alike.
- The seal binds mtime to the second (±1.0 s tolerance). On filesystems that
  normalize mtimes (this workspace does), every fresh copy needs
  re-registration — prefer content-sha seals if you fork the discipline.
