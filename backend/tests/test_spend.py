"""Carrying recorded spend from a temporary database into the main one."""

from decimal import Decimal

import pytest

from app import costs, spend
from app.db import Database


def add_call(db, counted, outcome="ok"):
    with db.connect() as conn:
        conn.execute("INSERT INTO llm_calls (ts, catalog_id, item_id, kind, provider, model, outcome, billing,"
                     " input_tokens, output_tokens, estimated_cost_usd, worst_case_usd, counted_usd)"
                     " VALUES ('t', 1, 7, 'unspsc', 'claude', 'claude-haiku-5-5', ?, 'usage', 2000, 90,"
                     " ?, '0.000700', ?)", (outcome, counted, counted))


def spent(db):
    with db.connect() as conn:
        return costs.spent_usd(conn)


@pytest.fixture(autouse=True)
def budget(monkeypatch):
    monkeypatch.setenv("LLM_BUDGET_USD", "0.50")


def test_import_carries_spend_and_is_idempotent(tmp_path):
    main, temp = Database(str(tmp_path / "main.db")), Database(str(tmp_path / "temp.db"))
    add_call(main, "0.010000")
    add_call(temp, "0.000245")
    add_call(temp, "0.000310", outcome="max_tokens")
    result = costs.import_calls(temp, main)
    assert (result["imported"], result["imported_usd"], result["remaining_usd"]) == (2, "0.000555", "0.489445")
    assert spent(main) == Decimal("0.010555")
    assert costs.import_calls(temp, main)["imported"] == 0                 # second import: nothing new
    assert spent(main) == Decimal("0.010555")
    with main.connect() as conn:
        copied = conn.execute("SELECT catalog_id, item_id, input_tokens, outcome FROM llm_calls WHERE origin IS NOT NULL"
                              " ORDER BY id").fetchall()
    assert [tuple(r) for r in copied] == [(None, None, 2000, "ok"), (None, None, 2000, "max_tokens")]


def test_seeding_a_temporary_database_and_copying_back_never_double_counts(tmp_path):
    main, temp = Database(str(tmp_path / "main.db")), Database(str(tmp_path / "temp.db"))
    add_call(main, "0.100000")
    costs.import_calls(main, temp)                      # seed, so the temporary budget check sees past spend
    assert spent(temp) == Decimal("0.1")
    add_call(temp, "0.002000")                           # the new run
    result = costs.import_calls(temp, main)
    assert (result["imported"], result["skipped"]) == (1, 1)
    assert spent(main) == Decimal("0.102")


def test_every_database_gets_its_own_stable_id(tmp_path):
    a = Database(str(tmp_path / "a.db"))
    with a.connect() as conn:
        first = costs.db_id(conn)
    with Database(str(tmp_path / "a.db")).connect() as conn:     # reopening keeps it
        assert costs.db_id(conn) == first
    with Database(str(tmp_path / "b.db")).connect() as conn:
        assert costs.db_id(conn) != first


def test_the_command_refuses_a_missing_file_or_the_same_database(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(spend, "load_dotenv", lambda *a, **k: None)   # never load a real .env in tests
    main = tmp_path / "main.db"
    Database(str(main))
    monkeypatch.setenv("DATABASE_PATH", str(main))
    assert spend.main([str(tmp_path / "missing.db")]) == 2
    assert spend.main([str(main)]) == 2
    temp = Database(str(tmp_path / "temp.db"))
    add_call(temp, "0.000500")
    assert spend.main([str(tmp_path / "temp.db")]) == 0
    assert "Imported 1 calls ($0.000500)" in capsys.readouterr().out
