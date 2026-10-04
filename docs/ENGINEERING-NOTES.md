# quilt-qcells — Engineering Notes

## Architecture

Three planes: the wrapped circuit (left), the ledger it emits (center), and
the verification plane that consumes exported bytes only (right).

```
 user calls              CellCircuit (sync emission)        CellLedger (append-only)
 ------------->   h(0) --------------------------->  [LINK]  circuit-boundary row
                  cx(0,1) ------------------------>   [BIND]  {op:"h", qubits:[0]}
                  measure(q,b) ------------------->   [BIND]  {op:"cx", ...}
                  sample(shots, seed) ------------>   [EFFECT] readout (m wiring)
                      |   random.seed(seed)               [TICK]  moment closures
                      |   simulate(get='memory')          [EFFECT] collapse xN
                      |   restore RNG                     [VIEW]  counts + params
                      v                                   [PROOF] rounded-sv digest
             receipts/ledgers/<case>.jsonl                [FORGET] tombstone rows
             (canonical JSONL, one id per row)
                                                                  |
                                                                  v
                                              verify_ledger(data)   <- genesis walk
                                              check_anchor(tip, n)  <- out-of-band
                                              rebuild_from_rows()   -> QuantumCircuit
                                              micromoth.simulate()  -> oracle equality
```

Data flow guarantees: the wrapper's `_sync` derives rows from the circuit's
actual `qc.data` tuples (ledger faithful by construction); the verifier
never trusts a live object — it re-derives everything from exported bytes;
replay equality is measured against micromoth's own `simulate()` as the
oracle, itself pinned by sha256.

## Invariants

1. **Single linear chain over all rows, from genesis.** Row i's `prev` is
   row i-1's derived id; row 0's prev is `0000000000000000`. Enforced by
   `verify_ledger` (P2) and by the negative control N2 (dropped row fails
   at the sequence break).
2. **Only primitive ops in BIND rows.** `PRIMITIVE_OPS = {init, m, x, h,
   rx, rz, cx, crx, swap}`; sugar `{y, z, ry, t}` raises at emission
   (P2's no-sugar check).
3. **The ledger is the circuit.** `rebuild_from_rows(parse(export(cc))) ==
   cc.qc` and statevectors are bit-equal (P1), including through the init
   payload sha256 pin — a re-forged chain with a doctored payload refuses
   to replay (N4).
4. **Fail-closed on tamper.** Any single-byte content/id/prev flip localizes
   to exactly the tampered row (P3, exhaustive 4254/4254); forged tails and
   truncations are caught by published anchors, forged payloads by the pin
   (N1/N3/N4).
5. **Sealed vs unsealed is structural.** Collapse rows carry
   `status: SEALED|UNSEALED` from the presence of a seed; unsealed rows
   carry no replayability claim, and N5 keeps the hole real (4 unsealed
   runs must disagree).
6. **Seal-before-run.** Claims registered PENDING + file seals verified at
   every run; stale seal = exit 2. Verified live in wave 66 and wave 69.
7. **Byte-identical determinism.** Same circuit + seed → byte-identical
   ledger; same sources → byte-identical receipts (no wall-clock rows).

## Failure modes & blast radius

- **Stale seal (exit 2):** any clone/copy whose mtimes differ refuses to
  run. Blast radius: zero (refusal happens before any computation or
  receipt write). Remedy: re-register + re-run.
- **Oracle moved (exit 2):** vendored micromoth.py sha256 mismatch refuses
  before anything runs. This is the guard against "the physics changed and
  nobody noticed".
- **Tampered ledger:** `verify_ledger` names the first violated row and
  stops; the anchor catches tail games the chain cannot see. Blast radius:
  a single ledger file; the conformance receipt chain (separate file) is
  unaffected.
- **LedgerError at emission** (sugar op, post-seal gate, late initialize,
  empty forget): the ledger was never written for the offending call — the
  chain remains valid; the caller's mistake is loud.
- **Unsealed sampling:** non-deterministic by definition; contained by
  status marking and exclusion from all determinism claims (N5 actively
  verifies the hole still exists).
- **What can NOT fail silently:** row id forgery (id re-derivation), prev
  forgery (chain walk), row deletion (sequence break), row addition
  (anchor), payload smuggling (sha256 pin). The one honest gap — requiring
  an anchor — is documented and receipted, not hidden.

## Performance & cost envelope

- Full conformance: 16 circuits, 1418 ledger rows, 4254 exhaustive tamper
  cases, 5 negative controls, in ~6 s single-threaded CPU (measured live
  this wave in a scratch copy; matching the wave-66 dog-food's 6.4 s).
- Ledger costs are linear in ops and shots: the bell.jsonl ledger is 75
  rows for 2 gates + 64 shots; GHZ-3 is 141 rows for 3 gates + 128 shots.
- FNV-1a over short canonical JSON rows is nanosecond-scale per row;
  sha256 is used only for payload/digest/file pins. No memory concerns at
  realistic circuit sizes; the exponential wall belongs to micromoth's
  2**n statevector, not the ledger.
- No services, no network, no spend. The whole artifact is offline.

## Operations

- **Runbook:** `python3 conformance.py --register` (once per copy, after
  any source edit) → `python3 conformance.py` (ALL GREEN gate).
- **Publishing:** push with staged-token discipline per fleet law; the
  pre-push artifact is `receipts/keyscan.txt` (regex + env-name probes,
  total hits 0 — env NAMES only are scanned, values never enter the repo).
- **Anchors as the trust root:** `receipts/summary.json` publishes
  `(tip, rows, sha256)` per ledger; a verifier pins those out-of-band and
  `check_anchor` enforces them. If you re-run conformance, the anchors are
  byte-identical — any drift means the sources moved.
- **Credentials model:** none. No env vars, no keys, no network. The only
  security surface is file integrity, which the chain + anchors + keyscan
  cover.

## Design decisions & why

1. **Implement the design as a plugin, not a patch.** micromoth.py is
   vendored and unmodified (C6; sha256-pinned) — the ledger observes via
   the public surface. Tradeoff: the global-RNG seeding seam (C6) is
   slightly awkward; gain: the oracle stays byte-identical to the sibling
   repo's sealed baseline, and the pin refuses any silent drift.
2. **Sync-based emission over intercepting mutation.** The wrapper forwards
   then absorbs `qc.data` tails. Tradeoff: direct pokes at `cc.qc.data`
   bypass recording (documented); gain: the ledger is faithful by
   construction and the wrapper stays a thin, auditable shim.
3. **One chain over all opcodes (C3).** The design pinned prev-linkage for
   gate cells AND for PROOF/EFFECT/TICK rows; the only reading satisfying
   both without forking the ledger is a single chain. Tradeoff: opcode
   sub-ledgers would be prettier; gain: one walk verifies everything, and
   tamper localization stays trivial.
4. **FORGET as tombstone append (C5).** Physical excision breaks every
   downstream link and destroys tamper-evidence. Tradeoff: bytes stay;
   gain: erasure is itself receipted, counts remain computable, and the
   serving surface gives the "right to be erased" semantics without lying.
5. **mtime in the seal.** sha256+size+mtime binds claims to the exact code
   version with sub-second precision. Tradeoff (bitten live, twice): any
   mtime-normalizing environment refuses to run — the wave-66 dog-food and
   this wave both hit it; the wave-66 lesson ("prefer content-sha seals")
   stands, but the committed seal discipline was left intact because
   failing closed is the mechanism, and the remedy is one command.
6. **No wall-clock in receipts.** Two runs must produce byte-identical
   receipt files, which turns "determinism" from a claim into a diff.
   Tradeoff: registration keeps the only timestamp; gain: the crown is
   mechanically checkable by anyone.
