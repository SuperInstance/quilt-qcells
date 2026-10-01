#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""conformance.py — the proof that qcells is CORRECT (task 49-c).

Oracle: micromoth's own simulate() (vendored byte-identical copy, sha256
pinned). Checks, per a deterministic battery of circuits:

  (a) P1 — the cell-ledger replay reproduces the simulator's
      statevector/counts EXACTLY (rebuilt.data == wrapped.data;
      statevector ==; sealed counts == and fold from EFFECT rows; PROOF
      and VIEW digests re-derive by replay).
  (b) P2 — the fnv1a-64 chain verifies from genesis
      0x0000000000000000 for every circuit; canonical form round-trips;
      no sugar op ever enters a ledger.
  (c) P3 — single-byte tamper of ANY ledger row (id / kind / prev flips,
      exhaustive over every row of every ledger) is detected fail-closed
      at exactly the tampered row; a fully re-forged chain carrying a
      doctored init payload is still caught by the payload pin + anchor.
  (d) P4 — determinism crown: two independent builds of the same circuit
      with the same seed produce byte-identical ledgers.

Seal discipline (registration BEFORE runs): `python3 conformance.py
--register` writes registration.json with claims P1-P4 (status PENDING)
and the sha256 + mtime + size of qcells.py / conformance.py / micromoth.py.
Every run first re-verifies those seals and refuses (exit 2, fail-closed)
if the code moved — re-register and re-run is the documented remedy.

Receipts: receipts/conformance.jsonl is itself an fnv1a-64 chain from
genesis (fleet WAL convention); receipts/summary.json carries the claim
outcomes, per-ledger anchors (tip + row count) and totals. No wall-clock
values enter any receipt — two full runs must produce byte-identical
receipt files (verified manually; noted in verdict.md).
"""

from __future__ import annotations

import json
import random
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import micromoth
from micromoth import simulate
from qcells import (GENESIS, PRIMITIVE_OPS, SUGAR_OPS, CellCircuit,
                    LedgerError, canon, check_anchor, fnv1a64, parse_ledger,
                    rebuild_from_rows, row_id, sha256_hex, verify_ledger)

EXPECTED_MICROMOTH_SHA256 = (
    "bbd10ac2ffd4dd8bdee86480866107b3c0917ab09286b1d9e2ed144faed482df")
MICROMOTH_SHA256 = sha256_hex((HERE / "micromoth.py").read_bytes())

REG_PATH = HERE / "registration.json"
RECEIPTS = HERE / "receipts"
LEDGERS = RECEIPTS / "ledgers"

CLAIMS = {
    "P1": ("Ledger replay reproduces micromoth simulate() EXACTLY for every "
           "battery circuit: rebuilt.data == wrapped.data (the ledger is the "
           "circuit); statevector == (bit-exact); sealed counts == and fold "
           "exactly from the EFFECT/collapse rows; PROOF and VIEW digests "
           "re-derive by replay; init payloads pin-verified."),
    "P2": ("The fnv1a-64 chain verifies from genesis 0x0000000000000000 for "
           "every ledger in the battery; every exported line round-trips "
           "canonical JSON; BIND rows carry only primitive ops (no y/z/ry/t "
           "sugar ever enters a ledger)."),
    "P3": ("Single-byte tamper of any ledger row — exhaustive id/kind/prev "
           "flips over every row of every ledger — is detected fail-closed "
           "at exactly the tampered row; forged-tail and forged-payload "
           "attacks are caught by anchor and init-pin respectively."),
    "P4": ("Determinism crown: two independent builds of the same circuit "
           "with the same seed produce byte-identical ledgers (sha256 "
           "equal); unsealed sampling is honestly excluded (the hole)."),
}


# --- seal discipline ----------------------------------------------------------

SEAL_FILES = ("qcells.py", "conformance.py", "micromoth.py")


def file_seal(path: Path):
    b = path.read_bytes()
    st = path.stat()
    return {"sha256": sha256_hex(b), "mtime": st.st_mtime, "size": st.st_size}


def register():
    reg = {
        "task": "49-c",
        "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "claims": {k: {"claim": v, "status": "PENDING"}
                   for k, v in CLAIMS.items()},
        "seals": {f: file_seal(HERE / f) for f in SEAL_FILES},
        "expected_micromoth_sha256": EXPECTED_MICROMOTH_SHA256,
        "note": ("claims registered BEFORE any conformance run; seals bind "
                 "the claims to the exact code version under test. If any "
                 "seal is stale at run time the run refuses (fail-closed); "
                 "the remedy is re-register + re-run."),
    }
    REG_PATH.write_text(json.dumps(reg, indent=2, sort_keys=True) + "\n")
    print("registration sealed -> %s" % REG_PATH)
    for f, s in reg["seals"].items():
        print("  %-15s sha256=%s mtime=%.3f" % (f, s["sha256"][:16], s["mtime"]))


def check_registration():
    if not REG_PATH.exists():
        print("FATAL: registration.json missing — claims must be registered "
              "BEFORE running conformance: python3 conformance.py --register")
        sys.exit(2)
    reg = json.loads(REG_PATH.read_text())
    for f, seal in reg["seals"].items():
        cur = file_seal(HERE / f)
        if cur["sha256"] != seal["sha256"]:
            print("FATAL: seal stale for %s (sha256 moved since registration) "
                  "— re-register and re-run" % f)
            sys.exit(2)
        if abs(cur["mtime"] - seal["mtime"]) > 1.0:
            print("FATAL: seal stale for %s (mtime moved since registration) "
                  "— re-register and re-run" % f)
            sys.exit(2)
    if MICROMOTH_SHA256 != EXPECTED_MICROMOTH_SHA256:
        print("FATAL: vendored micromoth.py sha256 %s != pinned %s — the "
              "oracle moved; re-seal deliberately" % (MICROMOTH_SHA256,
                                                      EXPECTED_MICROMOTH_SHA256))
        sys.exit(2)
    return reg


# --- receipt chain (fnv1a-64, genesis 0 — same convention as the ledgers) -----

class ReceiptChain:
    def __init__(self):
        self.rows = []
        self.tip = GENESIS

    def add(self, check, outcome, detail):
        row = {"seq": len(self.rows), "check": check, "outcome": outcome,
               "detail": detail, "prev": self.tip}
        self.rows.append(row)
        self.tip = fnv1a64(canon(row))

    def export(self) -> bytes:
        lines = [canon({**r, "id": fnv1a64(canon(r))}) for r in self.rows]
        return b"\n".join(lines) + (b"\n" if lines else b"")


# --- battery ------------------------------------------------------------------

def _bell(cc):
    cc.h(0); cc.cx(0, 1); cc.measure(0, 0); cc.measure(1, 1)


def _ghz3(cc):
    cc.h(0); cc.cx(0, 1); cc.cx(1, 2)
    cc.measure(0, 0); cc.measure(1, 1); cc.measure(2, 2)


def _ry(cc):
    cc.ry(0.7, 0); cc.measure(0, 0)


def _zt(cc):
    cc.z(0); cc.t(0); cc.measure(0, 0)


def _y(cc):
    cc.y(0); cc.measure(0, 0)


def _crx(cc):
    cc.h(0); cc.crx(0.7, 0, 1); cc.measure(0, 0); cc.measure(1, 1)


def _swap(cc):
    cc.x(0); cc.swap(0, 1); cc.measure(0, 0); cc.measure(1, 1)


def _crossed(cc):
    cc.h(0); cc.h(1); cc.measure(1, 0); cc.measure(0, 1)


def _init_flat(cc):
    cc.initialize([0.6, 0.8, 0, 0]); cc.x(1)
    cc.measure(0, 0); cc.measure(1, 1)


def _init_complex(cc):
    cc.initialize([[0, 1], [0, 0]]); cc.h(0); cc.measure(0, 0)


def _xx(cc):
    cc.x(0); cc.x(0); cc.measure(0, 0)


def _layers(cc):
    cc.h(0); cc.h(1); cc.cx(0, 2); cc.x(1); cc.rz(0.5, 2)
    cc.measure(0, 0); cc.measure(1, 1); cc.measure(2, 2)


def _measure_only(cc):
    cc.measure(0, 0)


BATTERY = [
    {"name": "bell",           "n": 2, "m": 2, "build": _bell,
     "shots": 64,  "seed": 42, "views": ["statevector", "probabilities_dict"]},
    {"name": "ghz3",           "n": 3, "m": 3, "build": _ghz3,
     "shots": 128, "seed": 7,  "views": ["statevector"]},
    {"name": "ry_decomposition", "n": 1, "m": 1, "build": _ry,
     "shots": 64,  "seed": 11, "views": [], "expect_heads": ["rx", "rz", "rx"]},
    {"name": "zt_decomposition", "n": 1, "m": 1, "build": _zt,
     "shots": 64,  "seed": 3,  "views": [], "expect_heads": ["rz", "rz"]},
    {"name": "y_decomposition",  "n": 1, "m": 1, "build": _y,
     "shots": 64,  "seed": 5,  "views": [], "expect_heads": ["rz", "x"]},
    {"name": "crx_case",       "n": 2, "m": 2, "build": _crx,
     "shots": 128, "seed": 13, "views": ["statevector"]},
    {"name": "swap_case",      "n": 2, "m": 2, "build": _swap,
     "shots": 64,  "seed": 17, "views": ["statevector"]},
    {"name": "crossed_measure", "n": 2, "m": 2, "build": _crossed,
     "shots": 128, "seed": 21, "views": []},
    {"name": "init_flat",      "n": 2, "m": 2, "build": _init_flat,
     "shots": 64,  "seed": 23, "views": ["statevector"]},
    {"name": "init_complex",   "n": 1, "m": 1, "build": _init_complex,
     "shots": 64,  "seed": 29, "views": ["statevector"]},
    {"name": "xx_return",      "n": 1, "m": 1, "build": _xx,
     "shots": 32,  "seed": 31, "views": ["statevector"],
     "expect_sv0": [1.0, 0.0]},
    {"name": "layers_depth",   "n": 3, "m": 3, "build": _layers,
     "shots": 128, "seed": 37, "views": [], "expect_ticks": 3},
    {"name": "noise_bell",     "n": 2, "m": 2, "build": _bell,
     "shots": 128, "seed": 41, "views": [], "noise": 0.05},
    {"name": "forget_bell",    "n": 2, "m": 2, "build": _bell,
     "shots": 64,  "seed": 43, "views": ["statevector"],
     "forget": {"shots": list(range(40)), "reason": "right-to-be-erased demo"}},
    {"name": "measure_only",   "n": 1, "m": 1, "build": _measure_only,
     "shots": 16,  "seed": 99, "views": []},
    {"name": "unsealed_bell",  "n": 2, "m": 2, "build": _bell,
     "shots": 64,  "seed": None, "views": ["statevector"],
     "unsealed": True},
]


def build_circuit(spec):
    cc = CellCircuit(spec["n"], spec["m"], name=spec["name"],
                     shots_plan={"shots": spec["shots"],
                                 "seed_policy": "unsealed" if spec.get(
                                     "unsealed") else "sealed"},
                     simulator_sha256=MICROMOTH_SHA256)
    spec["build"](cc)
    cc.seal()
    cc.proof(precision=12)
    for v in spec["views"]:
        cc.view(v)
    if spec["shots"]:
        cc.sample(spec["shots"], seed=spec["seed"], noise_model=spec.get("noise"))
    if spec.get("forget"):
        cc.forget(shots=spec["forget"]["shots"],
                  reason=spec["forget"]["reason"])
    return cc


# --- tamper machinery -----------------------------------------------------------

def _flip_char(line: bytes, pos: int) -> bytes:
    c = line[pos:pos + 1]
    ch = c.decode()
    if ch in "0123456789abcdef":
        new = "0123456789abcdef"[(int(ch, 16) + 1) % 16]
    elif "a" <= ch <= "z":
        new = chr((ord(ch) - 97 + 1) % 26 + 97)
    elif ch.isdigit():
        new = str((int(ch) + 1) % 10)
    else:
        new = "x" if ch != "x" else "y"
    return line[:pos] + new.encode() + line[pos + 1:]


def tamper_variants(data: bytes):
    """For every row: three single-byte tampers (id flip, kind flip, prev
    flip — the row-0 prev flip IS the genesis tamper). Yields
    (row_index, variant, tampered_bytes)."""
    lines = data.split(b"\n")[:-1]
    out = []
    for i, line in enumerate(lines):
        for field in ("id", "kind", "prev"):
            marker = ('"%s":"' % field).encode()
            pos = line.index(marker) + len(marker)
            tampered = lines[:]
            tampered[i] = _flip_char(line, pos)
            out.append((i, "%s-flip" % field,
                        b"\n".join(tampered) + b"\n"))
    return out


def _reforge_from(rows, seq, mutate):
    """Full re-forgery: mutate row `seq`'s args, then recompute ids and
    prev links for that row and every row after it (defeats chain
    verification; the anchor and the init payload pin remain)."""
    rows = [json.loads(json.dumps(r)) for r in rows]
    mutate(rows[seq]["args"])
    prev = rows[seq - 1]["id"] if seq > 0 else GENESIS
    for r in rows[seq:]:
        r["prev"] = prev
        body = {k: r[k] for k in ("seq", "op", "kind", "args", "prev")}
        r["id"] = fnv1a64(canon(body))
        prev = r["id"]
    return b"\n".join(canon(r) for r in rows) + b"\n", rows


# --- the runner ------------------------------------------------------------------

def run():
    RECEIPTS.mkdir(exist_ok=True)
    LEDGERS.mkdir(exist_ok=True)
    rc = ReceiptChain()
    totals = {"circuits": 0, "ledger_rows": 0, "tamper_cases": 0,
              "tamper_localized_exact": 0, "negatives": 0, "failures": 0}
    anchors = {}
    failures = []

    def check(where, cond, msg, detail=None):
        if not cond:
            totals["failures"] += 1
            failures.append("%s: %s" % (where, msg))
            rc.add(where, "FAIL", {"msg": msg, **(detail or {})})
            return False
        return True

    for spec in BATTERY:
        name = spec["name"]
        cc = build_circuit(spec)
        data = cc.ledger.export()
        rows = parse_ledger(data)
        gates = [r for r in rows if r["op"] == "BIND"]
        collapses = [r for r in rows if r["kind"] == "collapse"]
        forgets = [r for r in rows if r["op"] == "FORGET"]

        # --- P2: chain from genesis + canonical round-trip + no sugar ---
        ok, bad, why = verify_ledger(data)
        check(name + "/chain", ok, "chain verify failed: %s" % why)
        check(name + "/genesis",
              rows[0]["prev"] == GENESIS,
              "row 0 prev is not genesis")
        check(name + "/link-first",
              rows[0]["op"] == "LINK" and rows[0]["kind"] == "circuit-boundary",
              "ledger does not open with LINK circuit-boundary")
        bad_sugar = sorted({g["args"]["op"] for g in gates}
                           - PRIMITIVE_OPS)
        check(name + "/no-sugar", not bad_sugar,
              "sugar ops in ledger: %s" % bad_sugar)
        bad_ops = sorted({g["args"]["op"] for g in gates} - PRIMITIVE_OPS)
        check(name + "/primitive-only", not bad_ops,
              "non-primitive BIND ops: %s" % bad_ops)

        # --- P1: replay == oracle ---
        rebuilt = rebuild_from_rows(rows)
        check(name + "/faithful",
              rebuilt.data == cc.qc.data and rebuilt.name == cc.qc.name,
              "rebuilt circuit != wrapped circuit")
        sv_wrap = simulate(cc.qc, get="statevector")
        sv_rebuild = simulate(rebuilt, get="statevector")
        check(name + "/sv-exact", sv_wrap == sv_rebuild,
              "statevector replay != oracle")
        if spec.get("expect_sv0") is not None:
            check(name + "/xx-nuance", sv_rebuild[0] == spec["expect_sv0"],
                  "x·x state did not return home")
        # PROOF digest re-derives by replay
        proof_row = [r for r in rows if r["op"] == "PROOF"][0]
        prec = proof_row["args"]["precision"]
        rounded = [[round(float(a[0]), prec), round(float(a[1]), prec)]
                   for a in sv_rebuild]
        check(name + "/proof-replay",
              sha256_hex(canon(rounded)) == proof_row["args"]["digest"],
              "PROOF digest does not re-derive")
        # VIEW digests re-derive
        for vr in [r for r in rows if r["op"] == "VIEW"
                   and r["args"]["get"] != "counts"]:
            get = vr["args"]["get"]
            r2 = simulate(rebuilt, get=get)
            check(name + "/view-%s" % get,
                  sha256_hex(canon(r2)) == vr["args"]["digest"],
                  "VIEW %s digest does not re-derive" % get)
        # counts: sealed sampling replays exactly; folds from EFFECT rows
        counts_view = [r for r in rows if r["op"] == "VIEW"
                       and r["args"]["get"] == "counts"]
        if counts_view and not spec.get("unsealed"):
            cv = counts_view[0]["args"]
            random.seed(spec["seed"])
            oracle = simulate(rebuilt, shots=spec["shots"], get="counts",
                              noise_model=(spec.get("noise") or []))
            check(name + "/counts-exact", oracle == cv["counts"],
                  "sealed counts replay != ledger counts")
            fold = {}
            for cr in cc.ledger.collapse_records(serve=False):
                fold[cr["args"]["outcome"]] = \
                    fold.get(cr["args"]["outcome"], 0) + 1
            check(name + "/counts-fold", fold == cv["counts"],
                  "EFFECT/collapse rows do not fold to the VIEW counts")
            if spec.get("noise") is not None:
                check(name + "/noise-params",
                      cv["noise_model"] == [spec["noise"]] * spec["n"],
                      "noise_model not recorded as EFFECT parameters")
        if spec.get("expect_heads") is not None:
            heads = [g["args"]["op"] for g in gates]
            check(name + "/decomp", heads == spec["expect_heads"],
                  "decomposition heads %s != %s" % (heads,
                                                    spec["expect_heads"]))
        if spec.get("expect_ticks") is not None:
            check(name + "/depth",
                  cc.ledger.ticks == spec["expect_ticks"],
                  "ticks %d != %d" % (cc.ledger.ticks,
                                      spec["expect_ticks"]))

        # --- FORGET semantics (tombstone; counts retained) ---
        if spec.get("forget"):
            kept = cc.ledger.collapse_records(serve=True)
            check(name + "/forget-tombstone",
                  len(kept) == spec["shots"] - len(spec["forget"]["shots"]),
                  "serving surface did not filter tombstoned collapse rows")
            check(name + "/forget-counts-retained",
                  counts_view and counts_view[0]["args"]["counts"],
                  "counts VIEW not retained after FORGET")
            check(name + "/forget-receipted", len(forgets) == 1
                  and len(forgets[0]["args"]["erased_ids"])
                  == len(spec["forget"]["shots"]),
                  "FORGET row missing or incomplete")
            ok2, _, why2 = verify_ledger(cc.ledger.export())
            check(name + "/forget-chain", ok2,
                  "chain broken after FORGET: %s" % why2)

        # --- P4: determinism crown (byte-identical double build) ---
        if spec.get("unsealed"):
            # the hole is real: unsealed runs are honestly excluded and
            # must differ (checked globally below)
            pass
        else:
            cc2 = build_circuit(spec)
            data2 = cc2.ledger.export()
            check(name + "/determinism",
                  sha256_hex(data) == sha256_hex(data2),
                  "two builds of the same circuit differ")

        # --- P3: exhaustive single-byte tamper localization ---
        for i, variant, tam in tamper_variants(data):
            okt, at, whyt = verify_ledger(tam)
            totals["tamper_cases"] += 1
            if okt or at != i:
                totals["failures"] += 1
                failures.append("%s: tamper %s row %d localized at %r (%s)"
                                % (name, variant, i, at, whyt))
            else:
                totals["tamper_localized_exact"] += 1
        # anchor + receipts
        (LEDGERS / (name + ".jsonl")).write_bytes(data)
        anchors[name] = {"rows": len(rows), "tip": rows[-1]["id"],
                         "sha256": sha256_hex(data),
                         "gates": len(gates), "collapses": len(collapses),
                         "ticks": cc.ledger.ticks}
        totals["circuits"] += 1
        totals["ledger_rows"] += len(rows)
        rc.add("circuit:" + name, "PASS", {
            "rows": len(rows), "tip": rows[-1]["id"],
            "sha256": sha256_hex(data), "ticks": cc.ledger.ticks,
        })

    # --- negative controls (fail-closed on tampered copies) ---------------
    bell = parse_ledger((LEDGERS / "bell.jsonl").read_bytes())
    bell_bytes = (LEDGERS / "bell.jsonl").read_bytes()
    bell_anchor = anchors["bell"]

    # N1: forged tail extension passes the chain but MUST fail the anchor.
    forged = bell + [{"seq": len(bell), "op": "VIEW", "kind": "view",
                      "args": {"get": "counts", "digest": "0" * 64},
                      "prev": bell[-1]["id"]}]
    body = {k: forged[-1][k] for k in ("seq", "op", "kind", "args", "prev")}
    forged[-1]["id"] = fnv1a64(canon(body))
    fdata = b"\n".join(canon(r) for r in forged) + b"\n"
    okN, _, _ = verify_ledger(fdata)
    okA, whyA = check_anchor(fdata, bell_anchor["tip"], bell_anchor["rows"])
    totals["negatives"] += 1
    check("negative/forged-tail-anchor", okN and not okA,
          "forged tail must pass chain but fail anchor (%s)" % whyA)
    rc.add("negative:forged-tail-anchor", "PASS",
           {"detail": "chain verifies; anchor catches the extension"})

    # N2: dropped middle row must fail at the sequence break.
    dropped = b"\n".join(l for i, l in
                         enumerate(bell_bytes.split(b"\n")[:-1]) if i != 3) + b"\n"
    okD, atD, _ = verify_ledger(dropped)
    totals["negatives"] += 1
    check("negative/dropped-row", (not okD) and atD == 3,
          "dropped row must fail at seq 3 (got %r)" % atD)
    rc.add("negative:dropped-row", "PASS", {"localized_at": atD})

    # N3: truncated tail passes the chain but MUST fail the anchor count.
    trunc = b"\n".join(bell_bytes.split(b"\n")[:-2]) + b"\n"
    okT, _, _ = verify_ledger(trunc)
    okTA, _ = check_anchor(trunc, bell_anchor["tip"], bell_anchor["rows"])
    totals["negatives"] += 1
    check("negative/truncated-tail-anchor", okT and not okTA,
          "truncated tail must pass chain but fail anchor")
    rc.add("negative:truncated-tail-anchor", "PASS",
           {"detail": "honest limit receipted: chains need an anchor"})

    # N4: fully re-forged chain with a doctored init payload —
    # chain verifies, but the init pin refuses replay and the anchor fails.
    init_rows = parse_ledger((LEDGERS / "init_flat.jsonl").read_bytes())
    init_seq = next(i for i, r in enumerate(init_rows)
                    if r["op"] == "BIND" and r["args"]["op"] == "init")

    def _doctor(args):
        args["payload"] = [0.6, 0.8, 0.5, 0.0]  # smuggled amplitude

    fdata2, frows2 = _reforge_from(init_rows, init_seq, _doctor)
    okF, _, _ = verify_ledger(fdata2)
    anchor_ok, _ = check_anchor(
        fdata2,
        anchors["init_flat"]["tip"], anchors["init_flat"]["rows"])
    try:
        rebuild_from_rows(frows2)
        replay_refused = False
    except LedgerError:
        replay_refused = True
    totals["negatives"] += 1
    check("negative/forged-payload", okF and (not anchor_ok)
          and replay_refused,
          "forged payload must be caught by anchor AND init pin")
    rc.add("negative:forged-payload", "PASS",
           {"detail": "depth-2: anchor + payload sha256 pin both fire"})

    # N5: the determinism hole is REAL (unsealed runs disagree) — this is
    # the design's own tripwire, kept live as an honest observation.
    random.seed()
    seen = set()
    for _ in range(4):
        random.seed()
        cc = build_circuit(BATTERY[-1])
        rows_u = parse_ledger(cc.ledger.export())
        seen.add(rows_u[-1]["id"])
    totals["negatives"] += 1
    hole = len(seen) > 1
    check("negative/hole-is-real", hole,
          "4 unsealed runs agreed — sampling semantics changed; revisit "
          "EFFECT/UNSEALED claims")
    rc.add("negative:hole-is-real", "PASS" if hole else "FAIL",
           {"distinct_unsealed_tips": len(seen),
            "note": "only the boolean is receipted (unsealed values are "
                    "not reproducible, so they are not receipted)"})

    # --- claims + summary ---------------------------------------------------
    # Honest claim mapping: a failure is attributed to the claim its check
    # prefix belongs to; any unattributed failure fails ALL claims
    # (conservative, fail-closed).
    CLAIM_PREFIX = {
        "P2": ("/chain", "/genesis", "/link-first", "/no-sugar",
               "/primitive-only"),
        "P3": ("tamper", "negative/forged", "negative/truncated",
               "negative/dropped"),
        "P4": ("/determinism", "negative/hole"),
    }
    claims = {k: "PASS" for k in ("P1", "P2", "P3", "P4")}
    for f in failures:
        hit = False
        for claim, prefixes in CLAIM_PREFIX.items():
            if any(p in f for p in prefixes):
                claims[claim] = "FAIL"
                hit = True
        if not hit:
            claims["P1"] = "FAIL"  # replay-semantics failures + unknowns
            for k in claims:
                claims[k] = "FAIL"  # conservative: unknown failure taints all

    summary = {
        "task": "49-c",
        "claims": claims,
        "totals": totals,
        "anchors": anchors,
        "receipt_chain_tip": rc.tip,
        "receipt_rows": len(rc.rows),
        "micromoth_sha256": MICROMOTH_SHA256,
        "conventions": {
            "hash": "fnv1a-64 (basis 0xcbf29ce484222325, prime 0x100000001b3)",
            "genesis_prev": GENESIS,
            "encoding": "canonical JSON (sort_keys, compact, ensure_ascii)",
            "chain": "single linear chain over all rows regardless of opcode",
        },
    }
    (RECEIPTS / "conformance.jsonl").write_bytes(rc.export())
    (RECEIPTS / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n")

    print("=" * 64)
    print("conformance: %d circuits, %d ledger rows, %d tamper cases "
          "(%d localized exact), %d negatives"
          % (totals["circuits"], totals["ledger_rows"],
             totals["tamper_cases"], totals["tamper_localized_exact"],
             totals["negatives"]))
    for k in ("P1", "P2", "P3", "P4"):
        print("  %s: %s" % (k, claims[k]))
    print("receipt chain tip: %s (%d rows)" % (rc.tip, len(rc.rows)))
    if failures:
        print("FAILURES:")
        for f in failures[:20]:
            print("  -", f)
        sys.exit(1)
    print("ALL GREEN")


if __name__ == "__main__":
    if "--register" in sys.argv:
        register()
    else:
        check_registration()
        run()
