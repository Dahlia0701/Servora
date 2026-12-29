import pytest
from db import Store
from seed import seed
from scheduler import fill_waiting_list
from conftest import DAY


def test_seed_counts(store):
    assert len(store.rows("SELECT * FROM technicians"))==3
    assert len(store.rows("SELECT * FROM visits"))==10
    assert len(store.rows("SELECT * FROM waiting_list"))==4
    assert len([r for r in store.schedule(DAY) if r["slot"]=="09-11"])==3


def test_duplicate_slot_constraint(store):
    with pytest.raises(store.integrity_errors):
        with store.transaction():
            # Existing active visit 1 owns tech 1, 09-11; new visit has no active slot.
            store.sql("INSERT INTO visits VALUES (?,?,?,?,?,?,?)",(99,11,DAY,None,None,None,"tentative"))
            store.insert_slot(99,1,DAY,"09-11","tentative","conflict")
    assert store.one("SELECT id FROM visits WHERE id=99") is None
    assert len(store.schedule(DAY))==10


def test_failed_reschedule_keeps_original(store,monkeypatch):
    old=store.active_slot(6)
    assert not store.move(6,"09-11")
    assert store.active_slot(6)["id"]==old["id"]
    # Inject a real database unique violation AFTER releasing the original slot.
    real_insert=store.insert_slot
    def conflict(vid,tech,day,slot,status,reason):
        real_insert(vid,1,day,"09-11",status,reason)
    monkeypatch.setattr(store,"insert_slot",conflict)
    assert not store.move(6,"16-18")
    assert store.active_slot(6)["id"]==old["id"]
    assert store.visit(6)["status"]=="booked"


def test_waitlist_priority_and_optout(store):
    with store.transaction():
        store.sql("UPDATE customers SET do_not_call=TRUE WHERE id=11")
    assigned=fill_waiting_list(store,DAY)
    assert [a["visit_id"] for a in assigned]==[102,103]
    assert store.one("SELECT status FROM waiting_list WHERE id=1")["status"]=="waiting"
    assert fill_waiting_list(store,DAY)==[]


def test_response_idempotence(store):
    for _ in range(2):
        store.response("test",1,1,"calling","7","invalid_key")
    assert len(store.rows("SELECT * FROM call_responses"))==1
    assert len(store.logs("transcripts"))==1
