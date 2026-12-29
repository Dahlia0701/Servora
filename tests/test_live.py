"""Optional real DB tests. Never reset the normal application database."""
import os
import pytest
from psycopg.conninfo import conninfo_to_dict
from db import Store
from seed import seed
from main import scenarios
from test_cases import run
from scheduler import fill_waiting_list
from conftest import DAY

pytestmark=pytest.mark.live


@pytest.fixture
def live_store(monkeypatch):
    url=os.getenv("REPAIR_TEST_DATABASE_URL")
    mongo_url=os.getenv("REPAIR_TEST_MONGO_URL")
    mongo_db=os.getenv("REPAIR_TEST_MONGO_DB")
    if not all((url,mongo_url,mongo_db)):
        pytest.skip("Set the three REPAIR_TEST_* variables for dedicated test databases")
    if not conninfo_to_dict(url).get("dbname","").endswith("_test") or not mongo_db.endswith("_test"):
        pytest.fail("Refusing to reset a database whose name does not end in _test")
    monkeypatch.setenv("DATABASE_URL",url)
    monkeypatch.setenv("MONGO_URL",mongo_url)
    monkeypatch.setenv("MONGO_DB",mongo_db)
    db=Store()
    try:
        db.initialize()
        db.reset()
        seed(db,DAY)
        yield db
    finally:
        db.reset()
        db.close()


def test_live_graph_and_databases(live_store):
    for case in scenarios():
        result=run(live_store,case)
        assert result["outcome"]==case["outcome"]
        assert result["needs_human"]==case["human"]
        assert len(live_store.rows("SELECT * FROM call_responses WHERE visit_id=?",(case["visit_id"],)))==len(case["replies"])
    assert live_store.visit(4)["status"]=="pending_reschedule"
    assert live_store.visit(9)["do_not_call"]
    assert live_store.mongodb.decision_logs.count_documents({"kind":"handoff","needs_human":True})==8
    assert live_store.mongodb.transcripts.find_one({"messages":{"$exists":True}})
    assert len(fill_waiting_list(live_store,DAY))==3
    assert len(live_store.schedule(DAY))==12


def test_live_uniqueness_and_rollback(live_store,monkeypatch):
    original=live_store.active_slot(6)
    with pytest.raises(live_store.integrity_errors):
        with live_store.transaction():
            live_store.sql("INSERT INTO visits VALUES (?,?,?,?,?,?,?)",(99,11,DAY,None,None,None,"tentative"))
            live_store.insert_slot(99,1,DAY,"09-11","tentative","conflicting slot")
    assert live_store.one("SELECT id FROM visits WHERE id=99") is None
    real_insert=live_store.insert_slot
    monkeypatch.setattr(live_store,"insert_slot",lambda vid,t,d,s,st,r: real_insert(vid,1,d,"09-11",st,r))
    assert not live_store.move(6,"16-18")
    assert live_store.active_slot(6)["id"]==original["id"]
