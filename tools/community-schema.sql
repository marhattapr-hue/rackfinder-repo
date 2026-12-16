-- Rackfinder community database (Cloudflare D1). Run once in the D1 console.
CREATE TABLE IF NOT EXISTS edits (
  id TEXT PRIMARY KEY,
  kind TEXT NOT NULL,          -- rack-move, rack-type, rack-new, rack-gone, street, path
  data TEXT NOT NULL,          -- JSON, checked by the Worker
  dev TEXT NOT NULL,           -- anonymous device id of the person who sent it
  created INTEGER NOT NULL,
  updated INTEGER NOT NULL,
  confirms INTEGER NOT NULL DEFAULT 0,
  reports INTEGER NOT NULL DEFAULT 0,
  mod TEXT NOT NULL DEFAULT '' -- '', approved, rejected
);
CREATE INDEX IF NOT EXISTS edits_updated ON edits (updated);
CREATE TABLE IF NOT EXISTS votes (
  edit TEXT NOT NULL,
  dev TEXT NOT NULL,
  v INTEGER NOT NULL,          -- 1 confirm, -1 report
  ts INTEGER NOT NULL,
  PRIMARY KEY (edit, dev)
);
CREATE TABLE IF NOT EXISTS crowd (
  dev TEXT PRIMARY KEY,
  x REAL NOT NULL, y REAL NOT NULL,   -- web mercator meters, rounded to 1 m
  line TEXT, name TEXT, dest TEXT, m INTEGER, color TEXT,
  hd REAL, spd REAL,
  ts INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS crowd_ts ON crowd (ts);
CREATE TABLE IF NOT EXISTS quota (
  dev TEXT NOT NULL, day INTEGER NOT NULL, what TEXT NOT NULL, n INTEGER NOT NULL,
  PRIMARY KEY (dev, day, what)
);
