"""Display the required SQL query and MongoDB document/query."""
import json
from config import load_settings,tomorrow
from db import Store,SCHEDULE_QUERY
from main import show_schedule

if __name__=="__main__":
    load_settings()
    store=Store()
    try:
        print("PostgreSQL query:",SCHEDULE_QUERY.replace("?","%s"))
        show_schedule(store,tomorrow())
        document=store.mongodb.transcripts.find_one({"messages":{"$exists":True}})
        print("\nOne saved transcript:",json.dumps(document,indent=2,default=str))
        query={"needs_human":True,"status":"pending","kind":"handoff"}
        print("\nMongoDB query: decision_logs.find(",query,")")
        print(json.dumps(list(store.mongodb.decision_logs.find(query)),indent=2,default=str))
    finally:
        store.close()
