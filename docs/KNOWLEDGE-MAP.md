# quilt-qcells — Knowledge Map
> The index of indexes. Everything deeper, with one line each.

## In this repo

- `qcells.py` — the plugin: canon C1–C6 docstring, `CellLedger` (chain core, opcode emissions, TICK layering, FORGET tombstones, export), `CellCircuit` (sync-based wrapper), `verify_ledger` / `parse_ledger` / `check_anchor` / `rebuild_from_rows` (byte-level verification plane).
- `conformance.py` — the proof harness: seal discipline (`--register`, exit-2 staleness checks, pinned oracle sha256), 16-circuit BATTERY with named seeds, exhaustive single-byte tamper machinery (id/kind/prev flips + full reforge), five negative controls, claim attribution, receipt/summary writers.
- `micromoth.py` — vendored oracle, byte-identical to MicroMoth-quilt @ 5eb1619 (sha256 `bbd10ac2…`); pin-checked fail-closed at every run.
- `registration.json` — claims P1–P4 PENDING + sha256/mtime/size seals over the three sources; created 2026-09-28T05:45:00Z (task 49-c); the pre-run registration the discipline requires.
- `verdict.md` — the honest verdict: claim table (P1–P4 PASS), counts (16 circuits, 1418 rows, 4254/4254 tamper, 5/5 negatives, tip `73583aaef12b1d4d`), what is proven vs not claimed, provenance.
- `receipts/conformance.jsonl` — the 21-row fnv1a-64 conformance receipt chain from genesis.
- `receipts/summary.json` — claims, totals, per-ledger anchors (rows/tip/sha256/gates/collapses/ticks), conventions block.
- `receipts/ledgers/*.jsonl` — 16 raw circuit ledgers (bell, ghz3, ry/zt/y_decomposition, crx_case, swap_case, crossed_measure, init_flat, init_complex, xx_return, layers_depth, noise_bell, forget_bell, measure_only, unsealed_bell).
- `receipts/keyscan.txt` — pre-push secret-scan record: regex probes (ghp_token, github_pat, sk_key, moth_key, apikey_val) and env-NAME probes; total hits 0 → CLEAN. Contains no secret values.
- `docs/` — wave-69 documentation layer (this package).

## Pre-existing docs (before the wave-69 docs layer)

- `README.md` — identity, the files table, run commands, and the load-bearing "What it proves / does NOT claim" pair of lists.
- `verdict.md` — the full verdict with discipline section (registration before runs, identical seals at registration and final green run), claim table, conformance counts, honest failures/limits, artifact list.
- Wave-69 additions: `docs/ONBOARDING.md`, `docs/USER-GUIDE.md`, `docs/DEVELOPER-GUIDE.md`, `docs/ENGINEERING-NOTES.md`, `docs/CTO-BRIEF.md`, `docs/KNOWLEDGE-MAP.md`, plus the Documentation routing section appended to `README.md`.

## In the fleet

- `SuperInstance/MicroMoth-quilt` — upstream/sibling: sealed the CELL-MAPPING DESIGN this repo implements; source of the vendored oracle (micromoth.py @ 5eb1619); its own receipt-lane wrapper (`tools/collapse_ledger.py`) is the lane-local variant. Relationship: implements.
- `SuperInstance/AI-Writings` — upstream canon: `algebra.md` defines the five opcodes + adopted ones and the fnv1a-64/genesis conventions.
- `SuperInstance/jev-garden` — downstream consumer: its qcells adapter rides "the real 16-ledger/1418-row soil" (wave 50-b, worklog line ~677).
- `SuperInstance/quilt` — the reactive cell runtime whose cells/ledger idioms the mapping translates; `quilt-gpu-lab` — ledger-sealing doctrine precedent.
- Substrate family (wave-66 corpus): `qthe`, `quilt-jepa`, `jev-quilt` — decomposed in the same pass; `download/decomposition-atlas/parts/substrate/quilt-qcells.json` (in the lab workspace) holds the 21-part inventory with file:line evidence.
- Proposed ports (worklog line ~848/855): AG-CoT verified-trace corpus (Aaronson-Gottesman Clifford traces; the qcells oracle is the exact verifier) and CIVeX-style tamper localization ported to lode reference graphs.

## In the journal

SuperInstance/superinstance-lab → worklog.md, grep 'quilt-qcells':

- Line ~634 (wave 49, task 49-c build): "CELL-MAPPING design receipt implemented as a working modular plugin — new repo quilt-qcells"; resume-first note (no repo on disk/remote, built fresh); canon C1–C6 receipted in-code; conformance battery of 16 circuits; registration seal discipline.
- Line ~637: vendored micromoth.py byte-identical (sha256 bbd10ac2…, fail-closed pin; upstream 5eb1619).
- Line ~638: mapping decisions recorded (gate→BIND, 'm'→EFFECT/readout honest split, per-shot→EFFECT/collapse with seed=null = EFFECT/UNSEALED, views→VIEW digest-only, greedy qubit-disjoint TICK layers, PROOF rounded-amplitude sha256 witness, FORGET tombstone strictest-honest-reading, seeded sampling global-RNG wrapper).
- Line ~644 / ~658: published SuperInstance/quilt-qcells @ 615ddcf (remote==local verified; created via /user/repos — org endpoint 404s, token identity is the user account; receipted); "CELL-MAPPING is now executed law"; 16/16 replay-verify, 1418 rows, 4254/4254 tamper localization, 5/5 negatives, determinism crown 15/15, tip 73583aaef12b1d4d; no PR (embassy review first).
- Line ~663: wave-49 push census (qthe 43d741b, NEW quilt-qcells 615ddcf, NEW quilt-jepa 6896b77).
- Lines ~848, ~855 (wave ~57): qcells' oracle cited as "the exact verifier" for the AG-CoT verified-trace snowball item.
- Lines ~1207–1220 (wave 66 decomposition): qcells STUDIED (README + qcells.py 588 lines + conformance seal discipline + verdict); DOG-FOOD: live-verified stale-mtime refusal ("FATAL: seal stale (mtime moved)") then ALL GREEN in /tmp scratch (P1–P4, 16 circuits, 1418 rows, 4254/4254, 5/5 negatives, 6.4 s, tip identical to committed receipts — byte-identical determinism re-confirmed); 21 parts inventoried.
- Task IDs found: 49-c (the build), 49-b context (wave push census), the wave-66 substrate-decomposition task (line 1207). Cited-by: 50-b (jev-garden), wave-57 papers lane.

## Receipts of record

- `registration.json` — proves the claims were registered BEFORE the runs and bound to the exact code (seals: qcells.py `fb4f54e7…`, conformance.py `4643ada3…`, micromoth.py `bbd10ac2…`).
- `receipts/conformance.jsonl` — the conformance run's own hash chain (21 rows, tip `73583aaef12b1d4d`): per-circuit PASS rows with sha256/tip/ticks plus the negative controls.
- `receipts/summary.json` — the machine-checkable verdict: claims P1–P4, totals (1418 rows, 4254 localized), and the anchors that make every ledger challengeable out-of-band.
- `receipts/ledgers/bell.jsonl` (and 15 siblings) — the raw evidence that the ledger IS the circuit; each line independently re-verifiable.
- `receipts/keyscan.txt` — proves the pre-push hygiene check ran and found zero secret hits.
- `verdict.md` — the human-readable verdict tying all of the above together with the honest limits.

## How to search further

```bash
# All ledger rows of one circuit, opcode census:
python3 - <<'PY'
import json, collections
rows = [json.loads(l) for l in open('receipts/ledgers/bell.jsonl')]
print(collections.Counter(r['op'] for r in rows))
PY

# Every receipted rationale in the canon:
grep -n "receipted\|honest\|strictest" qcells.py | head -20

# Claim-to-check attribution:
grep -n "CLAIM_PREFIX" conformance.py

# The anchors you can pin out-of-band:
python3 -c "import json; d=json.load(open('receipts/summary.json')); print({k:(v['tip'],v['rows']) for k,v in d['anchors'].items()})"

# Journal history:
grep -n "quilt-qcells" /home/z/my-project/worklog.md
grep -n "CELL-MAPPING" /home/z/my-project/worklog.md /home/z/my-project/MicroMoth-quilt/docs/CELL-MAPPING.md
```
