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
  term_start      TEXT NOT NULL DEFAULT '',  -- ISO date, start of the current 6-month term
  term_end        TEXT NOT NULL DEFAULT '',  -- ISO date, term_start + 6 months
  mailing_street  TEXT NOT NULL DEFAULT '',  -- mailing address; '' = same as garaging
  mailing_city    TEXT NOT NULL DEFAULT '',
  mailing_state   TEXT NOT NULL DEFAULT '',
  mailing_zip     TEXT NOT NULL DEFAULT '',
  premium_cents   INTEGER NOT NULL,          -- 6-month premium
  status          TEXT NOT NULL DEFAULT 'active'
);

CREATE TABLE drivers (
  id            INTEGER PRIMARY KEY,
  policy_id     TEXT NOT NULL REFERENCES policies(id),
  first         TEXT NOT NULL,
  last          TEXT NOT NULL,
  suffix        TEXT NOT NULL DEFAULT '',   -- Jr. | Sr. | II | III ...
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
  type           TEXT NOT NULL,             -- address | add_driver | remove_driver | replace_vehicle | mailing_address | name_correction | combined
  effective_date TEXT NOT NULL,
  created_at     TEXT NOT NULL,
  premium_before INTEGER NOT NULL,
  premium_after  INTEGER NOT NULL,          -- 6-month premium after the change
  status               TEXT NOT NULL DEFAULT 'bound',  -- bound | pending_uw
  prorated_delta_cents INTEGER NOT NULL DEFAULT 0,     -- (premium_after - premium_before) x days_left / term_days
  is_rating            INTEGER NOT NULL DEFAULT 1      -- 0 for mailing address and name corrections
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
