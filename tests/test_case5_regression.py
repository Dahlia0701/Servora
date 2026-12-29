"""Regression for live LLM misclassifying rejected alternatives."""
import pytest
from extract import Extractor, CustomerDetails
from graph import build_graph, start_run, resume_run
from rag import FAQ
from conftest import DAY

@pytest.mark.parametrize("bad_flags", [
    {"not_home": True}, {"wants_cancel": True},
    {"not_home": True, "wants_cancel": True, "preferred_slot": "16-18"},
])
def test_declining_alternative_cannot_release_booking(store, bad_flags):
    old = store.active_slot(6)
    offline = Extractor(offline=True)
    def extract(text):
        if text == "No, none of those slots work":
            return CustomerDetails(**bad_flags), None
        return offline(text)
    replies = iter(["3", "My AC isn't cooling, near the school, 09-11.",
                    "No, none of those slots work"])
    graph = build_graph(store, extract, FAQ(offline=True),
                        read=lambda _: next(replies), say=lambda _: None)
    result, config = start_run(graph, 6, "case5-regression")
    assert result["__interrupt__"]
    assert store.active_slot(6)["id"] == old["id"]
    result = resume_run(graph, config, "defer")
    assert result["outcome"] == "human_review"
    assert store.visit(6)["status"] == "booked"
    assert store.active_slot(6)["id"] == old["id"]
    assert len(store.schedule(DAY)) == 10

def test_llm_unavailability_flag_without_evidence_cannot_release_booking(store):
    old = store.active_slot(6)
    replies = iter(["1", "I am not sure about the time"])
    graph = build_graph(store, lambda _: (CustomerDetails(not_home=True),None),
                        FAQ(offline=True), read=lambda _:next(replies),say=lambda _:None)
    result,config=start_run(graph,6,"uncertain-unavailability")
    assert result["__interrupt__"]
    assert store.active_slot(6)["id"] == old["id"]
    result=resume_run(graph,config,"defer")
    assert result["needs_human"]
