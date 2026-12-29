"""CLI entry point. No real calls are placed; all customer data is mock."""
import argparse
import json
import os
from config import ROOT, load_settings, tomorrow
from db import Store
from seed import seed
from extract import Extractor, extract_attempt
from rag import FAQ
from graph import build_graph, start_run, resume_run
from scheduler import fill_waiting_list


def scenarios():
    return json.loads((ROOT/"data/scenarios.json").read_text())


def show_schedule(store,day):
    print("\nTomorrow's active schedule:")
    for row in store.schedule(day):
        print(f'{row["technician"]} | {row["slot"]} | visit {row["visit_id"]} | '
              f'{row["customer"]} | {row["status"]} / {row["visit_status"]} | {row["reason"]}')


def scripted_reader(replies):
    iterator = iter(replies)
    def read(_):
        raw = next(iterator,None)
        print("Customer:",raw if raw is not None else "[no answer]")
        return raw
    return read


def run_visit(store,extractor,faq,visit_id,name="interactive",replies=None,quiet=False):
    read = input if replies is None else scripted_reader(replies)
    graph = build_graph(store,extractor,faq,read=read,say=(lambda _:None) if quiet else print)
    result,config = start_run(graph,visit_id,name)
    if result.get("__interrupt__"):
        request = result["__interrupt__"][0].value
        print("HUMAN HANDOFF:",request)
        # Scripted scenarios defer, honestly recording that a case still requires human action.
        choice = "defer" if replies is not None else input("Human: acknowledge or defer? ")
        result = resume_run(graph,config,choice)
    print("Outcome:",result["outcome"],"|",result["reason"])
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline",action="store_true",help="Real graph + SQLite + fixture extraction; no external services")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--scenario",choices=["all",*[s["id"] for s in scenarios()]])
    group.add_argument("--visit",type=int,help="Interactive call for a visit")
    group.add_argument("--batch",action="store_true",help="Interactive calls for all original visits then finalize")
    group.add_argument("--finalize",action="store_true",help="Fill waiting list after calls and print schedule")
    group.add_argument("--failed-trace",action="store_true",help="Intentionally raise a validation error for a red LangSmith trace")
    parser.add_argument("--reset",action="store_true",help="Reset this project's mock DB before a demo")
    args = parser.parse_args()
    load_settings(args.offline)
    if args.failed_trace:
        # Uncaught error outside graph produces a visibly failed top-level trace.
        try:
            extract_attempt(None,"deliberately invalid test output",True)
        finally:
            from langchain_core.tracers.langchain import wait_for_all_tracers
            wait_for_all_tracers()
            # traceable uses the default client; flush background tracing before exit.
            if os.getenv("LANGSMITH_TRACING","").lower()=="true":
                from langsmith.run_trees import get_cached_client
                get_cached_client().flush()
        return
    store = Store(offline=args.offline)
    day = tomorrow()
    try:
        store.initialize()
        if args.reset:
            store.reset()
        seed(store,day)
        if args.finalize:
            if args.offline:
                print("Offline runs are ephemeral; use --offline --scenario all to finalize after calls.")
                return
            fill_waiting_list(store,day)
        else:
            extractor = Extractor(offline=args.offline)
            faq = FAQ(offline=args.offline)
            if args.scenario:
                selected = [s for s in scenarios() if args.scenario in ("all",s["id"])]
                for s in selected:
                    print(f'\n=== {s["id"]}: {s["description"]} ===')
                    run_visit(store,extractor,faq,s["visit_id"],s["id"],s["replies"])
                if args.scenario=="all":
                    print("\nWaitlist assignments:",fill_waiting_list(store,day))
            elif args.batch:
                for row in store.rows("SELECT id FROM visits WHERE id<=10 AND visit_date=? AND status IN ('booked','confirmed','pending_reschedule') ORDER BY id",(day,)):
                    run_visit(store,extractor,faq,row["id"])
                fill_waiting_list(store,day)
            else:
                run_visit(store,extractor,faq,args.visit or 1)
        show_schedule(store,day)
    finally:
        store.close()
        from langchain_core.tracers.langchain import wait_for_all_tracers
        wait_for_all_tracers()
        if not args.offline and os.getenv("LANGSMITH_TRACING","").lower()=="true":
            from langsmith.run_trees import get_cached_client
            get_cached_client().flush()


if __name__=="__main__":
    main()
