"""Post-hoc target-rule sensitivity for the matched writer-blind control."""
from __future__ import annotations

import itertools
import json
import math
import statistics
from collections import defaultdict
from pathlib import Path

import run_study as rs

HERE = Path(__file__).resolve().parent
OUT = HERE / "sensitivity_results"
RULES = ("nearest", "oldest")


def main():
    OUT.mkdir(exist_ok=True)
    records = rs.read_baseline()
    fixtures, diagnostics = rs.reconstruct(records)
    record_map = {(r["fixture_id"], r["stream"], r["order"], r["mode"]): r for r in records}

    # Recheck the original A/B/C event path before running sensitivity arms.
    for key, old in record_map.items():
        fid, stream, order, mode = key
        engine = rs.Engine(rs.task_for(fixtures[fid]), mode, budget=12,
                           backend=rs.backend_for(diagnostics, fid, order))
        rebuilt = engine.run(rs.FixedStream(fixtures[fid], stream))
        rs.compare_replay(rebuilt, old, "/".join(key))

    output, pair_rows = [], []
    for rule, fid, stream, order in itertools.product(RULES, sorted(fixtures), rs.STREAMS,
                                                     ("forward", "reverse")):
        key = (fid, stream, order)
        run_key = "|".join((rule, *key))
        engine = rs.NAPEngine(rs.task_for(fixtures[fid]), budget=12,
                              backend=rs.backend_for(diagnostics, fid, order),
                              run_key=run_key, target_rule=rule)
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
                raise AssertionError(f"Unresolved/invalid frozen-return assessment: {run_key}")
        row = {"fixture_id": fid, "topology": fixtures[fid]["topology"],
               "stream": stream, "order": order, "rule": rule,
               "search": search, "frozen_assessment": assessment}
        output.append(row)
        rs.dump(OUT / rule / ("_".join(key) + f"_{rule}.json"), row)

        c = record_map[key + ("C",)]["search"]
        c_events, d_events = c["events"], search["events"]
        common, matched_events = 0, 0
        for ce, de in zip(c_events, d_events):
            c_parent = c["nodes"][str(ce["selected_node"])]
            d_parent = search["nodes"][str(de["selected_node"])]
            sig_c = (ce.get("model_hash"), rs.stable_hash(c_parent.get("provenance")),
                     rs.stable_hash(ce.get("action")), ce.get("response_meta", {}).get("source"))
            sig_d = (de.get("model_hash"), rs.stable_hash(d_parent.get("provenance")),
                     rs.stable_hash(de.get("action")), de.get("response_meta", {}).get("source"))
            if sig_c != sig_d:
                break
            common += 1
            cp, dp = ce["credit"], de["credit"]
            if cp["penalty_total"] > 0 or dp["penalty_total"] > 0:
                if not math.isclose(float(cp["penalty_total"]), float(dp["penalty_total"]), abs_tol=1e-12):
                    raise AssertionError(f"Shared-state penalty total mismatch: {run_key}, step {common}")
                if len(cp["penalties"]) != len(dp["penalties"]):
                    raise AssertionError(f"Shared-state target count mismatch: {run_key}, step {common}")
                matched_events += 1
        pair_rows.append({"topology": row["topology"], "fixture_id": fid, "stream": stream,
                          "order": order, "rule": rule, "common_prefix_steps_vs_C": common,
                          "matched_penalty_events": matched_events,
                          "C_penalty_events_full_path": sum(e["credit"]["penalty_total"] > 0 for e in c_events),
                          "rule_penalty_events_full_path": sum(e["credit"]["penalty_total"] > 0 for e in d_events),
                          "C_penalty_mass_full_path": sum(float(e["credit"]["penalty_total"]) for e in c_events),
                          "rule_penalty_mass_full_path": sum(float(e["credit"]["penalty_total"]) for e in d_events),
                          "status": assessment["status"]})

    grouped = defaultdict(lambda: defaultdict(lambda: {"n": 0, "accepted": 0, "rejected": 0,
                                                       "no_return": 0, "first_feasible_attempts": []}))
    for row in output:
        q = grouped[row["topology"]][row["rule"]]
        status = row["frozen_assessment"]["status"]
        q["n"] += 1
        q["accepted" if status == "accepted" else "rejected" if status == "rejected" else "no_return"] += 1
        first = next((e["attempt"] for e in row["search"]["events"] if e["status"] == "feasible"), None)
        if first is not None:
            q["first_feasible_attempts"].append(first)
    # Convert means to JSON-safe summaries.
    for topology in grouped:
        for rule in grouped[topology]:
            vals = grouped[topology][rule].pop("first_feasible_attempts")
            grouped[topology][rule]["mean_first_feasible_attempt"] = round(statistics.mean(vals), 4) if vals else None
            grouped[topology][rule]["median_first_feasible_attempt"] = statistics.median(vals) if vals else None

    prior = rs.load(HERE / "results" / "summary.json")
    summary = {"study_label": "post-hoc sensitivity across three writer-blind node-target rules",
               "provider_requests": 0, "baseline_A_B_C_runs_rechecked": len(records),
               "baseline_status": "passed event-by-event", "sensitivity_runs": len(output),
               "rules": {"hash": "previously completed D_NAP; stable hash of run/state/node",
                         "nearest": "newest path nodes (child then nearest ancestors)",
                         "oldest": "oldest path nodes (rootward ancestors first)"},
               "acceptance_by_template_and_rule": grouped,
               "matched_penalty_events_checked": {rule: sum(x["matched_penalty_events"] for x in pair_rows if x["rule"] == rule)
                                                  for rule in RULES},
               "pairs_with_divergence_within_12_attempts": {rule: sum(x["common_prefix_steps_vs_C"] < 12
                                                              for x in pair_rows if x["rule"] == rule)
                                                            for rule in RULES},
               "prior_hash_rule_acceptance": prior["acceptance_by_template_and_mode"],
               "pair_details": pair_rows,
               "limits": ["post-hoc sensitivity, not preregistered confirmation",
                          "trigger and target count remain matched to eligible-writer count",
                          "whole-path exposure can diverge after search paths separate",
                          "uses locally generated certificates and does not call an LLM"]}
    rs.dump(OUT / "sensitivity_summary.json", summary)
    print(json.dumps({"baseline_status": "passed", "sensitivity_runs": len(output),
                      "acceptance_by_template_and_rule": grouped,
                      "matched_penalty_events_checked": summary["matched_penalty_events_checked"],
                      "pairs_with_divergence_within_12_attempts": summary["pairs_with_divergence_within_12_attempts"]},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
