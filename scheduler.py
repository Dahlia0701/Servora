"""All booking decisions are deterministic and enforced by the relational DB."""
def fill_waiting_list(store, day):
    assignments = []
    with store.transaction():
        store.lock_schedule()
        waiting = store.rows("""SELECT w.* FROM waiting_list w JOIN customers c ON c.id=w.customer_id
                             WHERE w.status='waiting' AND c.do_not_call=FALSE ORDER BY w.priority,w.id""")
        for row in waiting:
            available = store.available(day)
            if not available:
                break
            technician, slot = available[0]
            visit_id = 100 + row["id"]
            reason = "Waitlist priority; available slot reserved tentatively pending confirmation"
            store.sql("INSERT INTO visits VALUES (?,?,?,?,?,?,?)",
                      (visit_id,row["customer_id"],day,row["appliance"],None,None,"tentative"))
            store.insert_slot(visit_id,technician,day,slot,"tentative",reason)
            store.sql("UPDATE waiting_list SET status='tentative' WHERE id=?", (row["id"],))
            assignments.append(dict(visit_id=visit_id,technician_id=technician,slot=slot,
                                    outcome="tentative",reason=reason,needs_human=False))
    for a in assignments:
        store.log("decision_logs",f"waitlist:{day}:{a['visit_id']}",a)
    return assignments
