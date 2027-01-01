import pytest

from app.text_checks import neutralise_cell, preservation_problem, readability_problems, restore_cell


@pytest.mark.parametrize("description, expected", [
    ("Ballpoint pen, blue ink, medium point", []),
    ("Stapler", ["fewer than 3 words"]),
    ("PEN BALLPOINT BLUE MEDIUM", ["all capitals"]),
    ("Pen, ballpoint, BLK, medium point", ["abbreviations (BLK)"]),
    ("Desk lamp W/ USB charging port", ["abbreviations (W/)"]),
    ("USB-C cable, 2 m, braided", []),  # a short acronym is not "all capitals"
    ("", []),
])
def test_readability(description, expected):
    assert readability_problems(description) == expected


@pytest.mark.parametrize("original, cleaned", [
    ("PEN BALLPT BLK 12/PK", "Ballpoint pen, black, pack of 12"),
    ("Pens 12PK", "Pens, 12-pack"),
    ("Paper A4 500 SHEETS 80GSM", "A4 paper, 500 sheets, 80gsm"),
    ("Toner CF-226A BLK", "Black toner cartridge CF-226A"),
    ('Monitor 24" LED', "LED monitor, 24 inch"),
])
def test_preservation_accepts_rewrites_that_keep_every_fact(original, cleaned):
    assert preservation_problem(original, cleaned) is None


@pytest.mark.parametrize("original, cleaned", [
    ("PEN BALLPT BLK 12/PK", "Ballpoint pen, black, pack of 10"),
    ("PEN BALLPT BLK 12/PK", "Ballpoint pen, black, box of 12"),
    ("PEN BALLPT BLK 12/PK", "Ballpoint pen, black"),
    ("Toner CF-226A BLK", "Black toner cartridge CF-226X"),
    ("Toner BLK", "Black toner cartridge, 2 pack"),
])
def test_preservation_rejects_changed_or_invented_facts(original, cleaned):
    assert preservation_problem(original, cleaned) is not None


@pytest.mark.parametrize("value, exported", [
    ("=1+1", "'=1+1"),
    ("+Plus Ltd", "'+Plus Ltd"),
    ("-ABC", "'-ABC"),
    ("@cmd", "'@cmd"),
    ("-3", "-3"),
    ("+15", "+15"),
    ("-0.5", "-0.5"),
    ("Pen", "Pen"),
    ("", ""),
    ("'Tis", "'Tis"),
])
def test_neutralise_and_restore_round_trip(value, exported):
    assert neutralise_cell(value) == exported
    assert restore_cell(exported) == value
