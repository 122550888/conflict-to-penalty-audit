"""Generate matched fixed-stream controls from locally computed baselines."""
from __future__ import annotations

import copy
import hashlib
import itertools
import json
import math
import shutil
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / "controls" / "source"
INPUTS = HERE / "inputs"
BASE = HERE.parent / "controls" / "inputs" / "baseline_runs"
OUT = HERE / "results"
for d in (INPUTS, OUT):
    d.mkdir(parents=True, exist_ok=True)

MODULES = ("exact_evaluator.py", "certified_backend.py", "experiment_engine.py")
sys.path.insert(0, str(SOURCE))
from exact_evaluator import assess, stable_hash, verify_assessment  # noqa: E402
from certified_backend import verify_conflict  # noqa: E402
from experiment_engine import Engine  # noqa: E402

STREAMS = {
    "correct_first": [("capX", "reference"), ("capY", "initial"),
                      ("capX", "reference"), ("capY", "reference")],
    "wrong_first": [("capX", "initial"), ("capY", "initial"),
                    ("capX", "reference"), ("capY", "reference")],
}


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def dump(path: Path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def norm(obj):
    if isinstance(obj, dict):
        return {str(k): norm(v) for k, v in obj.items()}
    if isinstance(obj, (tuple, list)):
        return [norm(v) for v in obj]
    return obj


class FixedStream:
    def __init__(self, fixture, stream):
        self.fixture, self.stream = fixture, stream

    def generate(self, visible, meta):
        block, source = STREAMS[self.stream][(meta["attempt"] - 1) % 4]
        return {"action": {"block": block, "rows": copy.deepcopy(self.fixture[source]["blocks"][block])},
                "meta": {"scripted": True, "source": source, "stream": self.stream},
                "usage": {"prompt_tokens": 0, "completion_tokens": 0}}


class NAPEngine(Engine):
    """Width-three search; charge path nodes, never select by writer identity."""
    def __init__(self, task, budget, backend, run_key, target_rule="hash", exclude_root=False):
        super().__init__(task, "C", budget=budget, backend=backend)
        if target_rule not in ("hash", "nearest", "oldest"):
            raise ValueError(f"Unknown writer-blind target rule: {target_rule}")
        self.target_rule = target_rule
        self.exclude_root = exclude_root
        self.mode = "D_NAP" if target_rule == "hash" else f"D_NAP_{target_rule}"
        self.run_key = run_key

    def update(self, child):
        r = child.diagnosis
        members, writer_ids = [], set()
        certified = (r.get("status") == "infeasible"
                     and bool(r.get("row_minimal_verified"))
                     and bool(r.get("conflict_infeasible_certified"))
                     and verify_conflict(child.model, r))
        if r.get("status") == "infeasible":
            for item in r.get("iis", []):
                producer = child.provenance.get(item.get("block"))
                if producer is not None:
                    writer_ids.add(producer)
                members.append({"row": item.get("name"), "block": item.get("block"),
                                "producer": producer,
                                "producer_kind": "initial" if producer is None else
                                "current" if producer == child.id else "proper_ancestor"})

        # Match LW-U's trigger and per-event mass/count, but select targets by
        # a frozen hash of state and node ID, not by block/writer identity.
        m = len(writer_ids) if certified else 0
        path_ids, cursor = [], child.id
        while cursor is not None:
            path_ids.append(cursor)
            cursor = self.nodes[cursor].parent
        target_pool = [nid for nid in path_ids if not self.exclude_root or nid != 0]
        if m > len(target_pool):
            raise AssertionError("Cannot match LW-U target count on this path")
        if self.target_rule == "hash":
            ranked = sorted(target_pool, key=lambda nid: stable_hash({
                "rule": "NAP-v1", "run_key": self.run_key,
                "state_hash": stable_hash(child.model), "node_id": nid}))
            targets = ranked[:m]
        elif self.target_rule == "nearest":
            targets = target_pool[:m]
        else:  # oldest path nodes, ordered from root toward the current child
            targets = list(reversed(target_pool))[:m]
        amount = 1.0 / m if m else 0.0
        penalties = {nid: amount for nid in targets}
        reward = 1.0 if r.get("status") == "feasible" else 0.0
        nid, updates = child.id, []
        while nid is not None:
            n = self.nodes[nid]
            before = {"N": n.visits, "W": n.value, "Q": n.q}
            n.visits += 1
            n.rewards += reward
            n.penalties += penalties.get(nid, 0.0)
            n.value += reward - penalties.get(nid, 0.0)
            updates.append({"node_id": nid, "before": before, "reward": reward,
                            "penalty": penalties.get(nid, 0.0),
                            "after": {"N": n.visits, "W": n.value, "Q": n.q}})
            nid = n.parent
        return {"conflict_certified": certified, "trigger": bool(m),
                "matching_writer_count_only": m,
                "writer_ids_for_matching_count": sorted(writer_ids),
                "members": members, "allocation_rule": {
                    "hash": "state-hash-ranked path nodes; writer-blind targets",
                    "nearest": "nearest path nodes; writer-blind targets",
                    "oldest": "oldest ancestor path nodes; writer-blind targets",
                }[self.target_rule] + ("; root excluded" if self.exclude_root else ""),
                "penalty_targets": targets, "penalty_total": sum(penalties.values()),
                "penalties": penalties, "updates": updates}


def read_baseline():
    files = sorted(p for p in BASE.glob("*.json")
                   if p.stem.endswith(("_A", "_B", "_C")))
    records = [load(p) for p in files]
    if len(records) != 144:
        raise AssertionError(f"Expected 144 baseline runs; found {len(records)}")
    return records


def reconstruct(records):
    fixtures = {}
    diagnostics = {}
    for rec in records:
        fid, order = rec["fixture_id"], rec["order"]
        search = rec["search"]
        initial = search["nodes"]["0"]["model"]
        f = fixtures.setdefault(fid, {"id": fid, "topology": rec["topology"],
                                      "initial": copy.deepcopy(initial), "reference": None})
        if stable_hash(f["initial"]) != stable_hash(initial):
            raise AssertionError(f"Initial model differs across saved runs: {fid}")
        ref_blocks = {}
        for event in search["events"]:
            meta = event.get("response_meta", {})
            if meta.get("source") == "reference":
                ref_blocks[event["action"]["block"]] = event["action"]["rows"]
        if ref_blocks:
            if f["reference"] is None:
                f["reference"] = copy.deepcopy(initial)
            for block, rows in ref_blocks.items():
                f["reference"]["blocks"][block] = copy.deepcopy(rows)
        for node in search["nodes"].values():
            key = (fid, order, stable_hash(node["model"]))
            diag = node["diagnosis"]
            prior = diagnostics.get(key)
            if prior is not None and stable_hash(prior) != stable_hash(diag):
                raise AssertionError(f"Conflicting cached diagnosis for {fid}/{order}")
            diagnostics[key] = diag
    for fid, f in fixtures.items():
        if f["reference"] is None or set(f["reference"]["blocks"]) != set(f["initial"]["blocks"]):
            raise AssertionError(f"Could not recover complete reference blocks for {fid}")
    dump(INPUTS / "reconstructed_fixtures.json", list(fixtures.values()))
    dump(INPUTS / "diagnostic_cache.json", [
        {"fixture_id": k[0], "order": k[1], "model_hash": k[2], "diagnosis": v}
        for k, v in diagnostics.items()])
    return fixtures, diagnostics


def task_for(fixture):
    return {"description": "Synthetic fixed-stream fixture",
            "block_descriptions": {b: "Fixture-defined block" for b in fixture["initial"]["blocks"]},
            "initial": copy.deepcopy(fixture["initial"])}


def backend_for(diagnostics, fid, order):
    def backend(model):
        key = (fid, order, stable_hash(model))
        if key not in diagnostics:
            raise KeyError(f"No preserved certificate for generated state {key}")
        return copy.deepcopy(diagnostics[key])
    return backend


def compare_replay(new, old, label):
    s, o = new, old["search"]
    if (s["attempts"], s["stop_reason"], stable_hash(s["selected_output"])) != (
            o["attempts"], o["stop_reason"], stable_hash(o["selected_output"])):
        raise AssertionError(f"Baseline endpoint mismatch: {label}")
    fields = ("action", "selected_node", "depth", "credit", "selection_snapshots",
              "candidate_hash", "stored_block_changed")
    if len(s["events"]) != len(o["events"]):
        raise AssertionError(f"Event count mismatch: {label}")
    for i, (a, b) in enumerate(zip(s["events"], o["events"])):
        for field in fields:
            if stable_hash(norm(a.get(field))) != stable_hash(norm(b.get(field))):
                raise AssertionError(f"Baseline event mismatch {label}, event {i}, field {field}")


def main():
    records = read_baseline()
    fixtures, diagnostics = reconstruct(records)
    record_map = {(r["fixture_id"], r["stream"], r["order"], r["mode"]): r for r in records}

    # Re-run A/B/C using locally generated certificates.
    for key, old in record_map.items():
        fid, stream, order, mode = key
        engine = Engine(task_for(fixtures[fid]), mode, budget=12,
                        backend=backend_for(diagnostics, fid, order))
        result = engine.run(FixedStream(fixtures[fid], stream))
        compare_replay(result, old, "/".join(key))
    if len(record_map) != 144:
        raise AssertionError("Baseline key count mismatch")

    # Add matched NAP arm: 48 paired fixture/stream/deletion-order settings.
    nap_records = []
    for fid, stream, order in itertools.product(sorted(fixtures), STREAMS, ("forward", "reverse")):
        key = (fid, stream, order)
        engine = NAPEngine(task_for(fixtures[fid]), budget=12,
                           backend=backend_for(diagnostics, fid, order), run_key="|".join(key))
        result = engine.run(FixedStream(fixtures[fid], stream))
        run = {"fixture_id": fid, "topology": fixtures[fid]["topology"], "stream": stream,
               "order": order, "mode": "D_NAP", "search": result}
        # Assess the frozen output against the recovered reference model.
        selected = result["selected_output"]
        if selected is None:
            assessment = {"status": "no_return"}
        else:
            model = selected["model"]
            assessment = assess(model, fixtures[fid]["reference"], seconds=5, max_nodes=256, max_pivots=5000)
            if assessment["status"] not in ("accepted", "rejected") or not verify_assessment(
                    model, fixtures[fid]["reference"], assessment):
                raise AssertionError(f"Frozen-return assessment unresolved/invalid: {key}")
        run["frozen_assessment"] = assessment
        nap_records.append(run)
        dump(OUT / ("_".join(key) + "_D_NAP.json"), run)

    # Check penalty mass and number of target nodes on shared state/action prefixes.
    matched = 0
    pair_summaries = []
    for d in nap_records:
        key = (d["fixture_id"], d["stream"], d["order"])
        c = record_map[key + ("C",)]["search"]
        ds = d["search"]
        c_events, d_events = c["events"], ds["events"]
        common = 0
        for ce, de in zip(c_events, d_events):
            c_parent = c["nodes"][str(ce["selected_node"])]
            d_parent = ds["nodes"][str(de["selected_node"])]
            sig_c = (ce.get("model_hash"), stable_hash(c_parent.get("provenance")),
                     stable_hash(ce.get("action")), ce.get("response_meta", {}).get("source"))
            sig_d = (de.get("model_hash"), stable_hash(d_parent.get("provenance")),
                     stable_hash(de.get("action")), de.get("response_meta", {}).get("source"))
            if sig_c != sig_d:
                break
            common += 1
            cp, dp = ce["credit"], de["credit"]
            if cp["penalty_total"] > 0 or dp["penalty_total"] > 0:
                if not math.isclose(float(cp["penalty_total"]), float(dp["penalty_total"]), abs_tol=1e-12):
                    raise AssertionError(f"Matched-state penalty total differs: {key}, step {common}")
                if len(cp["penalties"]) != len(dp["penalties"]):
                    raise AssertionError(f"Matched-state penalized-node count differs: {key}, step {common}")
                matched += 1
        pair_summaries.append({"fixture_id": key[0], "topology": d["topology"], "stream": key[1],
                               "order": key[2], "common_prefix_steps_C_vs_NAP": common,
                               "C_attempts": c["attempts"], "NAP_attempts": ds["attempts"],
                               "C_penalty_events": sum(e["credit"]["penalty_total"] > 0 for e in c_events),
                               "NAP_penalty_events": sum(e["credit"]["penalty_total"] > 0 for e in d_events),
                               "C_penalty_mass": sum(float(e["credit"]["penalty_total"]) for e in c_events),
                               "NAP_penalty_mass": sum(float(e["credit"]["penalty_total"]) for e in d_events),
                               "NAP_frozen_status": d["frozen_assessment"]["status"]})

    groups = defaultdict(lambda: defaultdict(lambda: {"n": 0, "accepted": 0, "rejected": 0, "no_return": 0}))
    for old in records:
        fid, mode, topology = old["fixture_id"], old["mode"], old["topology"]
        status = old["analysis"]["metrics"]["R_status"]
        q = groups[topology][mode]
        q["n"] += 1
        q["accepted" if status == "accepted" else "rejected" if status == "rejected" else "no_return"] += 1
    for d in nap_records:
        q = groups[d["topology"]]["D_NAP"]
        q["n"] += 1
        st = d["frozen_assessment"]["status"]
        q["accepted" if st == "accepted" else "rejected" if st == "rejected" else "no_return"] += 1

    summary = {
        "study_label": "synthetic replication with 144 locally generated baselines; NAP is a new post-hoc control",
        "provider_requests": 0,
        "source_hashes": {name: sha(SOURCE / name) for name in MODULES},
        "reconstructed_fixture_count": len(fixtures),
        "baseline_runs_replayed_and_event_checked": len(records),
        "baseline_replay_status": "passed",
        "new_NAP_runs": len(nap_records),
        "matched_C_NAP_penalty_events_checked_on_shared_states": matched,
        "acceptance_by_template_and_mode": groups,
        "pair_details": pair_summaries,
        "NAP_rule": "On certified infeasible states with at least one eligible writer, match LW-U's unit total and eligible-writer count; distribute equally over that many path nodes ranked by stable hash(state,node), without using writer identity to select targets.",
        "limits": ["synthetic study regenerated from the template equations",
                   "NAP was specified after observing the saved baseline; treat as exploratory post-hoc control",
                   "NAP trigger/count still uses the number of eligible writers for matching; target identity is writer-blind",
                   "not evidence about LLM behavior, independent semantic labeling, or cross-system generalization"]
    }
    dump(OUT / "summary.json", summary)
    dump(OUT / "C_NAP_pairs.json", pair_summaries)
    print(json.dumps({"baseline_replayed": len(records), "baseline_status": "passed",
                      "NAP_runs": len(nap_records), "matched_penalty_events_checked": matched,
                      "acceptance_by_template_and_mode": groups}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
