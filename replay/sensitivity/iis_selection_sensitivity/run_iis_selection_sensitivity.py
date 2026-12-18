"""Single-state IIS-selection sensitivity replay for the optional-inclusion case.

This post-hoc offline study uses the preserved fixed action stream and exact
rational checker. It changes the row-deletion order only at the first
correct-capX state; all other saved states reuse their certified records, and
new states are diagnosed by the exact checker using its default order.
"""
from __future__ import annotations

import copy
import hashlib
import itertools
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
STUDY = ROOT if (ROOT / "run_study.py").is_file() else ROOT / "fig4_fixed_stream_nap_20261128"
sys.path.insert(0, str(STUDY))
sys.path.insert(0, str(STUDY.parent / "controls" / "source"))
import run_study as rs  # noqa: E402
import exact_evaluator as ee  # noqa: E402
from certified_backend import RealDiagnosis, subset, verify_conflict  # noqa: E402

OUT = HERE / "results"
OUT.mkdir(parents=True, exist_ok=True)


def digest(value):
    return ee.stable_hash(value)


def diagnose_in_order(model, deletion_order):
    """Return a fully certified row-minimal diagnosis under a chosen order."""
    p = ee.parse(model)
    budget = ee.Budget(seconds=30, nodes=256, pivots=5000)
    calls = 0

    def solve(q):
        nonlocal calls
        calls += 1
        t = ee.tree_search(q, budget)
        if t["status"] != "unknown" and not ee.verify_tree(q, t):
            return {"status": "unknown", "reason": "certificate_verification_failed"}
        return t

    t = solve(p)
    status = {"witness": "feasible", "closed": "infeasible", "unknown": "unknown"}[t["status"]]
    result = {
        "status": status,
        "version": "exact_feasibility_row_deletion_v1.0",
        "source_hash": digest(model),
        "feasibility_proof": t,
        "objective_role": "zero_objective_feasibility; stored business objective immutable, not optimized",
        "iis": [],
        "row_minimal_verified": False,
        "conflict_infeasible_certified": False,
    }
    if status != "infeasible":
        return result

    members = list(dict.fromkeys(row["name"] for row in p["rows"]))
    order = [name for name in deletion_order if name in members]
    order.extend(name for name in members if name not in order)
    proof = t
    complete = True
    for name in order:
        if name not in members:
            continue
        trial = [item for item in members if item != name]
        test = solve(subset(p, set(trial)))
        if test["status"] == "closed":
            members = trial
            proof = test
        elif test["status"] == "unknown":
            complete = False
            break

    removals = {}
    if complete:
        for name in members:
            test = solve(subset(p, set(members) - {name}))
            if test["status"] != "witness":
                complete = False
                break
            removals[name] = test

    blocks = {row["name"]: row["block"] for row in p["rows"]}
    result.update(
        iis=[{"name": name, "block": blocks[name]} for name in members],
        conflict_proof=proof,
        removal_witnesses=removals,
        solver_calls=calls,
        LP_nodes=budget.nodes,
        pivots=budget.pivots,
    )
    certified = complete and verify_conflict(model, result)
    result["row_minimal_verified"] = certified
    result["conflict_infeasible_certified"] = certified
    if not certified:
        result["diagnostic_incomplete"] = True
    return result


def load_inputs():
    fixtures = json.loads((STUDY / "inputs/reconstructed_fixtures.json").read_text(encoding="utf-8"))
    cache_rows = json.loads((STUDY / "inputs/diagnostic_cache.json").read_text(encoding="utf-8"))
    diagnostics = {
        (row["fixture_id"], row["order"], row["model_hash"]): row["diagnosis"]
        for row in cache_rows
    }
    records = rs.read_baseline()
    record_map = {(r["fixture_id"], r["stream"], r["order"], r["mode"]): r for r in records}
    return fixtures, diagnostics, record_map


def status_for(result, reference):
    selected = result["selected_output"]
    if selected is None:
        return "no_return"
    model = selected["model"]
    assessment = ee.assess(model, reference, seconds=5, max_nodes=256, max_pivots=5000)
    if assessment["status"] not in ("accepted", "rejected") or not ee.verify_assessment(model, reference, assessment):
        return "unknown_assessment"
    return assessment["status"]


def main():
    fixtures, diagnostics, record_map = load_inputs()
    fid, stream, order = "optional_inclusion_1", "correct_first", "forward"
    fixture = next(f for f in fixtures if f["id"] == fid)
    task = rs.task_for(fixture)

    # The first fixed action restores capX to its script-designated reference.
    target_model = copy.deepcopy(fixture["initial"])
    target_model["blocks"]["capX"] = copy.deepcopy(fixture["reference"]["blocks"]["capX"])
    target_hash = digest(target_model)
    cache_key = (fid, order, target_hash)
    baseline_target = diagnostics[cache_key]
    if any(m["block"] == "capX" for m in baseline_target.get("iis", [])):
        raise AssertionError("The preserved forward IIS already includes the correct capX producer")

    row_names = list(dict.fromkeys(row["name"] for row in ee.parse(target_model)["rows"]))
    if len(row_names) != 5:
        raise AssertionError(f"Expected five unique rows (120 orders); found {len(row_names)}")
    permutations = list(itertools.permutations(row_names))
    results = []
    alternative = None
    alternative_order = None
    for perm in permutations:
        diagnosis = diagnose_in_order(target_model, perm)
        if not diagnosis.get("conflict_infeasible_certified"):
            raise AssertionError(f"Uncertified IIS for row order {perm}")
        has_correct = any(m["block"] == "capX" for m in diagnosis["iis"])
        results.append({"order": list(perm), "iis_rows": [m["name"] for m in diagnosis["iis"]],
                        "iis_blocks": [m["block"] for m in diagnosis["iis"]],
                        "includes_correct_capX": has_correct})
        if has_correct and alternative is None:
            alternative = diagnosis
            alternative_order = list(perm)
    included_count = sum(x["includes_correct_capX"] for x in results)
    if included_count != 40:
        raise AssertionError(f"Expected 40/120 inclusion orders from the proposed audit; observed {included_count}/120")

    reverse_cache = diagnostics[(fid, "reverse", target_hash)]
    if any(m["block"] == "capX" for m in reverse_cache.get("iis", [])):
        raise AssertionError("The preserved reverse IIS unexpectedly includes the correct capX producer")

    target_credit = []
    for label, diagnosis in (("preserved_forward", baseline_target), ("alternative", alternative)):
        # The first action creates node 1, the only producer for capX at this state.
        iis_blocks = {m["block"] for m in diagnosis.get("iis", [])}
        # At this point capX is the sole noninitial producer; all other
        # blocks still have initial provenance and are ineligible.
        mass = 1.0 if "capX" in iis_blocks else 0.0
        target_credit.append({"diagnostic": label, "iis_rows": [m["name"] for m in diagnosis.get("iis", [])],
                              "iis_blocks": sorted(iis_blocks), "correct_capX_executable_penalty": mass})

    def cached_backend(model):
        key = (fid, order, digest(model))
        if key in diagnostics:
            return copy.deepcopy(diagnostics[key])
        return default_diagnosis(model)

    default_diagnosis = RealDiagnosis(seconds=30, max_nodes=256, max_pivots=5000)

    def sensitivity_backend(model):
        if digest(model) == target_hash:
            return copy.deepcopy(alternative)
        return cached_backend(model)

    runs = {}
    for mode in ("B", "C"):
        key = (fid, stream, order, mode)
        saved = record_map[key]
        baseline_engine = rs.Engine(task, mode, budget=12, backend=cached_backend)
        baseline = baseline_engine.run(rs.FixedStream(fixture, stream))
        rs.compare_replay(baseline, saved, f"baseline/{mode}")
        sensitivity_engine = rs.Engine(task, mode, budget=12, backend=sensitivity_backend)
        sensitivity = sensitivity_engine.run(rs.FixedStream(fixture, stream))
        runs[mode] = {
            "saved_baseline_replay_passed": True,
            "saved_baseline_status": saved["analysis"]["metrics"]["R_status"],
            "single_state_alternative_status": status_for(sensitivity, fixture["reference"]),
            "saved_baseline_attempts": baseline["attempts"],
            "single_state_alternative_attempts": sensitivity["attempts"],
            "saved_baseline_events": baseline["events"],
            "single_state_alternative_events": sensitivity["events"],
        }

    report = {
        "study": "post-hoc single-state IIS deletion-order sensitivity",
        "provider_requests": 0,
        "fixture": fid,
        "topology": fixture["topology"],
        "fixed_stream": stream,
        "saved_deletion_order": order,
        "budget": 12,
        "target_state": "after the first fixed action restores capX to its script reference",
        "target_state_hash": target_hash,
        "target_state_forward_iis": [m["name"] for m in baseline_target.get("iis", [])],
        "target_state_reverse_iis": [m["name"] for m in reverse_cache.get("iis", [])],
        "enumerated_row_order_count": len(results),
        "orders_including_script_correct_capX": included_count,
        "selected_alternative_deletion_order": alternative_order,
        "selected_alternative_iis_rows": [m["name"] for m in alternative["iis"]],
        "selected_alternative_iis_blocks": [m["block"] for m in alternative["iis"]],
        "correct_action_penalty_at_target_state": target_credit,
        "paired_runs": runs,
        "limits": [
            "post-hoc sensitivity on one reconstructed development fixture and one fixed stream",
            "saved-record reconstruction and cached diagnoses; not a new service experiment",
            "script-designated reference action is not an independent semantic label",
            "alternative deletion order is changed at the target state only; unseen later states use the exact checker default order",
        ],
        "enumerated_orders": results,
    }
    path = OUT / "iis_selection_sensitivity.json"
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    summary = {
        k: v for k, v in report.items()
        if k not in ("paired_runs", "enumerated_orders")
    }
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
