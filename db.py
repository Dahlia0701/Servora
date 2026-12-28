"""One relational repository; PostgreSQL in production, SQLite for offline tests."""
import sqlite3
from contextlib import contextmanager
from uuid import uuid4
from config import ROOT, SLOTS, env

ACTIVE = "status IN ('booked','tentative')"
SCHEDULE_QUERY = f"""
SELECT s.technician_id, t.name AS technician, s.slot, s.visit_id,
       c.name AS customer, s.status, v.status AS visit_status, s.reason
FROM schedule s JOIN technicians t ON t.id=s.technician_id
JOIN visits v ON v.id=s.visit_id JOIN customers c ON c.id=v.customer_id
WHERE s.visit_date=? AND s.{ACTIVE}
ORDER BY s.technician_id, s.slot
"""


class Store:
    def __init__(self, offline=False, sqlite_path=":memory:"):
        self.offline = offline
        if offline:
            self.conn = sqlite3.connect(sqlite_path)
            self.conn.row_factory = sqlite3.Row
            self.conn.execute("PRAGMA foreign_keys=ON")
            self.documents = {name: {} for name in ("transcripts","extractions","decision_logs")}
            self.integrity_errors = (sqlite3.IntegrityError,)
        else:
            import psycopg
            from psycopg.rows import dict_row
            from pymongo import MongoClient
            self.conn = psycopg.connect(env("DATABASE_URL"), row_factory=dict_row,
                                        connect_timeout=5, autocommit=True)
            self.mongo = MongoClient(env("MONGO_URL"), serverSelectionTimeoutMS=5000)
            self.mongo.admin.command("ping")
            self.mongodb = self.mongo[env("MONGO_DB")]
            self.integrity_errors = (psycopg.IntegrityError,)

    def sql(self, statement, params=()):
        if not self.offline:
            statement = statement.replace("?", "%s")
        return self.conn.execute(statement, params)

    def rows(self, statement, params=()):
        return [dict(row) for row in self.sql(statement, params).fetchall()]

    def one(self, statement, params=()):
        rows = self.rows(statement, params)
        return rows[0] if rows else None

    @contextmanager
    def transaction(self):
        if self.offline:
            with self.conn:
                yield
        else:
            with self.conn.transaction():
                yield

    def initialize(self):
        schema = (ROOT / "schema.sql").read_text()
        if self.offline:
            self.conn.executescript(schema)
        else:
            with self.transaction():
                for statement in schema.split(";"):
                    if statement.strip():
                        self.sql(statement)

    def reset(self):
        """Destructive, only for this project's explicitly selected mock database."""
        with self.transaction():
            for table in ("call_responses","schedule","waiting_list","visits","technicians","customers"):
                self.sql(f"DELETE FROM {table}")
        if self.offline:
            for docs in self.documents.values():
                docs.clear()
        else:
            for name in ("transcripts","extractions","decision_logs"):
                self.mongodb[name].delete_many({})

    def close(self):
        self.conn.close()
        if not self.offline:
            self.mongo.close()

    def log(self, collection, event_id, document):
        doc = {"_id": event_id, **document}
        if self.offline:
            self.documents[collection][event_id] = doc
        else:
            self.mongodb[collection].replace_one({"_id": event_id}, doc, upsert=True)

    def logs(self, collection, **filters):
        if self.offline:
            return [d for d in self.documents[collection].values()
                    if all(d.get(k) == v for k,v in filters.items())]
        return list(self.mongodb[collection].find(filters))

    def response(self, run_id, visit_id, index, stage, response, response_type):
        event_id = f"{run_id}:response:{index}"
        with self.transaction():
            self.sql("""INSERT INTO call_responses(event_id,visit_id,run_id,stage,response,response_type)
                     VALUES (?,?,?,?,?,?) ON CONFLICT(event_id) DO NOTHING""",
                     (event_id,visit_id,run_id,stage,response,response_type))
        self.log("transcripts", event_id, dict(run_id=run_id,visit_id=visit_id,
                  stage=stage,response=response,response_type=response_type))

    def visit(self, visit_id):
        row = self.one("""SELECT v.*, c.name, c.do_not_call FROM visits v
                       JOIN customers c ON c.id=v.customer_id WHERE v.id=?""", (visit_id,))
        if not row:
            raise ValueError(f"Unknown visit {visit_id}; run seed.py first.")
        return row

    def active_slot(self, visit_id):
        return self.one(f"SELECT * FROM schedule WHERE visit_id=? AND {ACTIVE}", (visit_id,))

    def lock_schedule(self):
        # A tiny three-row lock serializes all scheduling transactions in PostgreSQL.
        # The unique indexes remain the final defense against any conflicting insert.
        if not self.offline:
            self.rows("SELECT id FROM technicians ORDER BY id FOR UPDATE")

    def available(self, day, visit_id=None):
        rows = self.rows(f"SELECT technician_id,slot,visit_id FROM schedule WHERE visit_date=? AND {ACTIVE}", (day,))
        occupied = {(r["technician_id"],r["slot"]) for r in rows if r["visit_id"] != visit_id}
        return [(t["id"],s) for s in SLOTS for t in self.rows("SELECT id FROM technicians ORDER BY id")
                if (t["id"],s) not in occupied]

    def insert_slot(self, visit_id, technician, day, slot, status, reason):
        self.sql("INSERT INTO schedule VALUES (?,?,?,?,?,?,?)",
                 (uuid4().hex,visit_id,technician,day,slot,status,reason))

    def save_details(self, visit_id, data):
        with self.transaction():
            self.sql("""UPDATE visits SET appliance=COALESCE(?,appliance),
                     problem=COALESCE(?,problem),landmark=COALESCE(?,landmark) WHERE id=?""",
                     (data.get("appliance"),data.get("problem"),data.get("landmark"),visit_id))

    def confirm(self, visit_id):
        with self.transaction():
            self.lock_schedule()
            row = self.active_slot(visit_id)
            if not row:
                return False
            self.sql("UPDATE schedule SET status='booked', reason=? WHERE id=?",
                     ("Customer confirmed existing slot",row["id"]))
            self.sql("UPDATE visits SET status='confirmed' WHERE id=?", (visit_id,))
            return True

    def release(self, visit_id, status, reason):
        with self.transaction():
            self.lock_schedule()
            self.sql(f"UPDATE schedule SET status='released',reason=? WHERE visit_id=? AND {ACTIVE}", (reason,visit_id))
            self.sql("UPDATE visits SET status=? WHERE id=?", (status,visit_id))

    def opt_out(self, visit_id):
        with self.transaction():
            self.sql("UPDATE customers SET do_not_call=TRUE WHERE id=(SELECT customer_id FROM visits WHERE id=?)", (visit_id,))

    def move(self, visit_id, slot):
        if slot not in SLOTS:
            raise ValueError("Invalid slot")
        try:
            with self.transaction():
                self.lock_schedule()
                visit = self.visit(visit_id)
                old = self.active_slot(visit_id)
                if old and old["slot"] == slot:
                    self.sql("UPDATE schedule SET status='booked',reason=? WHERE id=?", ("Customer confirmed requested slot",old["id"]))
                else:
                    options = [t for t,s in self.available(visit["visit_date"],visit_id) if s == slot]
                    if not options:
                        return False
                    # Both changes are in one transaction; a failed insert rolls back release.
                    self.sql(f"UPDATE schedule SET status='released',reason=? WHERE visit_id=? AND {ACTIVE}", ("Rescheduled",visit_id))
                    self.insert_slot(visit_id,options[0],visit["visit_date"],slot,"booked","Customer requested available slot")
                self.sql("UPDATE visits SET status='confirmed' WHERE id=?", (visit_id,))
                return True
        except self.integrity_errors:
            return False

    def schedule(self, day):
        return self.rows(SCHEDULE_QUERY, (day,))
