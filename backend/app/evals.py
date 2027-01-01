"""Eval script (PRD F7): measure the rules and the suggestion provider against the labelled synthetic set.

    python -m app.evals --split tuning            # tune on this one as often as you like
    python -m app.evals --split test              # the held-out set: once, at the end

Each run uploads one split of data/eval/ into a fresh temporary database, runs the rules and the
configured suggestion provider (LLM_PROVIDER, default baseline) the same way the app does, compares
what they flag and suggest with the hand-written labels in data/eval/labels.csv, and records the
result in docs/evals.json. docs/evals.md is rendered from that file.

The held-out test set is guarded: a second test run for the same provider, model and prompt versions
is refused unless --rerun-reason says why, and the reason is recorded next to the result.

A paid provider first prints its estimated maximum cost and stops. Run again with
--confirm-max-cost-usd to go ahead; the calls are charged against the main database's budget and
recorded there, exactly like a run from the UI.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import os
import subprocess
import sys
import tempfile
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable

from app import catalogs, costs, suggestions
from app.config import UploadLimits, default_rule_config
from app.db import Database
from app.providers import provider_from_env
from app.providers.base import SuggestionProvider

REPO = Path(__file__).resolve().parents[2]
EVAL_DIR = REPO / "data" / "eval"
RESULTS_JSON = REPO / "docs" / "evals.json"
REPORT_MD = REPO / "docs" / "evals.md"
TUNING_LOG = EVAL_DIR / "tuning_log.md"
SPLITS = ("tuning", "test")
NONE = "none"

# rule code -> (issue type, severity), as in app/rules.py
RULES: dict[str, tuple[str, str]] = {
    "required_blank": ("missing_required_field", "error"),
    "price_not_positive": ("missing_required_field", "error"),
    "currency_malformed": ("missing_required_field", "error"),
    "duplicate_key": ("duplicate_item", "error"),
    "duplicate_manufacturer_part": ("duplicate_item", "warning"),
    "uom_not_accepted": ("uom_mismatch", "error"),
    "uom_pack_conflict": ("uom_mismatch", "warning"),
    "unspsc_missing": ("unspsc_not_accepted", "error"),
    "unspsc_malformed": ("unspsc_not_accepted", "error"),
    "unspsc_not_on_list": ("unspsc_not_accepted", "error"),
    "price_outlier": ("price_outlier", "warning"),
    "description_hard_to_read": ("description_quality", "warning"),
}
# PRD section 8, launch targets. UNSPSC accuracy has none until the first baseline run.
TARGETS = {"error": {"precision": 0.95, "recall": 0.90}, "warning": {"precision": 0.80}}
BUCKETS = ((0.0, 0.5, "0.00-0.49"), (0.5, 0.8, "0.50-0.79"), (0.8, 1.01, "0.80-1.00"))


class EvalError(Exception):
    pass


# --- loading ---------------------------------------------------------------------------------


def _split_list(value: str) -> list[str]:
    return [v for v in (value or "").split(";") if v]


def load_labels(split: str) -> dict[str, dict[str, Any]]:
    with open(EVAL_DIR / "labels.csv", encoding="utf-8", newline="") as f:
        rows = [r for r in csv.DictReader(f) if r["split"] == split]
    for r in rows:
        r["expected"] = set(_split_list(r["expected_rules"]))
        r["near_miss"] = set(_split_list(r["near_miss_for"]))
        unknown = (r["expected"] | r["near_miss"]) - set(RULES)
        if unknown:
            raise EvalError(f"{r['eval_id']}: unknown rule codes {sorted(unknown)}")
    return {r["eval_id"]: r for r in rows}


def line_numbers(content: bytes) -> dict[int, str]:
    """File line number (as the app numbers them) -> eval_id."""
    reader = csv.DictReader(io.StringIO(content.decode("utf-8"), newline=""))
    return {reader.line_num: row["eval_id"] for row in reader}


# --- scoring ---------------------------------------------------------------------------------


def _ratio(num: int, den: int) -> float | None:
    return round(num / den, 4) if den else None


def score_rules(labels: dict[str, dict[str, Any]], flagged: set[tuple[str, str]]) -> dict[str, Any]:
    """flagged: (eval_id, rule_code) pairs the rules produced."""
    expected = {(eid, code) for eid, r in labels.items() for code in r["expected"]}
    per_rule: dict[str, dict[str, Any]] = {}
    failures: list[dict[str, Any]] = []
    for code, (issue_type, severity) in RULES.items():
        exp = {p for p in expected if p[1] == code}
        got = {p for p in flagged if p[1] == code}
        tp, fp, fn = len(exp & got), len(got - exp), len(exp - got)
        near = [eid for eid, r in labels.items() if code in r["near_miss"]]
        fired = [eid for eid in near if (eid, code) in got]
        precision, recall = _ratio(tp, tp + fp), _ratio(tp, tp + fn)
        target = TARGETS[severity]
        checks = {"precision": precision is not None and precision >= target["precision"]}
        if "recall" in target:
            checks["recall"] = recall is not None and recall >= target["recall"]
        per_rule[code] = {
            "issue_type": issue_type, "severity": severity, "expected": len(exp), "flagged": len(got),
            "tp": tp, "fp": fp, "fn": fn, "precision": precision, "recall": recall,
            "near_misses": len(near), "near_misses_flagged": len(fired),
            "target": target, "target_met": all(checks.values()), "target_checks": checks,
        }
        for eid, kind in [(e, "missed") for e, _ in sorted(exp - got)] + [(e, "false flag") for e, _ in sorted(got - exp)]:
            r = labels[eid]
            failures.append({"eval_id": eid, "rule_code": code, "kind": kind,
                             "near_miss": code in r["near_miss"], "description": r.get("description", ""),
                             "note": r["note"]})
    per_type: dict[str, dict[str, Any]] = {}
    for code, m in per_rule.items():
        t = per_type.setdefault(m["issue_type"], {"tp": 0, "fp": 0, "fn": 0, "rules": []})
        t["rules"].append(code)
        for k in ("tp", "fp", "fn"):
            t[k] += m[k]
    for t in per_type.values():
        t["precision"], t["recall"] = _ratio(t["tp"], t["tp"] + t["fp"]), _ratio(t["tp"], t["tp"] + t["fn"])
    near_total = sum(m["near_misses"] for m in per_rule.values())
    near_fired = sum(m["near_misses_flagged"] for m in per_rule.values())
    return {"rules": per_rule, "issue_types": per_type, "failures": failures,
            "near_misses": {"total": near_total, "flagged": near_fired}}


def _bucket(confidence: float | None) -> str | None:
    if confidence is None:
        return None
    return next(name for lo, hi, name in BUCKETS if lo <= confidence < hi)


def score_unspsc(labels: dict[str, dict[str, Any]], answers: dict[str, dict[str, Any]],
                 flagged: set[tuple[str, str]]) -> dict[str, Any]:
    """answers: eval_id -> the suggestion the provider gave (status, suggested_value, confidence)."""
    needing = {eid: r for eid, r in labels.items() if any(c.startswith("unspsc_") for c in r["expected"])}
    items: list[dict[str, Any]] = []
    for eid, r in sorted(needing.items()):
        truth, answer = r["true_unspsc"], answers.get(eid)
        asked = any(code.startswith("unspsc_") for e, code in flagged if e == eid)
        if answer is None:
            outcome, value, confidence = ("not_asked" if not asked else "no_answer"), None, None
        else:
            value, confidence = answer.get("suggested_value"), answer.get("confidence")
            if answer["status"] == "invalid":
                outcome = "invalid"
            elif value is None:
                outcome = "no_match_correct" if truth == NONE else "no_match_wrong"
            elif truth == NONE:
                outcome = "code_when_none"
            elif value == truth:
                outcome = "exact"
            elif value[:6] == truth[:6]:
                outcome = "class_only"
            else:
                outcome = "wrong"
        correct = outcome in ("exact", "no_match_correct")
        items.append({"eval_id": eid, "true_unspsc": truth, "answer": value, "outcome": outcome,
                      "confidence": confidence, "correct": correct, "description": r.get("description", "")})

    with_code = [i for i in items if i["true_unspsc"] != NONE]
    without = [i for i in items if i["true_unspsc"] == NONE]
    outcomes = Counter(i["outcome"] for i in items)
    exact = outcomes["exact"]
    class_ok = exact + outcomes["class_only"]
    buckets = []
    for _, _, name in BUCKETS:
        inside = [i for i in items if _bucket(i["confidence"]) == name]
        buckets.append({"bucket": name, "answers": len(inside), "correct": sum(i["correct"] for i in inside),
                        "accuracy": _ratio(sum(i["correct"] for i in inside), len(inside))})
    return {
        "labelled": len(items), "with_code": len(with_code), "no_code_fits": len(without),
        "outcomes": dict(sorted(outcomes.items())),
        # Of the items whose right answer is a code: right code, right class, or an honest no-match.
        "top1_8digit": {"correct": exact, "of": len(with_code), "rate": _ratio(exact, len(with_code))},
        "top1_6digit": {"correct": class_ok, "of": len(with_code), "rate": _ratio(class_ok, len(with_code))},
        "no_match_when_code_fits": {"count": outcomes["no_match_wrong"], "of": len(with_code)},
        "wrong_code": {"count": outcomes["wrong"] + outcomes["class_only"], "of": len(with_code)},
        # Of the items where no accepted code fits: did it say so, or guess?
        "no_match_correct": {"correct": outcomes["no_match_correct"], "of": len(without),
                             "rate": _ratio(outcomes["no_match_correct"], len(without))},
        "code_when_none": {"count": outcomes["code_when_none"], "of": len(without)},
        "overall_correct": {"correct": sum(i["correct"] for i in items), "of": len(items),
                            "rate": _ratio(sum(i["correct"] for i in items), len(items))},
        "by_confidence": buckets,
        "items": items,
    }


def unchecked_quality(labels: dict[str, dict[str, Any]]) -> list[dict[str, str]]:
    """Items whose code is valid but wrong: no rule checks for this yet, so nothing can catch it."""
    return [{"eval_id": eid, "description": r.get("description", ""), "uploaded": r["uploaded_unspsc"],
             "true_unspsc": r["true_unspsc"], "note": r["note"]}
            for eid, r in sorted(labels.items())
            if not r["expected"] and r["true_unspsc"] not in (NONE, r["uploaded_unspsc"])]


# --- running ---------------------------------------------------------------------------------


def _git(*args: str) -> str:
    try:
        return subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def run(split: str, provider_factory: Callable[[], SuggestionProvider] = provider_from_env,
        confirm_max_cost_usd: str | None = None, main_db: str | None = None) -> dict[str, Any]:
    if split not in SPLITS:
        raise EvalError(f"split must be one of {SPLITS}")
    content = (EVAL_DIR / f"{split}.csv").read_bytes()
    labels = load_labels(split)
    lines = line_numbers(content)
    if set(lines.values()) != set(labels):
        raise EvalError(f"{split}.csv and labels.csv disagree; rebuild with data/eval/build_eval_set.py")
    with open(EVAL_DIR / f"{split}.csv", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            labels[row["eval_id"]]["description"] = row["description"]
            labels[row["eval_id"]]["uploaded_unspsc"] = row["unspsc_code"]

    config = default_rule_config()
    provider = suggestions._build(provider_factory)
    with tempfile.TemporaryDirectory() as tmp:
        db = Database(str(Path(tmp) / "eval.db"))
        if provider.paid:
            if not main_db:
                raise EvalError("A paid provider needs the main database, so its calls count against the budget")
            costs.import_calls(Database(main_db), db)  # the budget check then sees what was already spent
        catalog = catalogs.create_catalog(db, f"Eval {split} set", f"{split}.csv", content, UploadLimits(), config,
                                          "eval")
        cid = catalog["catalog_id"]
        flagged = {(lines[i["line_number"]], i["rule_code"]) for i in catalogs.list_issues(db, cid, status=None)}
        n_targets = sum(1 for _, code in flagged if code.startswith("unspsc_"))
        run_summary = suggestions.generate(db, lambda: provider, cid, config, "eval", ("unspsc",),
                                           max(n_targets, 1), confirm_max_cost_usd)
        queue = suggestions.list_queue(db, cid, config, status="all", kind="unspsc")["suggestions"]
        answers = {lines[s["item"]["line_number"]]: s for s in queue}
        calls = _paid_calls(db) if provider.paid else None
        spend = costs.import_calls(db, Database(main_db)) if provider.paid else None

    rules = score_rules(labels, flagged)
    return {
        "dataset": "synthetic", "split": split, "items": len(labels),
        "provider": provider.name, "model": provider.model,
        "prompt_version": suggestions._prompt_version(provider, "unspsc"),
        "run_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "commit": _git("rev-parse", "--short", "HEAD"), "uncommitted_changes": bool(_git("status", "--porcelain")),
        **rules,
        "unspsc": score_unspsc(labels, answers, flagged),
        "unchecked_quality": unchecked_quality(labels),
        "suggestion_run": {k: run_summary.get(k) for k in ("requested", "created", "errors", "run_cost_usd",
                                                             "stopped_on_error", "not_run_after_error",
                                                             "budget_stopped", "not_run_budget")},
        "llm_calls": calls,
        "spend_carried_to_main_db": spend,
    }


def _paid_calls(db: Database) -> dict[str, Any]:
    """Tokens and cost of the paid calls this run made, from the records the cost guard wrote."""
    with db.connect() as conn:
        own = costs.db_id(conn)
        rows = [dict(r) for r in conn.execute("SELECT * FROM llm_calls ORDER BY id")
                if r["origin"] is None or str(r["origin"]).startswith(f"{own}:")]
    estimated = sum((Decimal(r["estimated_cost_usd"]) for r in rows if r["estimated_cost_usd"]), Decimal(0))
    charged = sum((Decimal(r["counted_usd"]) for r in rows), Decimal(0))
    return {"calls": len(rows), "outcomes": dict(Counter(r["outcome"] for r in rows)),
            "served_models": sorted({r["served_model"] or r["model"] for r in rows}),
            "input_tokens": sum(r["input_tokens"] or 0 for r in rows),
            "output_tokens": sum(r["output_tokens"] or 0 for r in rows),
            "estimated_cost_usd": costs.money(estimated), "charged_usd": costs.money(charged),
            "errors": [r["error"] for r in rows if r["error"]]}


# --- recording -------------------------------------------------------------------------------


def load_results(path: Path = RESULTS_JSON) -> dict[str, Any]:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {"dataset": "synthetic", "runs": []}


def _same_setup(a: dict[str, Any], b: dict[str, Any]) -> bool:
    return all(a.get(k) == b.get(k) for k in ("provider", "model", "prompt_version"))


def check_test_guard(results: dict[str, Any], provider: SuggestionProvider, rerun_reason: str | None) -> None:
    setup = {"provider": provider.name, "model": provider.model,
             "prompt_version": suggestions._prompt_version(provider, "unspsc")}
    previous = [r for r in results["runs"] if r["split"] == "test" and _same_setup(r, setup)]
    if previous and not (rerun_reason or "").strip():
        raise EvalError(f"The held-out test set was already run for {setup['provider']} / {setup['model']} on "
                        f"{previous[-1]['run_at']}. Tune on the tuning set; rerun the test set only with "
                        "--rerun-reason, which is recorded")


def record(results: dict[str, Any], result: dict[str, Any], label: str | None = None,
           rerun_reason: str | None = None) -> dict[str, Any]:
    entry = {**result, "label": label}
    if rerun_reason:
        entry["rerun_reason"] = rerun_reason
    results["runs"].append(entry)
    return results


def latest(results: dict[str, Any], split: str, provider: str | None = None) -> dict[str, Any] | None:
    runs = [r for r in results.get("runs", []) if r["split"] == split and (provider is None or r["provider"] == provider)]
    return runs[-1] if runs else None


# --- report ----------------------------------------------------------------------------------


def _pct(num: int, den: int) -> str:
    return f"{num / den:.0%} ({num}/{den})" if den else "no data (0/0)"


def _rule_rows(run: dict[str, Any]) -> list[str]:
    rows = ["| Rule | Severity | Precision | Recall | Near misses flagged | Target | Met? |",
            "|---|---|---|---|---|---|---|"]
    for code, m in run["rules"].items():
        target = f"P ≥ {m['target']['precision']:.2f}" + (f", R ≥ {m['target']['recall']:.2f}"
                                                          if "recall" in m["target"] else "")
        rows.append(f"| `{code}` | {m['severity']} | {_pct(m['tp'], m['tp'] + m['fp'])} | "
                    f"{_pct(m['tp'], m['tp'] + m['fn'])} | {m['near_misses_flagged']} of {m['near_misses']} | "
                    f"{target} | {'met' if m['target_met'] else '**missed**'} |")
    return rows


def _type_rows(run: dict[str, Any]) -> list[str]:
    rows = ["| Issue type | Precision | Recall |", "|---|---|---|"]
    for name, t in run["issue_types"].items():
        rows.append(f"| `{name}` | {_pct(t['tp'], t['tp'] + t['fp'])} | {_pct(t['tp'], t['tp'] + t['fn'])} |")
    return rows


def _unspsc_rows(run: dict[str, Any]) -> list[str]:
    u = run["unspsc"]
    o = u["outcomes"]
    return [
        f"{u['labelled']} items need a code: {u['with_code']} have a fitting code on the accepted list, "
        f"{u['no_code_fits']} have none.",
        "",
        "| Measure | Result |", "|---|---|",
        f"| Top-1 accuracy, 8-digit commodity (items with a fitting code) | "
        f"{_pct(u['top1_8digit']['correct'], u['top1_8digit']['of'])} |",
        f"| Top-1 accuracy, 6-digit class (items with a fitting code) | "
        f"{_pct(u['top1_6digit']['correct'], u['top1_6digit']['of'])} |",
        f"| Said \"no match\" although a code fits | {_pct(u['no_match_when_code_fits']['count'], u['with_code'])} |",
        f"| Gave a wrong code | {_pct(u['wrong_code']['count'], u['with_code'])} |",
        f"| Correct \"no match\" (items where no code fits) | "
        f"{_pct(u['no_match_correct']['correct'], u['no_match_correct']['of'])} |",
        f"| Gave a code although none fits | {_pct(u['code_when_none']['count'], u['no_code_fits'])} |",
        f"| Overall correct (right code or right \"no match\") | "
        f"{_pct(u['overall_correct']['correct'], u['overall_correct']['of'])} |",
        f"| Not asked (no rule flagged the code) or invalid answer | "
        f"{o.get('not_asked', 0) + o.get('no_answer', 0)} not asked, {o.get('invalid', 0)} invalid |",
        "",
        "By confidence (the baseline's confidence is a keyword match score, not a probability):",
        "",
        "| Confidence | Answers | Correct |", "|---|---|---|",
        *[f"| {b['bucket']} | {b['answers']} | {_pct(b['correct'], b['answers'])} |" for b in u["by_confidence"]],
    ]


def _weakest(run: dict[str, Any]) -> list[str]:
    scored = []
    for code, m in run["rules"].items():
        for kind in ("precision", "recall"):
            if m[kind] is not None:
                scored.append((m[kind], f"`{code}` {kind}: "
                               + _pct(m["tp"], m["tp"] + (m["fp"] if kind == "precision" else m["fn"]))))
    u = run["unspsc"]
    scored.append((u["top1_8digit"]["rate"] or 0, "UNSPSC top-1 accuracy (8-digit): "
                   + _pct(u["top1_8digit"]["correct"], u["top1_8digit"]["of"])))
    scored.append((u["no_match_correct"]["rate"] or 0, "UNSPSC correct \"no match\": "
                   + _pct(u["no_match_correct"]["correct"], u["no_match_correct"]["of"])))
    return [f"- {text}" for _, text in sorted(scored)[:5]]


def _gap_rows(tuning: dict[str, Any] | None, test: dict[str, Any]) -> list[str]:
    if tuning is None:
        return ["No tuning run recorded."]

    def cells(run: dict[str, Any]) -> list[str]:
        po, dq, u = run["rules"]["price_outlier"], run["rules"]["description_hard_to_read"], run["unspsc"]
        return [_pct(po["tp"], po["tp"] + po["fp"]), _pct(dq["tp"], dq["tp"] + dq["fp"]),
                _pct(dq["tp"], dq["tp"] + dq["fn"]), _pct(u["top1_8digit"]["correct"], u["top1_8digit"]["of"]),
                _pct(u["no_match_correct"]["correct"], u["no_match_correct"]["of"])]

    names = ["`price_outlier` precision", "`description_hard_to_read` precision",
             "`description_hard_to_read` recall", "UNSPSC right 8-digit code", "UNSPSC right \"no match\""]
    rows = ["| Measure | Tuning set (after tuning) | Test set |", "|---|---|---|"]
    rows += [f"| {n} | {a} | {b} |" for n, a, b in zip(names, cells(tuning), cells(test))]
    return rows


def _failure_rows(run: dict[str, Any]) -> list[str]:
    rows = ["| Item | Rule | Failure | Description | Label note |", "|---|---|---|---|---|"]
    for f in run["failures"]:
        kind = f["kind"] + (" (a planted near miss)" if f["near_miss"] else "")
        rows.append(f"| {f['eval_id']} | `{f['rule_code']}` | {kind} | {_md(f['description'])} | {_md(f['note'])} |")
    for i in run["unspsc"]["items"]:
        if not i["correct"]:
            rows.append(f"| {i['eval_id']} | UNSPSC suggestion | {i['outcome'].replace('_', ' ')}: "
                        f"{i['answer'] or 'no code'}, truth {i['true_unspsc']} | {_md(i['description'])} | |")
    for q in run["unchecked_quality"]:
        rows.append(f"| {q['eval_id']} | (no rule) | not caught: valid but wrong code {q['uploaded']}, "
                    f"truth {q['true_unspsc']} | {_md(q['description'])} | {_md(q['note'])} |")
    return rows


def _md(text: str) -> str:
    return (text or "").replace("|", "\\|")


def _header(run: dict[str, Any]) -> list[str]:
    dirty = " (with uncommitted changes)" if run.get("uncommitted_changes") else ""
    return [f"- Provider: `{run['provider']}`, model `{run['model']}`, prompt `{run['prompt_version']}`",
            f"- Run at {run['run_at']}, commit `{run['commit'] or 'unknown'}`{dirty}",
            f"- {run['items']} items"]


def _section(run: dict[str, Any], title: str) -> list[str]:
    return [f"### {title}", "", *_header(run), "", "**Rules, per rule code**", "", *_rule_rows(run), "",
            "**Rules, per issue type**", "", *_type_rows(run), "", "**UNSPSC suggestions**", "", *_unspsc_rows(run),
            ""]


def llm_runs(results: dict[str, Any], split: str = "test") -> list[dict[str, Any]]:
    """The latest run of each non-baseline provider and model on a split, oldest first."""
    found: dict[tuple[str, str], dict[str, Any]] = {}
    for r in results.get("runs", []):
        if r["split"] == split and r["provider"] != "baseline":
            found[(r["provider"], r["model"])] = r
    return list(found.values())


def verdict(base: dict[str, Any], llm: dict[str, Any]) -> dict[str, Any]:
    """PRD section 8: the LLM must beat the baseline on BOTH right codes and right no-matches."""
    b, m = base["unspsc"], llm["unspsc"]
    code = m["top1_8digit"]["correct"] > b["top1_8digit"]["correct"]
    none = m["no_match_correct"]["correct"] > b["no_match_correct"]["correct"]
    return {"beats_on_codes": code, "beats_on_no_match": none, "target_met": code and none}


def _cost_per_correct(run: dict[str, Any]) -> str:
    calls, correct = run.get("llm_calls"), run["unspsc"]["overall_correct"]["correct"]
    if not calls:
        return "$0 (offline)"
    if not correct:
        return "no correct answers"
    return f"${costs.money(Decimal(calls['charged_usd']) / correct)}"


def _comparison(base: dict[str, Any], llm: dict[str, Any]) -> list[str]:
    b, m = base["unspsc"], llm["unspsc"]
    calls = llm.get("llm_calls") or {}
    failed = sum(v for k, v in calls.get("outcomes", {}).items() if k != "ok")

    def both(fn: Callable[[dict[str, Any]], str]) -> str:
        return f"{fn(base)} | {fn(llm)}"

    u = lambda r: r["unspsc"]  # noqa: E731
    rows = [f"| Measure | Baseline (`{base['model']}`) | {llm['provider']} (`{llm['model']}`) |", "|---|---|---|",
            f"| Right 8-digit code (items with a fitting code) | "
            f"{both(lambda r: _pct(u(r)['top1_8digit']['correct'], u(r)['with_code']))} |",
            f"| Right 6-digit class | {both(lambda r: _pct(u(r)['top1_6digit']['correct'], u(r)['with_code']))} |",
            f"| Wrong code (items with a fitting code) | "
            f"{both(lambda r: _pct(u(r)['wrong_code']['count'], u(r)['with_code']))} |",
            f"| \"No match\" although a code fits | "
            f"{both(lambda r: _pct(u(r)['no_match_when_code_fits']['count'], u(r)['with_code']))} |",
            f"| Right \"no match\" (items with no fitting code) | "
            f"{both(lambda r: _pct(u(r)['no_match_correct']['correct'], u(r)['no_code_fits']))} |",
            f"| A code although none fits | "
            f"{both(lambda r: _pct(u(r)['code_when_none']['count'], u(r)['no_code_fits']))} |",
            f"| **Overall correct** | "
            f"{both(lambda r: _pct(u(r)['overall_correct']['correct'], u(r)['overall_correct']['of']))} |",
            f"| Invalid answers | {both(lambda r: str(u(r)['outcomes'].get('invalid', 0)))} |"]
    for i, bucket in enumerate(b["by_confidence"]):
        lb, lm = bucket, m["by_confidence"][i]
        rows.append(f"| Confidence {lb['bucket']}: correct of answers | {_pct(lb['correct'], lb['answers'])} | "
                    f"{_pct(lm['correct'], lm['answers'])} |")
    rows += [f"| Calls | 0 (offline) | {calls.get('calls', 0)} ({failed} failed) |",
             f"| Tokens | none | {calls.get('input_tokens', 0):,} in, {calls.get('output_tokens', 0):,} out |",
             f"| Actual cost (from reported usage) | $0 | ${calls.get('charged_usd', '0')} |",
             f"| Cost per correct answer | {_cost_per_correct(base)} | {_cost_per_correct(llm)} |"]
    v = verdict(base, llm)
    say = lambda ok: "beat" if ok else "did **not** beat"  # noqa: E731
    rows += ["", f"**PRD target (the LLM must beat the baseline on both): "
                 f"{'met' if v['target_met'] else 'not met'}.** {llm['model']} {say(v['beats_on_codes'])} the "
                 f"baseline on right codes ({m['top1_8digit']['correct']}/{m['with_code']} against "
                 f"{b['top1_8digit']['correct']}/{b['with_code']}) and {say(v['beats_on_no_match'])} it on right "
                 f"\"no match\" answers ({m['no_match_correct']['correct']}/{m['no_code_fits']} against "
                 f"{b['no_match_correct']['correct']}/{b['no_code_fits']}).", "",
             f"- Run at {llm['run_at']}, commit `{llm['commit']}`, prompt `{llm['prompt_version']}`, the first and "
             f"only {llm['model']} run on this set. Nothing was changed to improve the score before or after.",
             f"- {m['labelled']} synthetic items is a small sample: one item moves a rate by 5 to 13 points. The "
             "test set is held out but not blind (it was written by the person who tuned the baseline).",
             "- The model's confidence is self-reported and uncalibrated; the baseline's is a keyword match score. "
             "The buckets compare each with itself, not with each other.",
             "- The rules are the same code for both runs, so the rule results above apply to both.", "",
             f"Every {llm['model']} failure on the test set:", "",
             "| Item | Failure | Description |", "|---|---|---|"]
    misses = [i for i in m["items"] if not i["correct"]]
    rows += [f"| {i['eval_id']} | {i['outcome'].replace('_', ' ')}: {i['answer'] or 'no code'} "
             f"(confidence {i['confidence']}), truth {i['true_unspsc']} | {_md(i['description'])} |" for i in misses]
    if calls.get("errors"):
        rows += ["", "Failed calls: " + "; ".join(_md(e) for e in calls["errors"])]
    return rows


def render(results: dict[str, Any]) -> str:
    tuning, test = latest(results, "tuning", "baseline"), latest(results, "test", "baseline")
    first_tuning = next((r for r in results["runs"] if r["split"] == "tuning" and r["provider"] == "baseline"), None)
    out = ["# Evals (PRD F7)", "",
           "> **Synthetic eval set.** Every number on this page comes from 237 invented catalog items with "
           "hand-written labels ([data/eval/](../data/eval/README.md)). It is not real supplier data and not real "
           "usage. It shows how the rules, the keyword baseline and Claude Haiku 5.5 behave on cases we thought to write, not how they "
           "would do on a real catalog.", "",
           "This page is written by `python -m app.evals` from [evals.json](evals.json). Each percentage has its "
           "count beside it; with 2 to 14 planted cases per rule, one item moves a rule's score a lot.", "",
           "## How it works", "",
           "- The set is split before any tuning into a **tuning set** (118 items) and a **held-out test set** "
           "(119 items). Each scenario was written twice with different wording and prices; a seeded coin flip "
           "per block decides which variant goes where.",
           "- Rules and the baseline may be tuned on the tuning set only. The test set is run once, at the end; "
           "the script refuses a second test run for the same provider, model and prompt unless a reason is "
           "given, and records it.",
           "- A rule scores a true positive when it flags the labelled row with the labelled rule code. Near "
           "misses are rows planted to tempt a rule into a false flag.",
           "- UNSPSC accuracy is measured on every item whose code needs fixing. The denominator includes items "
           "the rules never sent to the provider, so a rules miss counts against suggestions too. \"No match\" "
           "is counted separately from right and wrong codes.",
           "- Launch targets (PRD section 8): each error rule precision ≥ 0.95 and recall ≥ 0.90; each warning "
           "rule precision ≥ 0.80. No UNSPSC target was set before the first baseline run.", ""]
    if test:
        errors_met = all(m["target_met"] for m in test["rules"].values() if m["severity"] == "error")
        warnings_met = all(m["target_met"] for m in test["rules"].values() if m["severity"] == "warning")
        missed = [c for c, m in test["rules"].items() if not m["target_met"]]
        u = test["unspsc"]
        out += ["## Summary (held-out test set)", "",
                f"- Error rules: launch target {'met by every rule' if errors_met else '**missed**'}.",
                f"- Warning rules: launch target {'met by every rule' if warnings_met else '**missed**'}.",
                f"- Rules that missed their target: {', '.join(f'`{c}`' for c in missed) if missed else 'none'}.",
                f"- Near misses flagged by mistake: {test['near_misses']['flagged']} of {test['near_misses']['total']}.",
                f"- UNSPSC, keyword baseline: right code for {_pct(u['top1_8digit']['correct'], u['top1_8digit']['of'])} "
                f"of items with a fitting code, right \"no match\" for "
                f"{_pct(u['no_match_correct']['correct'], u['no_match_correct']['of'])} of items with none.",
                *[line for llm in llm_runs(results) for line in
                  ["", f"- UNSPSC, {llm['model']}: right code for "
                       f"{_pct(llm['unspsc']['top1_8digit']['correct'], llm['unspsc']['top1_8digit']['of'])}, right "
                       f"\"no match\" for {_pct(llm['unspsc']['no_match_correct']['correct'], llm['unspsc']['no_match_correct']['of'])}"
                       f". PRD target {'met' if verdict(test, llm)['target_met'] else '**not met**'} (details below)."][1:]],
                *[line for llm in llm_runs(results) for line in
                  ["", f"### Baseline against {llm['model']} (held-out test set, UNSPSC)", "", *_comparison(test, llm)]],
                "", "### Tuning set against test set", "",
                "The tuning set was tuned on, so its scores are fitted to it. The gap is how much of the tuning "
                "did not carry over to new wording.", "",
                *_gap_rows(tuning, test),
                "", "### Weakest results", "", *_weakest(test), "", "## Held-out test set", "",
                *_section(test, "Test set, baseline"), "### Every failure on the test set", "",
                "Each row is a real miss or false flag from the run above, not a selection.", "",
                *_failure_rows(test), ""]
    else:
        out += ["## Held-out test set", "", "Not run yet.", ""]
    out += ["## Tuning set", "",
            "Reported separately from the test set. These numbers are after tuning on this same set, so they "
            "flatter the rules; the test set is the honest figure.", ""]
    if first_tuning and tuning and first_tuning is not tuning:
        out += [*_section(first_tuning, "Tuning set, first run (before any tuning)")]
    if tuning:
        out += [*_section(tuning, "Tuning set, latest run" + (" (after tuning)" if first_tuning is not tuning else "")),
                "### Every failure on the tuning set (latest run)", "", *_failure_rows(tuning), ""]
    if TUNING_LOG.exists():
        out += ["## Tuning log", "", TUNING_LOG.read_text(encoding="utf-8").strip(), ""]
    others = [r for r in results["runs"] if r["provider"] != "baseline" and r not in llm_runs(results)]
    if others:
        out += ["## Other provider runs", ""]
        for r in others:
            out += _section(r, f"{r['split'].capitalize()} set, {r['provider']} / {r['model']}")
    out += ["## Limits of this eval", "",
            "- Synthetic and small: 237 items, written by the same person who wrote the rules. Real catalogs will "
            "have problems nobody thought to plant.",
            "- The error rules score 100% because the planted errors are clear-cut (a blank price, an 8-digit code "
            "that isn't on the list) and there are only 2 to 14 of each. That shows the rules do what they say, "
            "not that they would find every real problem.",
            "- The test set is held out but not blind: it was written before tuning, by the person who then tuned. "
            "No word that appears only in the test set was added while tuning (see the tuning log).",
            "- Labels were written before the rules were run on the set, but by someone who knew the rules. The "
            "hardest cases (\"Ntbk 15.6in i5\", a set of 4 sold as EA) were included because we expected misses.",
            "- Description rewrites are not scored yet (planned): they need a human or model judge.",
            "- Only UNSPSC suggestions were sent to the LLM; its rule results are the rules', not the model's.",
            "- The keyword baseline is a floor for comparison, not a product answer.", ""]
    return "\n".join(out)


def for_metrics(results: dict[str, Any]) -> dict[str, Any] | None:
    """What the metrics page shows: the held-out test run for the baseline, labelled as synthetic."""
    run = latest(results, "test", "baseline")
    if run is None:
        return None
    warnings = [c for c, m in run["rules"].items() if m["severity"] == "warning"]  # the dismissible rules
    fp = sum(run["rules"][c]["fp"] for c in warnings)
    flagged = sum(run["rules"][c]["flagged"] for c in warnings)
    u = run["unspsc"]
    compare = [{"provider": r["provider"], "model": r["model"], "run_at": r["run_at"], "commit": r["commit"],
                "unspsc": r["unspsc"], "llm_calls": r.get("llm_calls"), "cost_per_correct": _cost_per_correct(r),
                **verdict(run, r)} for r in llm_runs(results)]
    return {"run_at": run["run_at"], "commit": run["commit"], "provider": run["provider"], "model": run["model"],
            "items": run["items"], "unspsc": u, "false_flags": {"fp": fp, "flagged": flagged},
            "rules": run["rules"], "compare": compare}


# --- command line ----------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.evals", description=__doc__.split("\n\n")[0])
    parser.add_argument("--split", choices=SPLITS)
    parser.add_argument("--label", help="a short note stored with the run, e.g. 'before tuning'")
    parser.add_argument("--rerun-reason", help="required to run the held-out test set a second time")
    parser.add_argument("--confirm-max-cost-usd", help="paid providers only: the estimate you have seen")
    parser.add_argument("--render-only", action="store_true", help="rewrite docs/evals.md from docs/evals.json")
    args = parser.parse_args(argv)

    results = load_results()
    if args.render_only:
        REPORT_MD.write_text(render(results), encoding="utf-8")
        return 0
    if args.split is None:
        parser.error("--split is required")
    main_db = None
    if os.getenv("LLM_PROVIDER", "baseline").strip().lower() != "baseline":
        # Load credentials before the provider is built. Variables already set for this process win.
        from dotenv import load_dotenv
        load_dotenv(REPO / ".env")
    provider = suggestions._build(provider_from_env)
    if provider.paid:
        main_db = os.getenv("DATABASE_PATH", str(REPO / "backend" / "buyready.db"))
    if args.split == "test":
        check_test_guard(results, provider, args.rerun_reason)
    try:
        result = run(args.split, lambda: provider, args.confirm_max_cost_usd, main_db)
    except suggestions.ConfirmationRequired as exc:
        p = exc.preview
        print(f"{p['provider']} / {p['model']}: {p['items_to_request']} calls, estimated maximum "
              f"${p['estimated_max_cost_usd']}, budget left ${p['remaining_usd']}. Nothing was sent. "
              f"To run, add --confirm-max-cost-usd {p['estimated_max_cost_usd']}")
        return 3
    record(results, result, args.label, args.rerun_reason)
    RESULTS_JSON.write_text(json.dumps(results, indent=1) + "\n", encoding="utf-8")
    REPORT_MD.write_text(render(results), encoding="utf-8")
    missed = [c for c, m in result["rules"].items() if not m["target_met"]]
    u = result["unspsc"]
    print(f"{args.split} set, {result['provider']}: {result['items']} items. Rules missing their target: "
          f"{', '.join(missed) or 'none'}. UNSPSC exact {_pct(u['top1_8digit']['correct'], u['top1_8digit']['of'])}, "
          f"correct no-match {_pct(u['no_match_correct']['correct'], u['no_match_correct']['of'])}.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except EvalError as exc:
        print(exc, file=sys.stderr)
        raise SystemExit(2)
