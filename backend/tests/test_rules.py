"""Unit tests for the deterministic rules (PRD F2). No database, no HTTP."""

import pytest

from app.config import default_rule_config
from app.rules import DISMISSIBLE_RULES, find_pack_quantity, item_keys, run_rules
from helpers import make_row, priced_rows

CFG = default_rule_config()


def rule_codes(findings, row_index=None):
    return [f.rule_code for f in findings if row_index is None or f.row_index == row_index]


def test_clean_row_has_no_findings():
    assert run_rules([make_row(1)], CFG) == []


def test_rules_are_deterministic():
    rows = [make_row(1), make_row(2, unit_price=""), make_row(3, uom="BOXES"), make_row(1)]
    assert run_rules(rows, CFG) == run_rules(rows, CFG)


# --- missing_required_field -------------------------------------------------

@pytest.mark.parametrize("field", ["supplier_id", "supplier_name", "supplier_part_id", "description",
                                   "unit_price", "currency", "uom"])
def test_blank_required_field_is_one_error(field):
    findings = run_rules([make_row(1, **{field: ""})], CFG)
    assert [(f.rule_code, f.field, f.severity) for f in findings] == [("required_blank", field, "error")]


@pytest.mark.parametrize("price", ["abc", "0", "0.00", "-3", "$1.20", "1,20"])
def test_price_must_be_positive_number(price):
    findings = run_rules([make_row(1, unit_price=price)], CFG)
    assert rule_codes(findings) == ["price_not_positive"]


def test_malformed_currency_is_flagged_and_lowercase_is_accepted():
    assert rule_codes(run_rules([make_row(1, currency="US$")], CFG)) == ["currency_malformed"]
    assert run_rules([make_row(1, currency="usd")], CFG) == []


# --- unspsc_not_accepted ----------------------------------------------------

def test_blank_unspsc_is_reported_once_as_missing():
    findings = run_rules([make_row(1, unspsc_code="")], CFG)
    assert [(f.issue_type, f.rule_code) for f in findings] == [("unspsc_not_accepted", "unspsc_missing")]


@pytest.mark.parametrize("code", ["4412-1704", "4412170", "441217040", "UNSPSC44"])
def test_malformed_unspsc(code):
    assert rule_codes(run_rules([make_row(1, unspsc_code=code)], CFG)) == ["unspsc_malformed"]


def test_real_code_outside_the_list_is_not_accepted_rather_than_invalid():
    # 43211510 is a real UNSPSC commodity (mainframe consoles) that this buyer does not accept.
    [finding] = run_rules([make_row(1, unspsc_code="43211510")], CFG)
    assert finding.rule_code == "unspsc_not_on_list"
    assert finding.severity == "error"
    assert finding.message == "UNSPSC code 43211510 is not in this buyer's accepted list"
    assert "invalid" not in finding.message.lower()


# --- uom_mismatch -----------------------------------------------------------

def test_uom_not_on_accepted_list_is_an_error():
    [finding] = run_rules([make_row(1, uom="BOXES")], CFG)
    assert (finding.rule_code, finding.severity) == ("uom_not_accepted", "error")
    assert "not in this buyer's accepted list" in finding.message


def test_uom_is_case_insensitive():
    assert run_rules([make_row(1, uom="ea")], CFG) == []


@pytest.mark.parametrize("description", [
    "Ballpoint pens, blue, 12/PK",
    "Staples, standard, box of 5000",
    "Markers, chisel tip, 4-pack",
    "Sticky notes 3x3 yellow 12PK",
    "Paper clips, 100 per box",
    "Labels, white, 100 ct",
    "Highlighters, yellow, chisel tip, PK/6",
])
def test_pack_description_with_each_uom_is_a_warning(description):
    [finding] = run_rules([make_row(1, description=description, uom="EA")], CFG)
    assert (finding.rule_code, finding.severity) == ("uom_pack_conflict", "warning")


def test_pack_description_with_pack_uom_is_fine():
    assert run_rules([make_row(1, description="Ballpoint pens, blue, 12/PK", uom="PK")], CFG) == []


def test_single_item_with_pack_uom_is_a_warning():
    [finding] = run_rules([make_row(1, description="Single desk stapler, black", uom="BX")], CFG)
    assert finding.rule_code == "uom_pack_conflict"


@pytest.mark.parametrize("description", ["Stapler 1/PK", "Toner cartridge X200", "Cat 6 cable, 10 ft"])
def test_no_pack_of_more_than_one(description):
    assert find_pack_quantity(description) is None


# --- duplicate_item ---------------------------------------------------------

def test_exact_duplicates_flag_later_rows_only_case_insensitive():
    rows = [make_row(1), make_row(1, supplier_part_id="p-001"), make_row(1)]
    findings = run_rules(rows, CFG)
    dupes = [f for f in findings if f.rule_code == "duplicate_key"]
    assert [f.row_index for f in dupes] == [1, 2]
    assert all(f.severity == "error" and "line 2" in f.message for f in dupes)


def test_item_keys_count_occurrences():
    rows = [make_row(1), make_row(2), make_row(1)]
    assert item_keys(rows) == ["s1|p-001|1", "s1|p-002|1", "s1|p-001|2"]


def test_same_manufacturer_part_under_two_part_ids_is_a_warning():
    rows = [make_row(1, manufacturer_part_id="IW-9"), make_row(2, manufacturer_part_id="iw-9")]
    [finding] = run_rules(rows, CFG)
    assert (finding.row_index, finding.rule_code, finding.severity) == (1, "duplicate_manufacturer_part", "warning")


def test_same_manufacturer_part_from_two_suppliers_is_not_a_duplicate():
    rows = [make_row(1, manufacturer_part_id="IW-9"), make_row(2, supplier_id="S2", manufacturer_part_id="IW-9")]
    assert run_rules(rows, CFG) == []


# --- price_outlier ----------------------------------------------------------

def outliers(rows):
    return [f for f in run_rules(rows, CFG) if f.rule_code == "price_outlier"]


def test_price_far_above_peers_is_flagged():
    [finding] = outliers(priced_rows([1.00, 1.10, 1.20, 1.15, 1.05, 12.00]))
    assert finding.row_index == 5
    assert finding.severity == "warning"
    assert "x the median" in finding.message and "6 comparable items" in finding.message


def test_price_far_below_peers_is_flagged():
    [finding] = outliers(priced_rows([10.00, 10.50, 11.00, 9.50, 10.20, 1.00]))
    assert finding.row_index == 5
    assert "below the median" in finding.message


def test_legitimately_higher_price_is_not_flagged():
    # About 29% above the median: notable, but below the 50% materiality floor.
    assert outliers(priced_rows([1.00, 1.10, 1.20, 1.15, 1.05, 1.45])) == []


def test_fewer_than_five_peers_is_not_evaluated():
    assert outliers(priced_rows([1.00, 1.10, 1.20, 12.00])) == []


def test_mad_zero_falls_back_to_mean_absolute_deviation():
    # Four identical prices: MAD = 0. The fallback scale still catches a 10x price.
    [finding] = outliers(priced_rows([10.00, 10.00, 10.00, 10.00, 100.00]))
    assert finding.row_index == 4


def test_mad_zero_small_difference_is_not_flagged():
    # With MAD = 0 the fallback scale is tiny, so the robust score is high; the 50% floor stops the flag.
    assert outliers(priced_rows([10.00, 10.00, 10.00, 10.00, 12.00])) == []


def test_identical_prices_flag_nothing():
    assert outliers(priced_rows([5.00] * 6)) == []


def test_mixed_uoms_are_never_compared():
    each = priced_rows([1.00, 1.10, 1.20, 1.15, 1.05], uom="EA")
    boxes = priced_rows([48.00, 50.00, 52.00, 49.00, 51.00], start=10, uom="BX",
                        description="Ballpoint pens, blue, box of 50")
    assert outliers(each + boxes) == []


def test_single_box_priced_item_among_each_items_is_not_compared():
    rows = priced_rows([1.00, 1.10, 1.20, 1.15, 1.05]) + [
        make_row(9, unit_price="50.00", uom="BX", description="Ballpoint pens, blue, box of 50")]
    assert outliers(rows) == []


def test_different_unspsc_classes_are_never_compared():
    pens = priced_rows([1.00, 1.10, 1.20, 1.15, 1.05])
    stapler = [make_row(9, unit_price="15.00", unspsc_code="44121615", description="Desk stapler")]
    assert outliers(pens + stapler) == []


def test_exact_duplicate_rows_are_left_out_of_the_peer_group():
    rows = priced_rows([1.00, 1.10, 1.20, 12.00]) + [make_row(4, unit_price="12.00")]
    assert outliers(rows) == []  # 4 peers once the duplicate is excluded


# --- dismissibility ---------------------------------------------------------

def test_only_judgment_based_rules_are_dismissible():
    assert DISMISSIBLE_RULES == {"duplicate_manufacturer_part", "price_outlier", "uom_pack_conflict",
                                 "description_hard_to_read"}
