import argparse
from config import load_settings, tomorrow
from db import Store


def seed(store, day):
    store.initialize()
    if store.one("SELECT id FROM visits LIMIT 1"):
        if store.one("SELECT id FROM visits WHERE visit_date=? LIMIT 1", (day,)):
            return
        raise ValueError("Mock data is for a different day. Run seed.py --reset for a fresh demo.")
    from config import SLOTS
    with store.transaction():
        for i in range(1,15):
            store.sql("INSERT INTO customers VALUES (?,?,?,FALSE)", (i,f"Mock Customer {i}",f"MOCK-{i:02}"))
        for i in range(1,4):
            store.sql("INSERT INTO technicians VALUES (?,?)", (i,f"Technician {i}"))
        for i in range(1,11):
            store.sql("INSERT INTO visits VALUES (?,?,?,?,?,?,?)", (i,i,day,None,None,None,"booked"))
            slot = SLOTS[(i-1)//3]
            store.insert_slot(i,(i-1)%3+1,day,slot,"booked","Original booking")
        for i in range(1,5):
            store.sql("INSERT INTO waiting_list VALUES (?,?,?,?,?)", (i,i+10,i,"washing machine","waiting"))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--reset",action="store_true",help="Delete this project's mock data and reseed")
    args = p.parse_args()
    load_settings()
    store = Store()
    try:
        store.initialize()
        if args.reset:
            store.reset()
        seed(store,tomorrow())
        print("Ready: 10 visits, 3 technicians, 4 waitlisted customers for",tomorrow())
    finally:
        store.close()
