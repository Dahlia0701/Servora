"""Run once after adding real keys and starting both database containers."""
import os
from config import load_settings,env
from db import Store
from extract import Extractor
from rag import FAQ


def main():
    load_settings()
    env("GOOGLE_API_KEY")
    store=Store()
    try:
        print("PostgreSQL:",store.one("SELECT current_database() AS db")["db"])
        print("MongoDB:",store.mongo.admin.command("ping")["ok"])
    finally:
        store.close()
    result,error=Extractor()("My washing machine is not spinning, near SBI ATM, 14-16.")
    if error or result.preferred_slot!="14-16" or not result.appliance:
        raise RuntimeError(f"Gemini extraction check failed ({error or 'unexpected output'}); check model access and quota.")
    print("Gemini structured extraction:",result.model_dump_json())
    result=FAQ().answer("What is the visit fee?")
    if not result.found:
        raise RuntimeError("FAQ embedding/retrieval check failed; check embedding model access and quota.")
    print("RAG:",result)
    from langchain_core.tracers.langchain import wait_for_all_tracers
    wait_for_all_tracers()
    if os.getenv("LANGSMITH_TRACING","").lower()=="true":
        from langsmith.run_trees import get_cached_client
        get_cached_client().flush()
        print("Check LangSmith project manually for these traces.")


if __name__=="__main__":
    main()
