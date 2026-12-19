-- C1 · PolicyDesk 2004 database. Frozen: change only through the orchestrator.

CREATE TABLE policies (
  id              TEXT PRIMARY KEY,          -- e.g. LSM-2048813
  insured_name    TEXT NOT NULL,
  insured_email   TEXT NOT NULL,
  garaging_street TEXT NOT NULL,
  garaging_city   TEXT NOT NULL,
  garaging_state  TEXT NOT NULL,
  garaging_zip    TEXT NOT NULL,
  effective_date  TEXT NOT NULL,             -- ISO date, policy term start
  premium_cents   INTEGER NOT NULL,          -- 6-month premium
  status          TEXT NOT NULL DEFAULT 'active'
);

CREATE TABLE drivers (
  id            INTEGER PRIMARY KEY,
  policy_id     TEXT NOT NULL REFERENCES policies(id),
  first         TEXT NOT NULL,
  last          TEXT NOT NULL,
  dob           TEXT NOT NULL,
  license_no    TEXT NOT NULL,
  license_state TEXT NOT NULL,
  relation      TEXT NOT NULL               -- self | spouse | child | other
);

CREATE TABLE vehicles (
  id          INTEGER PRIMARY KEY,
  policy_id   TEXT NOT NULL REFERENCES policies(id),
  vin         TEXT NOT NULL,
  year        INTEGER NOT NULL,
  make        TEXT NOT NULL,
  model       TEXT NOT NULL,
  value_cents INTEGER NOT NULL
);

CREATE TABLE endorsements (
  id             TEXT PRIMARY KEY,          -- e.g. END-7731
  policy_id      TEXT NOT NULL REFERENCES policies(id),
  type           TEXT NOT NULL,             -- address | add_driver | remove_driver | replace_vehicle | combined
  effective_date TEXT NOT NULL,
  created_at     TEXT NOT NULL,
  premium_before INTEGER NOT NULL,
  premium_after  INTEGER NOT NULL
);

CREATE TABLE audit_log (
  id          INTEGER PRIMARY KEY,
  ts          TEXT NOT NULL,
  session_id  TEXT NOT NULL,
  table_name  TEXT NOT NULL,
  row_id      TEXT NOT NULL,
  action      TEXT NOT NULL,                -- insert | update | delete
  before_json TEXT,
  after_json  TEXT
);
