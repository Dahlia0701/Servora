CREATE TABLE IF NOT EXISTS customers (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    phone TEXT NOT NULL,
    do_not_call BOOLEAN NOT NULL DEFAULT FALSE
);
CREATE TABLE IF NOT EXISTS technicians (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS visits (
    id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    visit_date DATE NOT NULL,
    appliance TEXT,
    problem TEXT,
    landmark TEXT,
    status TEXT NOT NULL CHECK (status IN ('booked','confirmed','cancelled','pending_reschedule','tentative'))
);
CREATE TABLE IF NOT EXISTS waiting_list (
    id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    priority INTEGER NOT NULL,
    appliance TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('waiting','tentative'))
);
CREATE TABLE IF NOT EXISTS call_responses (
    event_id TEXT PRIMARY KEY,
    visit_id INTEGER NOT NULL REFERENCES visits(id),
    run_id TEXT NOT NULL,
    stage TEXT NOT NULL,
    response TEXT,
    response_type TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS schedule (
    id TEXT PRIMARY KEY,
    visit_id INTEGER NOT NULL REFERENCES visits(id),
    technician_id INTEGER NOT NULL REFERENCES technicians(id),
    visit_date DATE NOT NULL,
    slot TEXT NOT NULL CHECK (slot IN ('09-11','11-13','14-16','16-18')),
    status TEXT NOT NULL CHECK (status IN ('booked','tentative','released')),
    reason TEXT NOT NULL
);
-- Both booked and tentative slots are reserved. Released slots are reusable.
CREATE UNIQUE INDEX IF NOT EXISTS unique_active_slot
ON schedule(technician_id, visit_date, slot)
WHERE status IN ('booked', 'tentative');
CREATE UNIQUE INDEX IF NOT EXISTS unique_active_visit
ON schedule(visit_id) WHERE status IN ('booked', 'tentative');
