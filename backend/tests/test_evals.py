"""The eval set, its split, the eval script's scoring, the held-out guard and paid runs (PRD F7)."""

from __future__ import annotations

import csv
from decimal import Decimal

import pytest

from app import costs, evals, suggestions
from app.db import Database
from app.providers.baseline import BaselineProvider
from app.text_checks import readability_problems
from app.rules import find_pack_quantity
from tests.fakes import FakeProvider, PaidFake, code


def _labels():
    with open(evals.EVAL_DIR / "labels.csv", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


# --- the dataset -----------------------------------------------------------------------------


def test_the_set_is_split_into_two_disjoint_halves_of_about_200_items():
    rows = _labels()
    tuning = {r["eval_id"] for r in rows if r["split"] == "tuning"}
    test = {r["eval_id"] for r in rows if r["split"] == "test"}
    assert 200 <= len(rows) <= 260 and len(rows) == len(tuning) + len(test)
    assert not tuning & test
    assert abs(len(tuning) - len(test)) <= 10


def test_each_block_sends_one_variant_to_each_split():
    by_block: dict[str, set[tuple[str, str]]] = {}
    for r in _labels():
        by_block.setdefault(r["block"], set()).add((r["eval_id"][0], r["split"]))
    for block, pairs in by_block.items():
        assert {split for _, split in pairs} == {"tuning", "test"}, block
        assert len({variant for variant, _ in pairs}) == 2, block  # A in one split, B in the other


def test_every_rule_is_planted_in_both_splits_and_traps_sit_in_both_too():
    for split in evals.SPLITS:
        labels = evals.load_labels(split)
        planted = {c for r in labels.values() for c in r["expected"]}
        traps = {c for r in labels.values() for c in r["near_miss"]}
        assert planted == set(evals.RULES), split
        assert {"price_outlier", "uom_pack_conflict", "duplicate_manufacturer_part", "duplicate_key",
                "description_hard_to_read", "currency_malformed", "uom_not_accepted"} <= traps, split
        assert sum(r["true_unspsc"] == evals.NONE for r in labels.values()) >= 5, split


def test_split_files_match_the_labels_and_line_numbers_follow_the_file():
    for split in evals.SPLITS:
        content = (evals.EVAL_DIR / f"{split}.csv").read_bytes()
        lines = evals.line_numbers(content)
        assert set(lines.values()) == set(evals.load_labels(split))
        assert min(lines) == 2  # header is line 1, as in the app


def test_the_labels_source_never_runs_buyready_code():
    source = (evals.EVAL_DIR / "build_eval_set.py").read_text(encoding="utf-8")
    assert "from app" not in source and "import app" not in source


def test_no_eval_item_repeats_a_sample_catalog_part():
    sample_parts = set()
    for path in evals.EVAL_DIR.parent.glob("sample_catalog*.csv"):
        with open(path, encoding="utf-8", newline="") as f:
            sample_parts |= {r["supplier_part_id"] for r in csv.DictReader(f)}
    eval_parts = set()
    for split in evals.SPLITS:
        with open(evals.EVAL_DIR / f"{split}.csv", encoding="utf-8", newline="") as f:
            eval_parts |= {r["supplier_part_id"] for r in csv.DictReader(f) if r["supplier_part_id"]}
    assert not sample_parts & eval_parts


# --- scoring ---------------------------------------------------------------------------------


def _label(expected="", near="", truth="44121704", note=""):
    return {"expected": set(filter(None, expected.split(";"))), "near_miss": set(filter(None, near.split(";"))),
            "true_unspsc": truth, "note": note, "description": "x", "uploaded_unspsc": truth}


def test_rule_scores_count_hits_misses_and_false_flags():
    labels = {"a": _label("price_outlier"), "b": _label("price_outlier"), "c": _label(near="price_outlier"),
              "d": _label("required_blank")}
    flagged = {("a", "price_outlier"), ("c", "price_outlier"), ("d", "required_blank")}
    result = evals.score_rules(labels, flagged)
    po = result["rules"]["price_outlier"]
    assert (po["tp"], po["fp"], po["fn"]) == (1, 1, 1)
    assert po["precision"] == 0.5 and po["recall"] == 0.5
    assert (po["near_misses"], po["near_misses_flagged"]) == (1, 1)
    assert po["target_met"] is False
    assert result["rules"]["required_blank"]["target_met"] is True
    kinds = {(f["eval_id"], f["kind"]) for f in result["failures"]}
    assert kinds == {("b", "missed"), ("c", "false flag")}
    assert result["issue_types"]["price_outlier"]["tp"] == 1


def test_a_rule_with_nothing_planted_or_flagged_has_no_score_and_no_pass():
    result = evals.score_rules({"a": _label()}, set())
    assert result["rules"]["price_outlier"]["precision"] is None
    assert result["rules"]["price_outlier"]["target_met"] is False


def test_unspsc_outcomes_keep_no_match_apart_from_right_and_wrong_codes():
    labels = {
        "exact": _label("unspsc_missing", truth="43211708"),
        "class": _label("unspsc_missing", truth="43211708"),
        "wrong": _label("unspsc_missing", truth="43211708"),
        "nm_wrong": _label("unspsc_missing", truth="43211708"),
        "nm_right": _label("unspsc_not_on_list", truth="none"),
        "guess": _label("unspsc_not_on_list", truth="none"),
        "invalid": _label("unspsc_malformed", truth="43211708"),
        "unasked": _label("unspsc_malformed", truth="43211708"),
        "clean": _label(),
    }
    answers = {
        "exact": {"status": "pending", "suggested_value": "43211708", "confidence": 0.9},
        "class": {"status": "pending", "suggested_value": "43211706", "confidence": 0.6},
        "wrong": {"status": "pending", "suggested_value": "44121704", "confidence": 0.9},
        "nm_wrong": {"status": "no_match", "suggested_value": None, "confidence": 0.0},
        "nm_right": {"status": "no_match", "suggested_value": None, "confidence": 0.0},
        "guess": {"status": "pending", "suggested_value": "39101600", "confidence": 0.5},
        "invalid": {"status": "invalid", "suggested_value": None, "confidence": None},
    }
    flagged = {(e, "unspsc_missing") for e in labels if e not in ("unasked", "clean")}
    u = evals.score_unspsc(labels, answers, flagged)
    assert {i["eval_id"]: i["outcome"] for i in u["items"]} == {
        "exact": "exact", "class": "class_only", "wrong": "wrong", "nm_wrong": "no_match_wrong",
        "nm_right": "no_match_correct", "guess": "code_when_none", "invalid": "invalid", "unasked": "not_asked"}
    assert u["labelled"] == 8 and u["with_code"] == 6 and u["no_code_fits"] == 2
    assert u["top1_8digit"] == {"correct": 1, "of": 6, "rate": round(1 / 6, 4)}
    assert u["top1_6digit"]["correct"] == 2
    assert u["no_match_correct"]["correct"] == 1 and u["code_when_none"]["count"] == 1
    assert u["overall_correct"]["correct"] == 2
    buckets = {b["bucket"]: (b["answers"], b["correct"]) for b in u["by_confidence"]}
    assert buckets == {"0.00-0.49": (2, 1), "0.50-0.79": (2, 0), "0.80-1.00": (2, 1)}


# --- running on the real set -----------------------------------------------------------------


def _stable(result):
    return {k: v for k, v in result.items() if k not in ("run_at", "commit", "uncommitted_changes")}


def test_a_baseline_run_is_deterministic_and_covers_every_label():
    first = evals.run("tuning", BaselineProvider)
    second = evals.run("tuning", BaselineProvider)
    assert _stable(first) == _stable(second)
    assert first["dataset"] == "synthetic" and first["items"] == len(evals.load_labels("tuning"))
    assert first["provider"] == "baseline" and first["model"] == BaselineProvider.model
    # every error rule is measured on the set
    assert all(m["expected"] > 0 for m in first["rules"].values())


def test_the_eval_uses_the_app_path_so_only_flagged_codes_are_sent_to_the_provider():
    provider = FakeProvider(unspsc=code("43211708"))
    result = evals.run("tuning", lambda: provider)
    flagged_codes = sum(1 for r in evals.load_labels("tuning").values()
                        if any(c.startswith("unspsc_") for c in r["expected"]))
    assert len(provider.calls) == flagged_codes  # the rules catch every planted code problem
    assert all(kind == "unspsc" for kind, _ in provider.calls)
    assert result["unspsc"]["outcomes"].get("not_asked", 0) == 0


def test_the_held_out_set_runs_once_per_setup_unless_a_reason_is_given():
    results = {"runs": []}
    provider = BaselineProvider()
    evals.check_test_guard(results, provider, None)  # first run is fine
    evals.record(results, {"split": "test", "provider": "baseline", "model": provider.model,
                           "prompt_version": provider.unspsc_prompt_version, "run_at": "2027-01-01T00:00:00+00:00"})
    with pytest.raises(evals.EvalError, match="already run"):
        evals.check_test_guard(results, provider, None)
    with pytest.raises(evals.EvalError):
        evals.check_test_guard(results, provider, "   ")
    evals.check_test_guard(results, provider, "fixed a scoring bug")  # allowed, and recorded by record()
    evals.check_test_guard(results, FakeProvider(), None)  # another provider has its own single run
    evals.check_test_guard({"runs": [{**results["runs"][0], "split": "tuning"}]}, provider, None)


def test_report_is_labelled_synthetic_and_says_when_a_target_is_missed():
    result = evals.run("tuning", BaselineProvider)
    result["split"] = "test"
    result["rules"]["price_outlier"]["target_met"] = False
    text = evals.render({"runs": [result]})
    assert "Synthetic eval set" in text
    assert "**missed**" in text
    shown = evals.for_metrics({"runs": [result]})
    assert shown["items"] == result["items"] and shown["unspsc"]["top1_8digit"] == result["unspsc"]["top1_8digit"]
    assert evals.for_metrics({"runs": []}) is None


# --- paid providers --------------------------------------------------------------------------


def test_a_paid_eval_needs_the_main_database_and_a_confirmed_estimate(tmp_path):
    main_db = str(tmp_path / "main.db")
    Database(main_db)
    provider = PaidFake(worst="0.001", unspsc=code("43211708"))
    with pytest.raises(evals.EvalError, match="main database"):
        evals.run("tuning", lambda: provider)
    with pytest.raises(suggestions.ConfirmationRequired):
        evals.run("tuning", lambda: provider, None, main_db)
    assert provider.calls == []
    with Database(main_db).connect() as conn:
        assert costs.spent_usd(conn) == 0


def test_a_confirmed_paid_eval_is_charged_to_the_main_budget_once(tmp_path):
    main_db = str(tmp_path / "main.db")
    Database(main_db)
    provider = PaidFake(worst="0.001", usage=(100, 10), unspsc=code("43211708"))
    try:
        evals.run("tuning", lambda: provider, "0.000001", main_db)
    except suggestions.ConfirmationRequired as exc:
        estimate = exc.preview["estimated_max_cost_usd"]
    result = evals.run("tuning", lambda: provider, estimate, main_db)
    calls = len(provider.calls)
    assert calls == result["suggestion_run"]["requested"] > 0
    with Database(main_db).connect() as conn:
        spent = costs.spent_usd(conn)
    assert spent == Decimal("0.12") * calls  # $0.10 input + $0.02 output per call, at the fake's prices
    assert result["spend_carried_to_main_db"]["imported"] == calls
    usage = result["llm_calls"]
    assert usage["calls"] == calls and usage["outcomes"] == {"ok": calls}
    assert (usage["input_tokens"], usage["output_tokens"]) == (100 * calls, 10 * calls)
    assert Decimal(usage["estimated_cost_usd"]) == Decimal("0.12") * calls


def test_calls_seeded_from_the_main_database_are_not_counted_as_this_runs(tmp_path):
    main_db = str(tmp_path / "main.db")
    Database(main_db)
    provider = PaidFake(worst="0.001", usage=(10, 1), unspsc=code("43211708"))  # $0.012 a call
    with pytest.raises(suggestions.ConfirmationRequired) as exc:
        evals.run("tuning", lambda: provider, None, main_db)
    estimate = exc.value.preview["estimated_max_cost_usd"]
    first = evals.run("tuning", lambda: provider, estimate, main_db)
    second = evals.run("tuning", lambda: provider, estimate, main_db)  # main db now holds the first run's calls
    assert second["llm_calls"]["calls"] == first["llm_calls"]["calls"] > 0
    assert second["suggestion_run"]["budget_stopped"] is False


# --- the changes made while tuning (each came from a tuning-set failure) ----------------------


@pytest.mark.parametrize("description, expected", [
    ("Stapler, 20 sheets", []),                                      # short but clear
    ("USB wired mouse", []),
    ("Stapler", ["fewer than 3 words"]),
    ("Ntbk 15.6in i5 8GB 256SSD", ["abbreviations (Ntbk)"]),          # vowel-less mixed-case word
    ("Copy paper, A4, 80 gsm, 500 sheets", []),                      # units are not abbreviations
    ("Flatbed scanner, 4800 dpi, USB", []),
    ("Rhythm sticks, pair, maple", []),                              # y counts as a vowel
])
def test_readability_after_tuning(description, expected):
    assert readability_problems(description) == expected


def test_dozen_is_a_pack_quantity():
    assert find_pack_quantity("Wooden pencils, HB, dozen") == "dozen"
    assert find_pack_quantity("Pencils, HB") is None


@pytest.mark.parametrize("description, expected", [
    ("Cordless optical pointing device", "43211708"),
    ("27 inch IPS screen", "43211902"),
    ("Touchscreen monitor, 15.6 inch", "43211903"),
    ("Laser printer cartridge, black", "44103103"),
    ("Mouse pad, fabric", None),                                     # an accessory, not a mouse
    ("Monitor arm, dual", None),
    ("Desk lamp, LED", None),                                        # a fixture, not a bulb
    ("LED tube, 4 ft, T8", "39101600"),
])
def test_baseline_keywords_after_tuning(description, expected):
    from app.providers.base import CodeOption, ItemContext
    from app.config import default_rule_config
    config = default_rule_config()
    options = [CodeOption(c, config.unspsc_title(c)) for c in sorted(config.accepted_unspsc)]
    item = ItemContext(description=description, short_name="", manufacturer="", manufacturer_part_id="",
                       uom="EA", current_unspsc_code="")
    assert BaselineProvider().suggest_unspsc(item, options).value == expected


def test_the_llm_must_beat_the_baseline_on_both_measures():
    def run(codes, nones, provider="baseline"):
        return {"provider": provider, "model": provider, "split": "test",
                "unspsc": {"top1_8digit": {"correct": codes}, "no_match_correct": {"correct": nones}}}
    base = run(9, 6)
    assert evals.verdict(base, run(13, 6))["target_met"] is False        # a tie is not a win
    assert evals.verdict(base, run(10, 7))["target_met"] is True
    assert evals.verdict(base, run(13, 5)) == {"beats_on_codes": True, "beats_on_no_match": False,
                                               "target_met": False}


def test_the_report_shows_an_llm_run_beside_the_baseline_with_cost_per_correct_answer():
    base = evals.run("tuning", BaselineProvider)
    base["split"] = "test"
    llm = {**base, "provider": "claude", "model": "claude-haiku-5-5", "prompt_version": "unspsc-v1",
           "llm_calls": {"calls": 20, "outcomes": {"ok": 19, "timeout": 1}, "input_tokens": 40000,
                         "output_tokens": 2000, "charged_usd": "0.005000", "errors": ["Claude request timed out"]}}
    text = evals.render({"runs": [base, llm]})
    assert "### Baseline against claude-haiku-5-5" in text
    assert "20 (1 failed)" in text and "$0.005000" in text
    correct = base["unspsc"]["overall_correct"]["correct"]
    assert evals._cost_per_correct(llm) == f"${costs.money(Decimal('0.005') / correct)}"
    assert "**PRD target (the LLM must beat the baseline on both): not met.**" in text  # same answers: a tie
    assert "small sample" in text and "not blind" in text
    assert "Failed calls: Claude request timed out" in text
    assert [c["model"] for c in evals.for_metrics({"runs": [base, llm]})["compare"]] == ["claude-haiku-5-5"]
