import pytest
from extract import Extractor
from rag import FAQ
from graph import build_graph,start_run,resume_run
from main import scenarios
from scheduler import fill_waiting_list
from conftest import DAY


def run(store,case,inject=False):
    replies=iter(case["replies"])
    graph=build_graph(store,Extractor(offline=True,inject_fault=inject),FAQ(offline=True),
                      read=lambda _:next(replies,None),say=lambda _:None)
    result,config=start_run(graph,case["visit_id"],case["id"])
    if result.get("__interrupt__"):
        assert store.logs("decision_logs",kind="handoff",status="pending")
        result=resume_run(graph,config,"defer")
    return result


@pytest.mark.parametrize("case",scenarios(),ids=lambda c:c["id"])
def test_assignment_cases(store,case):
    visit=case["visit_id"]
    before=store.active_slot(visit)
    result=run(store,case)
    assert result["outcome"]==case["outcome"]
    assert result["needs_human"]==case["human"]
    assert bool(store.logs("decision_logs",visit_id=visit,kind="handoff"))==case["human"]
    responses=store.rows("SELECT * FROM call_responses WHERE visit_id=?",(visit,))
    assert len(responses)==len(case["replies"])
    assert sum(r["response_type"]=="no_answer" for r in responses)==case["replies"].count(None)
    assert len(store.logs("transcripts",visit_id=visit))==len(responses)+1
    if case["id"]=="case1":
        assert all(r["response_type"]=="invalid_key" for r in responses)
    if case["id"]=="case3":
        assert store.active_slot(visit) is None
        assert store.visit(visit)["status"]=="pending_reschedule"
    elif case["id"].startswith("normal"):
        assert store.visit(visit)["status"]=="confirmed"
        assert store.visit(visit)["landmark"]==("near SBI ATM" if case["id"]=="normal" else "near the school")
    else:
        assert store.active_slot(visit)["id"]==before["id"]
        assert store.visit(visit)["status"]=="booked"
    if case["id"]=="case5":
        assert "full" in result["reason"]
    if case["id"]=="case6":
        assert store.logs("extractions",visit_id=visit)[0]["extracted"]["urgent"]
    if case["id"]=="case7":
        assert store.logs("decision_logs",visit_id=visit,outcome="faq_answer")[0]["source_id"] is None
    if case["id"]=="case8":
        assert store.visit(visit)["do_not_call"]
        run(store,{"id":"followup","visit_id":visit,"replies":[]})
        assert len(store.rows("SELECT * FROM call_responses WHERE visit_id=?",(visit,)))==1


def test_cancel_releases_and_waitlist_fills(store):
    result=run(store,{"id":"cancel","visit_id":1,"replies":["2"]})
    assert result["outcome"]=="cancelled"
    assert store.visit(1)["status"]=="cancelled"
    assert not store.active_slot(1)
    assignments=fill_waiting_list(store,DAY)
    assert len(assignments)==3
    assert all(store.active_slot(a["visit_id"])["status"]=="tentative" for a in assignments)
    assert len(store.schedule(DAY))==12
    assert fill_waiting_list(store,DAY)==[]


def test_reschedule_success(store):
    old=store.active_slot(5)
    result=run(store,{"id":"move","visit_id":5,"replies":["3","My washing machine is not spinning, near SBI ATM, 16-18."]})
    assert result["outcome"]=="rescheduled"
    assert store.active_slot(5)["slot"]=="16-18"
    assert store.one("SELECT status FROM schedule WHERE id=?",(old["id"],))["status"]=="released"


def test_known_faq_then_confirm(store):
    case={"id":"faq","visit_id":10,"replies":["1","What is the visit fee?",
          "My washing machine is not spinning, near SBI ATM, 16-18."]}
    assert run(store,case)["outcome"]=="confirmed"
    doc=store.logs("decision_logs",outcome="faq_answer")[0]
    assert doc["source_id"]=="visit_fee" and "299" in doc["reason"]


def test_fault_injection_handoff(store):
    result=run(store,{"id":"fault","visit_id":10,"replies":["1","some reply"]},inject=True)
    assert "failed after two attempts" in result["reason"]
    assert store.active_slot(10)
    assert store.logs("extractions")[0]["error"]=="ValidationError"


def test_interrupt_resumes_without_duplicate_writes(store):
    replies=iter(["7","7"])
    graph=build_graph(store,Extractor(True),FAQ(True),read=lambda _:next(replies),say=lambda _:None)
    result,config=start_run(graph,1)
    assert result["__interrupt__"]
    assert len(store.rows("SELECT * FROM call_responses"))==2
    final=resume_run(graph,config,"acknowledge")
    assert final["human_choice"]=="acknowledge"
    assert len(store.rows("SELECT * FROM call_responses"))==2
    assert len(store.logs("decision_logs",kind="handoff"))==1
    assert store.logs("decision_logs",kind="handoff")[0]["status"]=="reviewed"


def test_all_cases_then_final_schedule(store):
    for case in scenarios():
        assert run(store,case)["outcome"]==case["outcome"]
    assert len(fill_waiting_list(store,DAY))==3
    rows=store.schedule(DAY)
    assert len(rows)==12
    assert len({(r["technician_id"],r["slot"]) for r in rows})==12


def test_not_home_accepts_new_slot(store):
    case={"id":"later","visit_id":4,"replies":["1","Actually, I will not be home",
          "My washing machine is not spinning, near SBI ATM, 16-18."]}
    assert run(store,case)["outcome"]=="rescheduled"
    assert store.active_slot(4)["slot"]=="16-18"


def test_full_slot_then_accept_alternative(store):
    case={"id":"alternative","visit_id":6,"replies":["3","My AC isn't cooling, near the school, 09-11.","16-18"]}
    assert run(store,case)["outcome"]=="rescheduled"
    assert store.active_slot(6)["slot"]=="16-18"
    assert store.visit(6)["landmark"]=="near the school"
