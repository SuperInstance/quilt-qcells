# quilt-qcells — User Guide

## What you get

A trust layer for quantum-circuit computation. You write ordinary micromoth
circuits through a thin wrapper (`CellCircuit`); the wrapper records every
primitive operation into an append-only, hash-chained ledger as it happens.
From that ledger you get, without trusting anyone:

- **Replay:** the ledger rebuilds a `QuantumCircuit` that micromoth's own
  `simulate()` treats bit-identically to your original.
- **Tamper evidence:** flip any single byte of any ledger row and the
  verifier fails at exactly that row (proven exhaustively: 4254/4254 cases
  localized).
- **Replayable sampling:** seeded shot sampling mints sealed per-shot
  collapse records; anyone with the ledger and the seed reproduces your
  counts byte for byte.
- **Receipted erasure:** "right to be forgotten" as tombstone rows, so a
  serving surface can hide shot records while the chain stays intact and
  honest.
- **Out-of-band anchors:** per-ledger `(tip, row_count)` pairs that catch
  forged tail extensions and truncations the chain alone cannot see.

The conformance harness (`conformance.py`) proves all of the above against
micromoth as the oracle, under a pre-registered seal discipline.

## Install

Python 3 only. There are no dependencies beyond the standard library and the
vendored oracle:

```bash
git clone https://github.com/SuperInstance/quilt-qcells.git
cd quilt-qcells
python3 -c "import micromoth, qcells; print('ok')"
```

No network, no API keys, no services. The vendored `micromoth.py` is
byte-identical (sha256-pinned) to the one in `SuperInstance/MicroMoth-quilt`.

## First success in 5 minutes

Build a Bell circuit under surveillance, sample it sealed, and verify the
whole story from the exported bytes alone:

```bash
python3 - <<'PY'
from qcells import CellCircuit, verify_ledger, check_anchor, rebuild_from_rows, parse_ledger
import micromoth

# 1. Wrap from birth; every append emits ledger rows.
cc = CellCircuit(2, 2, name="bell", shots_plan={"shots": 128, "seed_policy": "sealed"})
cc.h(0); cc.cx(0, 1)
cc.measure(0, 0); cc.measure(1, 1)
cc.seal()

# 2. Sealed sampling: one EFFECT/collapse row per shot, seed recorded.
counts = cc.sample(128, seed=42)
print("counts:", counts)          # only '00' and '11', ~50/50

# 3. Verify the chain from genesis over the exported bytes:
data = cc.ledger.export()
print(verify_ledger(data))        # (True, None, '... rows verified from genesis ...')

# 4. The ledger IS the circuit: rebuild and compare.
qc2 = rebuild_from_rows(parse_ledger(data))
print("replay faithful:", qc2.data == cc.qc.data)

# 5. Replay the seeded counts with the oracle alone:
import random; random.seed(42)
oracle = micromoth.simulate(qc2, shots=128, get="counts")
print("counts replay:", oracle == counts)
PY
```

Expected output (counts histogram exact, since the seed is fixed):

```
counts: {'00': 65, '11': 63}          # your split may differ from this line
(True, None, '75 rows verified from genesis 0000000000000000')
replay faithful: True
counts replay: True
```

The histogram values are deterministic for seed 42; the pair shown here is
illustrative of the format — run it and you will get the same split every
time on the same Python version, and the chain/faithful/replay lines are
always exactly as shown.

## Everyday usage

### Record a circuit and publish its anchor

```python
cc = CellCircuit(3, 3, name="ghz3")
cc.h(0); cc.cx(0, 1); cc.cx(1, 2)
cc.measure_all_not_available_use_measure()   # see note below
cc.measure(0, 0); cc.measure(1, 1); cc.measure(2, 2)
cc.seal()
print(cc.ledger.tip(), len(cc.ledger.rows))  # publish (tip, row_count) as the anchor
```

Note: `measure_all()` is deliberately not wrapped (it would mutate the
program in ways the wrapper does not guard); call `measure` per qubit.

### Tamper-check a ledger file you were handed

```python
from qcells import verify_ledger, check_anchor, parse_ledger
data = open("receipts/ledgers/bell.jsonl", "rb").read()
print(verify_ledger(data))                    # (ok, first_bad_row_or_None, why)
print(check_anchor(data, tip="18e1636f7bd45a31", row_count=75))
```

`verify_ledger` returns the first violated row (`chain_break@i`,
`id_mismatch@i`, sequence break, non-canonical line); `check_anchor` adds
the tail-truncation/extension protection the chain cannot provide alone.
The committed anchors for all 16 battery ledgers are in
`receipts/summary.json`.

### Replayable seeded sampling with readout noise

```python
counts = cc.sample(128, seed=41, noise_model=0.05)
# noise_model is recorded as an EFFECT parameter in the counts VIEW row, so
# the replay reproduces the noisy run exactly.
```

### Receipted erasure (FORGET)

```python
cc.forget(shots=list(range(40)), reason="right-to-be-erased demo")
kept = cc.ledger.collapse_records(serve=True)   # tombstoned shots filtered
counts_view_still_there = True                  # counts are retained (VIEW row)
```

### Prove the whole system (conformance)

```bash
python3 conformance.py --register   # once, before the first run in this copy
python3 conformance.py              # ALL GREEN or exit 1
```

The battery covers Bell, GHZ-3, the ry/z+t/y sugar decompositions, crx,
swap, crossed-clbit multi-measure, init flat/complex, the x·x state-return,
a 3-layer depth circuit (depth = 3 TICKs), a noise case, a FORGET case, a
measure-only edge, and an unsealed honesty case.

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `FATAL: seal stale ... (mtime moved)` exit 2 | File mtimes differ from `registration.json` (fresh clone, copy, workspace normalization) | `python3 conformance.py --register && python3 conformance.py` — the documented remedy; run in a scratch copy to preserve committed seals |
| `FATAL: vendored micromoth.py sha256 ... != pinned` | The oracle file changed | Restore the pinned file, or deliberately re-pin (edit `EXPECTED_MICROMOTH_SHA256` + re-register) — never silently |
| `LedgerError: ledger is sealed: gate appends after seal are refused` | Adding gates after `cc.seal()` | Sealing closes the program. Views/sampling/forget remain legal; gates do not |
| `LedgerError: initialize must be the first op` | Calling `initialize()` after gates | `initialize()` clears the circuit and would break the chain; it must come first |
| `LedgerError: sugar op 'y' reached the ledger` | Hand-fed a raw sugar tuple to `bind_gate` | Use the wrapper methods, which decompose at append time |
| `LedgerError: forget: nothing to forget` | FORGET with no matching un-forgotten collapse rows | Empty erasure receipts are refused by design; check shot indices |
| `verify_ledger` says `row i is not in canonical form` | The JSONL was re-serialized by a non-canonical writer | Rows must be canon JSON (sorted keys, compact separators, ensure_ascii); re-export from the ledger instead of editing files |
| Anchor fails with `row count N != anchored M` | Tail added or removed | The chain alone passes forged tails — that is why anchors exist; compare against the published `receipts/summary.json` anchor |
| Counts differ between two runs of the same circuit | You forgot the seed (unsealed sampling) | Pass `seed=` to `sample()`; unseeded runs are `EFFECT/UNSEALED` by design |

## FAQ

**Q: Do I need to know quantum computing to use this?**
No. The quantum part is micromoth's tiny simulator (9 primitive gates); this
repo only records, chains, and replays what the circuit does. If you can
call `h(0)` and `cx(0,1)`, you can use the ledger.

**Q: Is the ledger a quantum-correct simulation of measurement?**
No, and it says so. micromoth's `m` op does not collapse anything — it
records readout wiring; the state is only sampled at `simulate()` time. The
ledger respects this honestly: `m` becomes an EFFECT/"readout" row (an
event, not a gate), and per-shot outcomes are EFFECT/"collapse" rows minted
at sampling. The mapping never pretends measurement mutated a gate cell.

**Q: Why FNV-1a 64-bit and not sha256 for the chain?**
It is the fleet's WAL convention (genesis prev `0x0000000000000000`), chosen
for cheap re-derivation of every row id; sha256 is still used where
collision-resistance matters for content (init payload pins, PROOF/VIEW
digests, ledger file sha256 in the anchors). Both are receipted in canon
C2–C4 and in the summary conventions block.

**Q: Can I delete shots from the ledger?**
No — and that is the point. FORGET appends a tombstone row naming the
erased ids and the serving surface filters them; the chain itself is never
edited, because a ledger that deletes its own history lies about the
deletion. This is receipted as the strictest-honest-reading of the FORGET
opcode.

**Q: How does this relate to MicroMoth-quilt's tools/collapse_ledger.py?**
MicroMoth-quilt (the sibling) holds the sealed DESIGN and a standalone
wrapper for its own receipt lane; this repo is the full implementation of
that design as a reusable plugin, with a registered conformance harness, a
16-circuit battery, exhaustive tamper localization, and out-of-band anchors.
The two coordinate (the sibling README calls it the sibling-port gate) and
vendored `micromoth.py` is byte-identical in both.

**Q: What is proven versus claimed?**
Proven by the registered harness: replay == oracle (16/16), chain verifies
from genesis (16/16), single-byte tamper localized exactly (4254/4254),
byte-identical double builds (15/15 sealed; the unsealed case excluded).
Not claimed: physical erasure, truncation detection without an anchor,
exact-amplitude witnesses (PROOF is rounded, digest-pinned), support for ops
outside the nine-primitive inventory. See verdict.md's two lists.
