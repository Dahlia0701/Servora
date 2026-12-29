"""LangGraph controls the workflow; only Store methods change bookings."""
from typing import TypedDict
from uuid import uuid4
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import interrupt, Command
from config import SLOTS
from extract import safety_flags

MENU = "Press 1 to confirm tomorrow’s visit, 2 to cancel, 3 to reschedule."


class State(TypedDict, total=False):
    visit_id: int
    run_id: str
    keypress: str
    attempts: int
    detail_attempts: int
    messages: list[dict]
    extracted: dict
    outcome: str
    reason: str
    needs_human: bool
    route: str
    mode: str
    prompt: str
    error: str | None
    human_choice: str
    not_home_handled: bool
    full_slot_offered: bool


def build_graph(store, extractor, faq, read=input, say=print):
    def speak(s,text):
        say(text)
        return [*s.get("messages",[]),{"role":"agent","text":text}]

    def ask(s,stage,prompt):
        messages = speak(s,prompt)
        value = read("> ")
        raw = None if value is None or str(value).strip().upper() in ("","NO_ANSWER") else str(value).strip()
        kind = "no_answer" if raw is None else ("invalid_key" if stage=="calling" and raw not in ("1","2","3")
                and not (safety_flags(raw)["do_not_call"] or safety_flags(raw)["urgent"]) else "reply")
        store.response(s["run_id"],s["visit_id"],len(messages),stage,raw,kind)
        return raw,[*messages,{"role":"customer","text":raw,"type":kind}]

    def handoff(reason, outcome="human_review"):
        return dict(route="prepare_handoff",needs_human=True,reason=reason,outcome=outcome)

    def check_do_not_call(s):
        record = store.visit(s["visit_id"])
        if record["do_not_call"]:
            return handoff("Existing do-not-call flag; no customer contact attempted","do_not_call")
        return {"route":"calling_agent"}

    def calling_agent(s):
        raw,messages = ask(s,"calling",MENU)
        attempts = s.get("attempts",0)+1
        update = {"attempts":attempts,"messages":messages,"keypress":raw or ""}
        if raw:
            flags = safety_flags(raw)
            if flags["do_not_call"] or flags["urgent"]:
                return {**update,"extracted":flags,"route":"decision_agent"}
        if raw == "2":
            return {**update,"mode":"cancel","route":"decision_agent"}
        if raw in ("1","3"):
            msg = "Thank you. We will confirm the details." if raw=="1" else "We can check alternative slots."
            update["messages"] = speak(update,msg)
            return {**update,"mode":"confirm" if raw=="1" else "reschedule","route":"detail_agent"}
        response = "No answer recorded." if raw is None else "Invalid key. Please select 1, 2 or 3."
        update["messages"] = speak(update,response)
        if attempts >= 2:
            return {**update,**handoff("No valid call response after two attempts; original booking retained")}
        return {**update,"route":"calling_agent"}

    def detail_agent(s):
        prompt = s.get("prompt") or "Please tell us your appliance problem, nearby landmark and preferred time slot (09-11, 11-13, 14-16, 16-18). Hindi or English is fine."
        raw,messages = ask(s,"details",prompt)
        n = s.get("detail_attempts",0)+1
        if raw is None:
            return {"messages":messages,"detail_attempts":n,**handoff("No answer during detail collection; no further scheduling change")}
        details,error = extractor(raw)
        fresh = details.model_dump()
        store.log("extractions",f'{s["run_id"]}:extract:{n}',dict(run_id=s["run_id"],
                  visit_id=s["visit_id"],input=raw,extracted=fresh,error=error))
        merged = dict(s.get("extracted",{}))
        # Preserve known facts, but reset turn-specific flags/questions.
        for k in ("appliance","problem","landmark","preferred_slot"):
            if fresh[k] is not None:
                merged[k] = fresh[k]
        for k in ("urgent","do_not_call","wants_cancel","question","unclear","language","not_home"):
            merged[k] = fresh[k]
        if fresh["unclear"]:
            merged["preferred_slot"] = None
        return {"messages":messages,"detail_attempts":n,"extracted":merged,"error":error,
                "prompt":"","route":"decision_agent"}

    def decision_agent(s):
        d = s.get("extracted",{})
        visit = s["visit_id"]
        if d.get("do_not_call"):
            store.opt_out(visit)
            return {**handoff("Customer opted out; future calls blocked and existing booking requires human review","do_not_call"),
                    "messages":speak(s,"We will not call you again.")}
        if d.get("urgent"):
            return {**handoff("Potential appliance hazard requires urgent human review","urgent"),
                    "messages":speak(s,"This may be a safety concern. Stop using the appliance and seek qualified help.")}
        # Declining an offered alternative does not authorize releasing the
        # existing booking, even when the LLM incorrectly flags cancellation
        # or unavailability. Safety and opt-out checks above still take priority.
        latest_reply = next(
            (m.get("text") or "" for m in reversed(s.get("messages", []))
             if m.get("role") == "customer"), ""
        ).casefold()

        declines_alternatives = any(
            phrase in latest_reply
            for phrase in (
                "none of those slots", "none of these slots", "none of the slots",
                "none of them", "no slot works", "no alternative works",
                "neither of those", "neither of these", "koi bhi slot nahi",
                "कोई भी स्लॉट नहीं",
            )
        ) or latest_reply.strip(" .!?") in ("no", "decline", "no thanks")

        if s.get("full_slot_offered") and declines_alternatives:
            return handoff(
                "Requested slot is full; alternative slots declined; "
                "original booking retained if active"
            )

        # An LLM flag alone is not enough to release a reservation.
        # If the raw reply does not explicitly indicate unavailability,
        # preserve the booking and let a human resolve the ambiguity.
        if (d.get("not_home") and not safety_flags(latest_reply)["not_home"]
                and s.get("mode") != "cancel"):
            return handoff(
                "Customer availability is uncertain; "
                "original booking retained if active for human review"
            )

        if d.get("wants_cancel") or s.get("mode")=="cancel":
            store.release(visit,"cancelled","Customer explicitly cancelled")
            return {"route":"save","outcome":"cancelled","reason":"Customer explicitly cancelled; slot released",
                    "messages":speak(s,"Your visit has been cancelled.")}
        if d.get("not_home") and not s.get("not_home_handled"):
            store.release(visit,"pending_reschedule","Customer unavailable at original time")
            d = {**d,"not_home":False,"preferred_slot":None}
            return {"extracted":d,"mode":"reschedule","not_home_handled":True,"route":"detail_agent",
                    "prompt":"Your original slot is released. Which new time works? 09-11, 11-13, 14-16 or 16-18?"}
        if s.get("error"):
            return handoff("Structured extraction failed after two attempts; human review required")
        if d.get("question"):
            return {"route":"rag_answer"}
        if s.get("detail_attempts",0) >= 4 and (d.get("unclear") or not all(d.get(k) for k in ("appliance","problem","landmark","preferred_slot"))):
            return handoff("Required details remain unclear after follow-up")
        if d.get("unclear") or not d.get("preferred_slot"):
            if s.get("detail_attempts",0)>=2:
                return handoff("Requested slot full; alternative not accepted; original booking retained if active" if s.get("full_slot_offered") else "Preferred time remains unclear after clarification")
            return {"route":"detail_agent","prompt":"Please choose an exact slot: 09-11, 11-13, 14-16 or 16-18."}
        # Availability can be checked before requesting remaining details.
        day = store.visit(visit)["visit_date"]
        preferred = d["preferred_slot"]
        if preferred not in {slot for _,slot in store.available(day,visit)}:
            options = sorted({slot for _,slot in store.available(day,visit)},key=SLOTS.index)
            if s.get("detail_attempts",0)>=2 or not options:
                return handoff("Requested slot is full and no alternative accepted; original booking retained if active")
            return {"route":"detail_agent","full_slot_offered":True,"prompt":"Requested slot is full. Available: "+", ".join(options)+". Please choose or decline."}
        if not all(d.get(k) for k in ("appliance","problem","landmark")):
            return {"route":"detail_agent","prompt":"Please provide appliance, problem and nearby landmark; include only missing details."}
        store.save_details(visit,d)
        old = store.active_slot(visit)
        if old and old["slot"]==preferred:
            ok = store.confirm(visit)
            outcome = "confirmed"
        else:
            ok = store.move(visit,preferred)
            outcome = "rescheduled"
        if not ok:
            return handoff("Slot changed or became unavailable during booking; transaction protected original slot")
        return {"route":"save","outcome":outcome,"reason":f"Customer details collected and slot {preferred} reserved",
                "messages":speak(s,f"Your visit is booked for {preferred}.")}

    def rag_answer(s):
        d = dict(s["extracted"])
        answer = faq.answer(d["question"])
        messages = speak(s,answer.answer)
        store.log("decision_logs",f'{s["run_id"]}:faq:{s["detail_attempts"]}',
                  dict(run_id=s["run_id"],visit_id=s["visit_id"],outcome="faq_answer",
                       reason=answer.answer,source_id=answer.source_id,needs_human=not answer.found))
        d["question"] = None
        if not answer.found:
            return {"messages":messages,"extracted":d,**handoff("FAQ lacks a grounded answer; human support required")}
        if s.get("detail_attempts",0)>=4:
            return {"messages":messages,"extracted":d,**handoff("Detail collection incomplete after repeated FAQ questions")}
        return {"messages":messages,"extracted":d,"route":"detail_agent","prompt":"Please continue with your visit details."}

    def prepare_handoff(s):
        store.log("decision_logs",f'{s["run_id"]}:handoff',dict(run_id=s["run_id"],visit_id=s["visit_id"],
                  outcome=s["outcome"],reason=s["reason"],needs_human=True,status="pending",kind="handoff"))
        return {"route":"human_review"}

    def human_review(s):
        # The node restarts when resumed; do not write or perform side effects before interrupt.
        choice = interrupt({"visit_id":s["visit_id"],"reason":s["reason"],"outcome":s["outcome"],
                            "choices":["acknowledge","defer"]})
        choice = str(choice).strip().lower()
        if choice not in ("acknowledge","defer"):
            choice = "defer"
        return {"human_choice":choice,"route":"save"}

    def save(s):
        doc = dict(run_id=s["run_id"],visit_id=s["visit_id"],outcome=s["outcome"],
                   reason=s["reason"],needs_human=s.get("needs_human",False),
                   human_choice=s.get("human_choice"),
                   status="reviewed" if s.get("human_choice")=="acknowledge" else
                   ("pending" if s.get("needs_human") else "complete"))
        store.log("decision_logs",f'{s["run_id"]}:final',doc)
        if s.get("needs_human"):
            store.log("decision_logs",f'{s["run_id"]}:handoff',{**doc,"kind":"handoff"})
        store.log("transcripts",f'{s["run_id"]}:summary',dict(run_id=s["run_id"],visit_id=s["visit_id"],messages=s.get("messages",[])))
        return {"route":"end"}

    builder = StateGraph(State)
    nodes = [check_do_not_call,calling_agent,detail_agent,decision_agent,rag_answer,prepare_handoff,human_review,save]
    for node in nodes:
        builder.add_node(node.__name__,node)
    builder.add_edge(START,"check_do_not_call")
    routes = {"check_do_not_call":["calling_agent","prepare_handoff"],
              "calling_agent":["calling_agent","detail_agent","decision_agent","prepare_handoff"],
              "detail_agent":["decision_agent","prepare_handoff"],
              "decision_agent":["detail_agent","rag_answer","save","prepare_handoff"],
              "rag_answer":["detail_agent","prepare_handoff"]}
    for source,targets in routes.items():
        builder.add_conditional_edges(source,lambda state: state["route"],{t:t for t in targets})
    builder.add_edge("prepare_handoff","human_review")
    builder.add_edge("human_review","save")
    builder.add_edge("save",END)
    return builder.compile(checkpointer=InMemorySaver())


def start_run(graph,visit_id,name="call"):
    run_id = uuid4().hex
    config = {"configurable":{"thread_id":f"{visit_id}:{run_id}"},
              "run_name":f"{name}-visit-{visit_id}", "recursion_limit":40}
    initial = dict(visit_id=visit_id,run_id=run_id,attempts=0,detail_attempts=0,
                   messages=[],extracted={},needs_human=False)
    return graph.invoke(initial,config),config


def resume_run(graph,config,choice):
    return graph.invoke(Command(resume=choice),config)
