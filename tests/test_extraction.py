import json
import pytest
from extract import CustomerDetails,Extractor,extract_attempt,safety_flags
from rag import FAQ
from config import ROOT
from pydantic import ValidationError

def test_ten_samples_are_valid():
    lines=(ROOT/"data/samples.jsonl").read_text().splitlines()
    assert len(lines)==10
    for line in lines:
        row=json.loads(line)
        assert CustomerDetails.model_validate(row["output"]).model_dump()==row["output"]

@pytest.mark.parametrize("text",["burning smell","धुआँ","gas leak","jalne ki smell"])
def test_safety_guard_even_when_model_fails(text):
    result,error=Extractor(True,inject_fault=True)(text)
    assert result.urgent and error is None

def test_vague_slot_not_guessed():
    result,error=Extractor(True)("Come sometime after lunch, maybe")
    assert result.unclear and result.preferred_slot is None and error is None

def test_fault_raises_at_traced_boundary():
    with pytest.raises(ValidationError):
        extract_attempt(None,"test",True)

def test_faq_refuses_unknown():
    faq=FAQ(True)
    assert not faq.answer("How much will the repair cost?").found
    assert not faq.answer("What is the CEO's home address?").found
    answer=faq.answer("What is the visit fee?")
    assert answer.found and answer.source_id=="visit_fee" and "299" in answer.answer
