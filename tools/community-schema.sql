-- UrbaNavi community database (Cloudflare D1). Run once in the D1 console.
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

-- Points (added December 2026). Safe to run again: it only adds what's missing.
CREATE TABLE IF NOT EXISTS points (
  dev TEXT PRIMARY KEY,
  total INTEGER NOT NULL DEFAULT 0,
  week INTEGER NOT NULL DEFAULT 0,   -- points this week
  wk INTEGER NOT NULL DEFAULT 0,     -- which week "week" is for
  nick TEXT NOT NULL DEFAULT '',     -- only if the rider chose one
  board INTEGER NOT NULL DEFAULT 0,  -- 1 = show on the weekly leaderboard
  streak INTEGER NOT NULL DEFAULT 0,
  lastday INTEGER NOT NULL DEFAULT 0,
  stats TEXT NOT NULL DEFAULT '{}',
  wsd TEXT NOT NULL DEFAULT '{}',    -- this week's Wayscore inputs
  wscore INTEGER NOT NULL DEFAULT 0  -- this week's Wayscore, 0-100
);
CREATE INDEX IF NOT EXISTS points_week ON points (wk, week);
CREATE INDEX IF NOT EXISTS points_ws ON points (wk, wscore);
CREATE TABLE IF NOT EXISTS ledger (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  dev TEXT NOT NULL, ts INTEGER NOT NULL, day INTEGER NOT NULL,
  kind TEXT NOT NULL,                -- trip, share, help, helped, edit, vote
  pts INTEGER NOT NULL, note TEXT
);
CREATE INDEX IF NOT EXISTS ledger_dev ON ledger (dev, day);
CREATE TABLE IF NOT EXISTS helps (
  helper TEXT NOT NULL, rider TEXT NOT NULL, line TEXT NOT NULL, ts INTEGER NOT NULL,
  PRIMARY KEY (helper, rider, line)
);
