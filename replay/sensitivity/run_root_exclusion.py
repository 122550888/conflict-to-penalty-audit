"""Post-hoc replay excluding the root from writer-blind penalty targets."""
from __future__ import annotations

import itertools
import json
import math
from collections import defaultdict
from pathlib import Path

import run_study as rs

HERE = Path(__file__).resolve().parent
OUT = HERE / "root_exclusion_results"
RULES = ("hash", "nearest", "oldest")
TEMPLATES = ("no_inclusion", "mandatory_inclusion", "optional_inclusion")


def old_result(rule, key):
    fid, stream, order = key
    if rule == "hash":
        return rs.load(HERE / "results" / f"{'_'.join(key)}_D_NAP.json")
    return rs.load(HERE / "sensitivity_results" / rule / f"{'_'.join(key)}_{rule}.json")


def signature(event, search):
    parent = search["nodes"][str(event["selected_node"])]
    return (event.get("model_hash"), rs.stable_hash(parent.get("provenance")),
            rs.stable_hash(event.get("action")), event.get("response_meta", {}).get("source"))


def main():
    records = rs.read_baseline()
    fixtures, diagnostics = rs.reconstruct(records)
    baseline = {(r["fixture_id"], r["stream"], r["order"], r["mode"]): r for r in records}
    for rec in records:
        fid, stream, order, mode = rec["fixture_id"], rec["stream"], rec["order"], rec["mode"]
        engine = rs.Engine(rs.task_for(fixtures[fid]), mode, budget=12,
                           backend=rs.backend_for(diagnostics, fid, order))
        rebuilt = engine.run(rs.FixedStream(fixtures[fid], stream))
        rs.compare_replay(rebuilt, rec, "/".join((fid, stream, order, mode)))
    out_rows, pair_rows = [], []

    for rule, fid, stream, order in itertools.product(
            RULES, sorted(fixtures), rs.STREAMS, ("forward", "reverse")):
        key = (fid, stream, order)
        run_key = "|".join(key) if rule == "hash" else "|".join((rule, *key))
        engine = rs.NAPEngine(rs.task_for(fixtures[fid]), budget=12,
                              backend=rs.backend_for(diagnostics, fid, order),
                              run_key=run_key, target_rule=rule, exclude_root=True)
        search = engine.run(rs.FixedStream(fixtures[fid], stream))
        frozen = search["selected_output"]
        if frozen is None:
            assessment = {"status": "no_return"}
        else:
            model = frozen["model"]
            assessment = rs.assess(model, fixtures[fid]["reference"], seconds=5,
                                   max_nodes=256, max_pivots=5000)
            if assessment["status"] not in ("accepted", "rejected") or not rs.verify_assessment(
                    model, fixtures[fid]["reference"], assessment):
                raise AssertionError(f"Unresolved/invalid frozen-return assessment: {rule}/{key}")
        for event in search["events"]:
            if any(int(nid) == 0 for nid in event["credit"]["penalties"]):
                raise AssertionError(f"Root received penalty despite exclusion: {rule}/{key}")
        row = {"fixture_id": fid, "topology": fixtures[fid]["topology"],
               "stream": stream, "order": order, "rule": rule, "root_excluded": True,
               "search": search, "frozen_assessment": assessment}
        out_rows.append(row)
        rs.dump(OUT / rule / f"{'_'.join(key)}_{rule}_root_excluded.json", row)

        prior = old_result(rule, key)
        old_search = prior["search"]
        common = matched = changed = 0
        for old_event, new_event in zip(old_search["events"], search["events"]):
            if signature(old_event, old_search) != signature(new_event, search):
                break
            common += 1
            op, np = old_event["credit"], new_event["credit"]
            if op["penalty_total"] > 0 or np["penalty_total"] > 0:
                if not math.isclose(float(op["penalty_total"]), float(np["penalty_total"]), abs_tol=1e-12):
                    raise AssertionError(f"Penalty mass mismatch on shared state: {rule}/{key}/{common}")
                if len(op["penalties"]) != len(np["penalties"]):
                    raise AssertionError(f"Target count mismatch on shared state: {rule}/{key}/{common}")
                matched += 1
                if set(map(str, op["penalty_targets"])) != set(map(str, np["penalty_targets"])):
                    changed += 1
        pair_rows.append({"fixture_id": fid, "topology": row["topology"], "stream": stream,
                          "order": order, "rule": rule, "common_prefix_steps": common,
                          "matched_penalty_events": matched, "target_sets_changed": changed,
                          "trajectory_diverged_within_12": common < 12,
                          "original_status": prior["frozen_assessment"]["status"],
                          "root_excluded_status": assessment["status"]})

    grouped = defaultdict(lambda: defaultdict(lambda: {"n": 0, "accepted": 0, "rejected": 0, "no_return": 0}))
    for row in out_rows:
        q = grouped[row["topology"]][row["rule"]]
        q["n"] += 1
        q[row["frozen_assessment"]["status"]] += 1

    oldest_logs = [rs.load(p) for p in (HERE / "sensitivity_results" / "oldest").glob("*.json")]
    root_events = root_only_events = 0
    root_mass = total_mass = 0.0
    for row in oldest_logs:
        for event in row["search"]["events"]:
            penalties = event["credit"]["penalties"]
            if penalties:
                root_events += int("0" in set(map(str, penalties)))
                root_only_events += int(set(map(str, penalties)) == {"0"})
                root_mass += float(penalties.get(0, penalties.get("0", 0)))
                total_mass += float(event["credit"]["penalty_total"])

    control_vs_lwu = {}
    for rule in RULES:
        rows = [x for x in pair_rows if x["rule"] == rule]
        matched = changed = diverged = 0
        for row in rows:
            key = (row["fixture_id"], row["stream"], row["order"])
            c_search = baseline[key + ("C",)]["search"]
            rule_search = old_result(rule, key)["search"]
            common = 0
            for ce, re in zip(c_search["events"], rule_search["events"]):
                if signature(ce, c_search) != signature(re, rule_search):
                    break
                common += 1
                cp, rp = ce["credit"], re["credit"]
                if cp["penalty_total"] > 0 or rp["penalty_total"] > 0:
                    if not math.isclose(float(cp["penalty_total"]), float(rp["penalty_total"]), abs_tol=1e-12):
                        raise AssertionError(f"Control/LW-U shared-prefix mass mismatch: {rule}/{key}")
                    if len(cp["penalties"]) != len(rp["penalties"]):
                        raise AssertionError(f"Control/LW-U shared-prefix target-count mismatch: {rule}/{key}")
                    matched += 1
                    if set(map(str, cp.get("penalties", {}))) != set(map(str, rp.get("penalties", {}))):
                        changed += 1
            diverged += int(common < 12)
        control_vs_lwu[rule] = {"matched_penalty_events": matched,
                                "target_sets_changed": changed,
                                "pairs_with_trajectory_divergence": diverged}

    summary = {
        "study_label": "post-hoc root-eligibility sensitivity; synthetic replay",
        "provider_requests": 0, "baseline_ABC_records_reconstructed": len(records),
        "baseline_event_by_event_replay": "passed",
        "root_excluded_runs": len(out_rows), "rules": list(RULES),
        "acceptance_by_template_and_rule": grouped,
        "pairwise_vs_original_rule": {rule: {
            "matched_penalty_events": sum(x["matched_penalty_events"] for x in pair_rows if x["rule"] == rule),
            "target_sets_changed": sum(x["target_sets_changed"] for x in pair_rows if x["rule"] == rule),
            "pairs_with_trajectory_divergence": sum(x["trajectory_diverged_within_12"] for x in pair_rows if x["rule"] == rule),
            "acceptance_changes": sum(x["original_status"] != x["root_excluded_status"] for x in pair_rows if x["rule"] == rule),
        } for rule in RULES},
        "original_control_vs_LWU": control_vs_lwu,
        "original_oldest_root_accounting": {"penalty_events": root_events,
            "root_only_events": root_only_events, "root_penalty_mass": root_mass,
            "total_penalty_mass": total_mass},
        "pair_details": pair_rows,
        "limits": ["post-hoc exploratory sensitivity, not preregistered",
                   "locally generated baselines and diagnoses",
                   "no proof regeneration, model-service requests, independent semantic labels, or third-party review",
                   "shared-prefix checks apply only before trajectory divergence"]}
    rs.dump(OUT / "root_exclusion_summary.json", summary)
    print(json.dumps({"runs": len(out_rows), "acceptance": grouped,
                      "pairwise": summary["pairwise_vs_original_rule"],
                      "original_oldest_root_accounting": summary["original_oldest_root_accounting"]},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
