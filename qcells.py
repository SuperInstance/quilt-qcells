# -*- coding: utf-8 -*-
"""qcells.py — CELL-MAPPING implementation: quantum ops as quilt cells.

A modular plugin that wraps a micromoth QuantumCircuit and, as each
primitive op is appended, emits the corresponding cell row into an
fnv1a-64 hash-chain ledger. The ledger IS the circuit: it replays to a
byte-faithful QuantumCircuit that micromoth's own simulate() treats
identically to the wrapped original.

Design receipt being implemented:
  MicroMoth-quilt/docs/CELL-MAPPING.md (DESIGN, sealed 2026-09-28) —
  op inventory {init, m, x, h, rx, rz, cx, crx, swap}, cell algebra
  BIND / LINK / EFFECT / VIEW / TICK (+ adopted FORGET, PROOF),
  fnv1a-64 over the canonical cell encoding, genesis prev =
  0x0000000000000000 (fleet WAL convention).

CANON — the design leaves byte-level encoding open; each choice below is
the strictest honest reading we could defend, receipted inline:

  C1. Canonical encoding = canonical JSON: json.dumps(sort_keys=True,
      separators=(",",":"), ensure_ascii=True) as UTF-8 bytes. Chosen
      because CELL-MAPPING already writes cells as JSON objects
      ({kind, args}); canonical JSON is stable, portable and diffable.
  C2. Row = {seq, op, kind, args, prev}. id = fnv1a-64 over the
      canonical encoding of the row WITHOUT the id field. Exported
      JSONL lines are canon({**row, "id": id}): self-contained and
      independently recomputable by any verifier.
  C3. ONE linear chain over ALL rows regardless of opcode. CELL-MAPPING
      pins "every later gate's prev is the fnv1a-64 of the preceding
      gate cell" for the gate sub-chain, and its PROOF section pins
      "prev_hash linkage over EFFECT/TICK/WORLD rows". The only reading
      that satisfies both without forking the ledger is a single chain
      in append order. Genesis prev = "0000000000000000".
  C4. fnv1a-64 = standard FNV-1a 64-bit (offset basis 0xcbf29ce484222325,
      prime 0x100000001b3), lowercase 16-hex-char rendering.
  C5. Opcode mapping (per CELL-MAPPING "The mapping"):
        LINK   — one circuit-boundary cell at open: (circuit, simulator
                 pin, shots plan). The simulator pin is the sha256 of the
                 vendored micromoth.py (AUDIT manifest pattern), because
                 micromoth.py exposes no __version__ attribute.
        BIND   — every gate application: {kind:"gate", args:{op, qubits,
                 theta?}}. init is a BIND whose payload is carried in the
                 row AND pinned by sha256 (manifest pattern); payloads are
                 never inlined into VIEW rows.
        EFFECT — two kinds. (a) "readout": the ('m', q, b) primitive.
                 Honest split, receipted: micromoth's 'm' does NOT
                 collapse anything — it records the readout wiring — but
                 it IS an event ("something happened"), so EFFECT, not
                 BIND, and it never mutates gate cells. (b) "collapse":
                 one cell per shot outcome {shot, outcome, seed}, minted
                 only at sampling. seed=null rows are EFFECT/UNSEALED
                 (the determinism hole; only seeded replays may claim
                 replayability).
        VIEW   — {get, digest, shots?, seed?, counts?}: the ledger
                 records which view was taken; statevector and
                 probabilities views carry a digest only (never inlined).
        TICK   — circuit moments: the gate chain is partitioned into
                 qubit-disjoint layers (greedy, append order); a TICK
                 closes each layer; depth = number of TICKs. Per the
                 design's wording ("partition the GATE chain"), layering
                 tracks BIND gate rows only — 'm' readout rows are
                 records, not gates. TICK is monotonic: rows append even
                 when the state returns home (x·x nuance).
        PROOF  — statevector witness at the current TICK: amplitude pairs
                 [re, im] rounded to a declared precision, sha256-pinned
                 (digest only, never inlined). Verify by replay.
        FORGET — STRICTEST-HONEST-READING choice, receipted: FORGET is a
                 TOMBSTONE APPEND, not a physical excision. Erasing rows
                 from a prev-chain breaks every downstream link and
                 destroys the tamper-evidence the mapping exists for — a
                 ledger that deletes its own history lies about that
                 deletion. So: counts are retained (VIEW row), individual
                 collapse cells are tombstoned by id (FORGET row naming
                 the erased ids), and the serving surface
                 (collapse_records) filters tombstoned shots. The chain
                 itself never changes. The FORGET is itself receipted.
  C6. Seed plumbing for sealed sampling: random.seed(seed) on the global
      RNG before calling simulate() — exactly the mechanism CELL-MAPPING's
      "smallest first build" prescribes (seeded_counts precedent);
      micromoth.py itself is NOT modified.

Honest limits (also in README): tail truncation and well-formed tail
extension are NOT detectable by the chain alone — hash chains need an
out-of-band anchor; publish ledger.tip() + row count (conformance pins
them in receipts/summary.json and check_anchor() enforces them).
initialize() is refused once any gate exists (it would clear the program
out from under the chain). measure_all() and circuit __add__ are sugar/
future-work and are deliberately not wrapped.
"""

from __future__ import annotations

import hashlib
import json
import random

from micromoth import QuantumCircuit, simulate

# --- canon (C3/C4) -----------------------------------------------------------

GENESIS = "0000000000000000"          # 0x0000000000000000, fleet WAL convention
FNV_OFFSET_BASIS = 0xCBF29CE484222325
FNV_PRIME = 0x100000001B3
_M64 = (1 << 64) - 1

OPCODES = ("BIND", "LINK", "EFFECT", "VIEW", "TICK", "PROOF", "FORGET")

# The nine primitives simulate() dispatches (CELL-MAPPING op inventory).
PRIMITIVE_OPS = {"init", "m", "x", "h", "rx", "rz", "cx", "crx", "swap"}
# Sugar that must NEVER appear in a ledger (decomposes at append time).
SUGAR_OPS = {"y", "z", "ry", "t"}


class LedgerError(Exception):
    """Raised on any attempt to make the ledger lie. Fail-closed."""


def fnv1a64(data: bytes) -> str:
    """FNV-1a 64-bit (C4)."""
    h = FNV_OFFSET_BASIS
    for b in data:
        h ^= b
        h = (h * FNV_PRIME) & _M64
    return "%016x" % h


def canon(obj) -> bytes:
    """Canonical JSON encoding (C1)."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True).encode("utf-8")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def row_id(row: dict) -> str:
    """C2: id = fnv1a-64 over the canonical row without the id field."""
    body = {k: row[k] for k in ("seq", "op", "kind", "args", "prev")}
    return fnv1a64(canon(body))


# --- the ledger ---------------------------------------------------------------

class CellLedger:
    """Append-only cell ledger with an fnv1a-64 chain from genesis."""

    def __init__(self, num_qubits, num_clbits=0, name="", shots_plan=None,
                 simulator_sha256=None):
        self.num_qubits = num_qubits
        self.num_clbits = num_clbits
        self.rows = []                # rows WITHOUT id (id is derived, C2)
        self._tip = GENESIS
        self.sealed = False
        # TICK layering state: the open layer's qubit set (empty = closed).
        self._open_qubits = set()
        self._layer_size = 0
        self._moment = 0
        self.ticks = 0
        self._forgotten = set()       # collapse row ids tombstoned by FORGET
        # LINK: one explicit LINK cell per circuit boundary (C5).
        self._append("LINK", "circuit-boundary", {
            "name": name,
            "num_qubits": num_qubits,
            "num_clbits": num_clbits,
            "shots_plan": shots_plan,
            "simulator": {"file": "micromoth.py", "sha256": simulator_sha256},
        })

    # -- chain core --

    def _append(self, op, kind, args):
        if op == "BIND" and self.sealed:
            raise LedgerError(
                "ledger is sealed: gate appends after seal are refused "
                "(fail-closed; views/events remain appendable)")
        row = {"seq": len(self.rows), "op": op, "kind": kind,
               "args": args, "prev": self._tip}
        self.rows.append(row)
        self._tip = row_id(row)
        return row

    def tip(self) -> str:
        """Current chain tip (publish as the out-of-band anchor)."""
        return self._tip

    # -- op emissions (C5) --

    def bind_gate(self, gate):
        """Emit the cell row for one primitive tuple from qc.data."""
        head = gate[0]
        if head in SUGAR_OPS:
            raise LedgerError(
                "sugar op %r reached the ledger; sugar decomposes at "
                "append time and a ledger never contains it" % (head,))
        if head == "init":
            payload = gate[1]
            self._layer_touch(range(self.num_qubits))  # init touches all
            self._append("BIND", "gate", {
                "op": "init",
                "payload": payload,
                "payload_sha256": sha256_hex(canon(payload)),  # manifest pin
            })
        elif head == "m":
            # micromoth's 'm' does not collapse; it is an event (readout
            # wiring declared), so EFFECT — and never a gate-cell mutation.
            self._append("EFFECT", "readout",
                         {"qubit": gate[1], "clbit": gate[2]})
        elif head in ("x", "h"):
            self._layer_touch([gate[1]])
            self._append("BIND", "gate", {"op": head, "qubits": [gate[1]]})
        elif head in ("rx", "rz"):
            self._layer_touch([gate[2]])
            self._append("BIND", "gate",
                         {"op": head, "theta": gate[1], "qubits": [gate[2]]})
        elif head in ("cx", "swap"):
            self._layer_touch([gate[1], gate[2]])
            self._append("BIND", "gate",
                         {"op": head, "qubits": [gate[1], gate[2]]})
        elif head == "crx":
            self._layer_touch([gate[2], gate[3]])
            self._append("BIND", "gate",
                         {"op": head, "theta": gate[1],
                          "qubits": [gate[2], gate[3]]})
        else:
            raise LedgerError(
                "op %r is not in the CELL-MAPPING op inventory %s"
                % (head, sorted(PRIMITIVE_OPS)))

    def _layer_touch(self, qubits):
        """Greedy qubit-disjoint layering; a conflict closes the open
        layer with a TICK cell (TICK monotonic: layers only advance)."""
        qubits = set(qubits)
        if not self._open_qubits:
            self._open_qubits = qubits
            self._layer_size = 1
        elif qubits & self._open_qubits:
            self._append("TICK", "moment",
                         {"moment": self._moment,
                          "closed_size": self._layer_size})
            self.ticks += 1
            self._moment += 1
            self._open_qubits = qubits
            self._layer_size = 1
        else:
            self._open_qubits |= qubits
            self._layer_size += 1

    def seal(self):
        """Close the open layer with a final TICK, then seal the program.
        Depth = number of TICKs."""
        if self.sealed:
            raise LedgerError("ledger already sealed")
        if self._open_qubits:
            self._append("TICK", "moment",
                         {"moment": self._moment,
                          "closed_size": self._layer_size})
            self.ticks += 1
            self._open_qubits = set()
            self._layer_size = 0
        self.sealed = True

    # -- events (legal before or after seal; never mutate gate cells) --

    def effect_collapse(self, shot, outcome, seed):
        """One shot outcome. seed=None mints EFFECT/UNSEALED (seed: null)
        per the design's honest limit — unsealed rows carry no
        replayability claim."""
        self._append("EFFECT", "collapse", {
            "shot": shot, "outcome": outcome, "seed": seed,
            "status": "SEALED" if seed is not None else "UNSEALED",
        })

    def view(self, get, digest, extra=None):
        """A VIEW row: which view was taken; re-derivable by replay."""
        args = {"get": get, "digest": digest}
        if extra:
            args.update(extra)
        self._append("VIEW", "view", args)

    def proof_row(self, precision, digest):
        """PROOF: statevector witness at the current TICK, sha256-pinned."""
        self._append("PROOF", "statevector-witness", {
            "tick": self.ticks, "precision": precision,
            "num_qubits": self.num_qubits, "digest": digest,
        })

    def forget(self, shots="all", reason=""):
        """TOMBSTONE semantics (C5/FORGET): the named collapse rows stay
        in the chain (the chain is never edited); a FORGET row receipts
        the erasure; the serving surface filters them."""
        pending = [r for r in self.rows
                   if r["op"] == "EFFECT" and r["kind"] == "collapse"
                   and row_id(r) not in self._forgotten]
        if shots != "all":
            want = set(shots)
            pending = [r for r in pending if r["args"]["shot"] in want]
        if not pending:
            raise LedgerError("forget: nothing to forget (refusing an "
                              "empty erasure receipt)")
        ids = [row_id(r) for r in pending]
        nums = sorted(r["args"]["shot"] for r in pending)
        self._forgotten.update(ids)
        self._append("FORGET", "forget", {
            "erased_ids": ids, "shots": nums, "reason": reason,
        })

    def collapse_records(self, serve=True):
        """Serving surface: collapse rows, with tombstoned ones filtered
        out when serve=True (counts are retained; the individual shot
        records are FORGET-table)."""
        out = []
        for r in self.rows:
            if r["op"] != "EFFECT" or r["kind"] != "collapse":
                continue
            if serve and row_id(r) in self._forgotten:
                continue
            out.append(r)
        return out

    # -- serialization --

    def export(self) -> bytes:
        """Canonical JSONL: one canon({**row, "id": id}) per line (C2)."""
        lines = []
        for row in self.rows:
            obj = {"seq": row["seq"], "op": row["op"], "kind": row["kind"],
                   "args": row["args"], "prev": row["prev"],
                   "id": row_id(row)}
            lines.append(canon(obj))
        return b"\n".join(lines) + (b"\n" if lines else b"")


# --- verification (works on exported bytes, not live objects) ----------------

def parse_ledger(data: bytes):
    """Parse exported JSONL into row dicts. Raises LedgerError on a
    non-canonical or malformed line (fail-closed)."""
    rows = []
    if data and not data.endswith(b"\n"):
        raise LedgerError("ledger does not end with a newline (truncated)")
    for i, line in enumerate(data.splitlines()):
        try:
            obj = json.loads(line.decode("utf-8"))
        except Exception as exc:
            raise LedgerError("row %d does not parse: %s" % (i, exc))
        if canon(obj) != line:
            raise LedgerError("row %d is not in canonical form" % i)
        rows.append(obj)
    return rows


def verify_ledger(data: bytes):
    """Recompute the fnv1a-64 chain from genesis over exported bytes.

    Fail-closed: returns (False, seq, reason) on the FIRST violated row —
    single-byte tamper of a row's content, id, or prev localizes to
    exactly that row. Returns (True, None, summary) when the whole chain
    verifies.
    """
    if not data:
        return False, None, "empty ledger (no LINK boundary)"
    if not data.endswith(b"\n"):
        return False, None, "ledger does not end with a newline (truncated)"
    prev = GENESIS
    n = 0
    for i, line in enumerate(data.splitlines()):
        try:
            obj = json.loads(line.decode("utf-8"))
        except Exception as exc:
            return False, i, "row %d does not parse: %s" % (i, exc)
        if canon(obj) != line:
            return False, i, "row %d is not in canonical form" % i
        for k in ("seq", "op", "kind", "args", "prev", "id"):
            if k not in obj:
                return False, i, "row %d missing field %r" % (i, k)
        if obj["seq"] != i:
            return False, i, ("row %d carries seq %r (sequence break)"
                              % (i, obj["seq"]))
        if obj["op"] not in OPCODES:
            return False, i, "row %d has unknown opcode %r" % (i, obj["op"])
        body = {k: obj[k] for k in ("seq", "op", "kind", "args", "prev")}
        if fnv1a64(canon(body)) != obj["id"]:
            return False, i, ("row %d id mismatch (content tampered or id "
                              "forged)" % i)
        if obj["prev"] != prev:
            return False, i, ("row %d prev %r != expected %r (chain break)"
                              % (i, obj["prev"], prev))
        prev = obj["id"]
        n += 1
    return True, None, "%d rows verified from genesis %s" % (n, GENESIS)


def check_anchor(data: bytes, tip: str, row_count: int):
    """Out-of-band anchor check. Honest limit: a hash chain alone cannot
    detect tail truncation or a well-formed tail extension — the published
    (tip, row_count) pair is the anchor; this enforces it."""
    ok, bad, why = verify_ledger(data)
    if not ok:
        return False, "anchor: underlying chain invalid at %r: %s" % (bad, why)
    rows = parse_ledger(data)
    if len(rows) != row_count:
        return False, ("anchor: row count %d != anchored %d (tail added or "
                       "removed)" % (len(rows), row_count))
    if rows[-1]["id"] != tip:
        return False, ("anchor: tip %r != anchored %r"
                       % (rows[-1]["id"], tip))
    return True, "anchor holds (%d rows, tip %s)" % (row_count, tip)


# --- replay: the ledger is the circuit ---------------------------------------

def rebuild_from_rows(rows):
    """Rebuild a QuantumCircuit from ledger rows ONLY.

    BIND/gate rows re-emit their primitive; EFFECT/readout rows re-issue
    measure(); LINK supplies (n, m, name); TICK/VIEW/PROOF/FORGET and
    EFFECT/collapse rows are structural or event records and extend no
    program (CELL-MAPPING: measurement events never mutate gate cells;
    views are pure). init payloads are verified against their sha256 pin
    before use — a re-forged chain with a doctored payload still refuses
    to replay (depth-2 defense).
    """
    if not rows:
        raise LedgerError("cannot rebuild from an empty ledger")
    b0 = rows[0]
    if b0.get("op") != "LINK" or b0.get("kind") != "circuit-boundary":
        raise LedgerError("ledger must open with a LINK circuit-boundary row")
    qc = QuantumCircuit(b0["args"]["num_qubits"], b0["args"]["num_clbits"])
    qc.name = b0["args"].get("name") or ""
    for row in rows[1:]:
        op, kind, args = row["op"], row["kind"], row["args"]
        if op == "BIND" and kind == "gate":
            head = args["op"]
            if head == "init":
                payload = args["payload"]
                if sha256_hex(canon(payload)) != args["payload_sha256"]:
                    raise LedgerError(
                        "init payload sha256 mismatch at seq %d — refusing "
                        "to replay doctored state" % row["seq"])
                qc.initialize(payload)
            elif head in ("x", "h"):
                getattr(qc, head)(args["qubits"][0])
            elif head in ("rx", "rz"):
                getattr(qc, head)(args["theta"], args["qubits"][0])
            elif head in ("cx", "swap"):
                getattr(qc, head)(args["qubits"][0], args["qubits"][1])
            elif head == "crx":
                qc.crx(args["theta"], args["qubits"][0], args["qubits"][1])
            else:
                raise LedgerError("rebuild: unknown gate op %r" % head)
        elif op == "EFFECT" and kind == "readout":
            qc.measure(args["qubit"], args["clbit"])
    return qc


# --- the wrapper plugin --------------------------------------------------------

class CellCircuit:
    """Wrap a micromoth QuantumCircuit; every primitive op appended to the
    wrapped circuit emits its cell row. Emission is sync-based: rows are
    derived from the wrapped circuit's actual data tuples, so the ledger
    is faithful to the circuit by construction."""

    def __init__(self, num_qubits, num_clbits=0, name="", shots_plan=None,
                 simulator_sha256=None):
        self.qc = QuantumCircuit(num_qubits, num_clbits)
        self.qc.name = name
        self.ledger = CellLedger(num_qubits, num_clbits, name=name,
                                 shots_plan=shots_plan,
                                 simulator_sha256=simulator_sha256)
        self._pos = 0  # how many tuples of qc.data the ledger has absorbed

    def _sync(self):
        while self._pos < len(self.qc.data):
            self.ledger.bind_gate(self.qc.data[self._pos])
            self._pos += 1

    # -- program ops (forward, then emit rows for what actually landed) --

    def initialize(self, k):
        if self._pos != 0:
            raise LedgerError(
                "initialize() clears qc.data; a ledger that forgets gates "
                "is a broken chain — initialize must be the first op "
                "(fail-closed)")
        self.qc.initialize(k)
        self._sync()

    def x(self, q):
        self.qc.x(q); self._sync()

    def h(self, q):
        self.qc.h(q); self._sync()

    def rx(self, theta, q):
        self.qc.rx(theta, q); self._sync()

    def rz(self, theta, q):
        self.qc.rz(theta, q); self._sync()

    def cx(self, s, t):
        self.qc.cx(s, t); self._sync()

    def crx(self, theta, s, t):
        self.qc.crx(theta, s, t); self._sync()

    def swap(self, s, t):
        self.qc.swap(s, t); self._sync()

    def measure(self, q, b):
        self.qc.measure(q, b); self._sync()

    # -- sugar: forwarded; _sync emits one BIND per decomposed primitive --

    def ry(self, theta, q):
        self.qc.ry(theta, q); self._sync()

    def z(self, q):
        self.qc.z(q); self._sync()

    def t(self, q):
        self.qc.t(q); self._sync()

    def y(self, q):
        self.qc.y(q); self._sync()

    # measure_all / __add__ deliberately not wrapped (honest limits).

    # -- seal, views, sampling, witnesses --

    def seal(self):
        self._sync()
        self.ledger.seal()

    def view(self, get="statevector"):
        """A VIEW of the circuit (simulate get=...); digest-only receipt
        for non-counts views (amplitudes are never inlined)."""
        r = simulate(self.qc, get=get)
        self.ledger.view(get, sha256_hex(canon(r)))
        return r

    def sample(self, shots, seed=None, noise_model=None):
        """Sealed shot sampling: the wrapper plumbs the seed through the
        global RNG (C6), mints one EFFECT/collapse cell per shot, and a
        counts VIEW row. seed=None minting EFFECT/UNSEALED rows that
        carry no replayability claim."""
        if seed is not None:
            random.seed(seed)
        mem = simulate(self.qc, shots=shots, get="memory",
                       noise_model=(noise_model if noise_model else []))
        for i, outcome in enumerate(mem):
            self.ledger.effect_collapse(i, outcome, seed)
        counts = {}
        for out in mem:
            counts[out] = counts.get(out, 0) + 1
        nm_list = None
        if noise_model:
            nm_list = ([noise_model] * self.qc.num_qubits
                       if isinstance(noise_model, float)
                       else list(noise_model))
        self.ledger.view("counts", sha256_hex(canon(counts)), {
            "shots": shots, "seed": seed, "noise_model": nm_list,
            "counts": counts,
        })
        return counts

    def proof(self, precision=12):
        """PROOF: statevector witness at the current TICK — amplitude
        pairs rounded to `precision` decimals, sha256-pinned (digest
        only). Verify by replay, not by trust."""
        sv = simulate(self.qc, get="statevector")
        rounded = [[round(float(a[0]), precision),
                    round(float(a[1]), precision)] for a in sv]
        digest = sha256_hex(canon(rounded))
        self.ledger.proof_row(precision, digest)
        return digest

    def forget(self, shots="all", reason=""):
        self.ledger.forget(shots=shots, reason=reason)

    def rebuild(self):
        """Rebuild the circuit from this ledger's rows."""
        return rebuild_from_rows(
            [{"seq": r["seq"], "op": r["op"], "kind": r["kind"],
              "args": r["args"], "prev": r["prev"], "id": row_id(r)}
             for r in self.ledger.rows])
