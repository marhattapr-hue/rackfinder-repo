"""Clip and merge OSM .pbf extracts to the Rackfinder region, keeping only what the builders use.

Usage: python3 -I clip_pbf.py out.osm.pbf in1.osm.pbf [in2.osm.pbf ...]
Region: Fredericksburg to north of Baltimore, Martinsburg WV to Annapolis (REGION below).
Keeps streets and paths, rail, water and parks, transit routes and stops, named places,
and street addresses only in the core cities (ADDR_AREAS). Pure python + numpy.
"""
import struct, sys, zlib, os, tempfile, time
import numpy as np

from region_cfg import CFG
REGION = tuple(CFG["bbox"])          # lon0, lat0, lon1, lat1
ADDR_AREAS = [tuple(a) for a in CFG["addr_areas"]]
JUNK = ("tiger:", "source", "gnis:", "note", "fixme", "FIXME", "check_date", "created_by", "nhd", "NHD", "massgis", "attribution",
        "import", "addr:county", "addr:state", "addr:country", "building:", "roof:", "survey", "wikidata", "wikipedia", "description", "image",
        "website", "phone", "email", "opening_hours:", "contact:", "payment:", "brand:", "operator:", "ref:", "not:", "old_", "alt_name:", "name:")
NODE_KEYS = {"name", "amenity", "shop", "tourism", "public_transport", "railway", "office", "leisure", "historic", "healthcare", "craft", "station", "bus", "train", "subway", "light_rail"}
WAY_RAIL = {"rail", "subway", "light_rail", "tram", "platform", "station", "narrow_gauge"}
WAY_LEIS = {"park", "garden", "golf_course", "nature_reserve", "dog_park", "recreation_ground", "common"}
WAY_LAND = {"reservoir", "basin", "recreation_ground", "cemetery", "forest", "grass", "meadow", "village_green"}
HW_SKIP = {"proposed", "construction", "abandoned", "razed", "planned", "disused"}

# ---------------- protobuf reading ----------------
def varint(b, i):
    r = 0; s = 0
    while True:
        c = b[i]; i += 1; r |= (c & 0x7F) << s
        if c < 0x80: return r, i
        s += 7

def fields(b):
    i = 0; n = len(b)
    while i < n:
        k, i = varint(b, i); f, w = k >> 3, k & 7
        if w == 0: v, i = varint(b, i)
        elif w == 2:
            l, i = varint(b, i); v = b[i:i + l]; i += l
        elif w == 1: v = b[i:i + 8]; i += 8
        elif w == 5: v = b[i:i + 4]; i += 4
        else: raise ValueError(w)
        yield f, w, v

def dec(buf):
    a = np.frombuffer(bytes(buf), np.uint8)
    if not a.size: return np.zeros(0, np.uint64)
    ends = np.flatnonzero(a < 128); starts = np.empty_like(ends); starts[0] = 0; starts[1:] = ends[:-1] + 1
    grp = np.repeat(np.arange(len(ends)), ends - starts + 1)
    pos = (np.arange(a.size) - starts[grp]).astype(np.uint64)
    return np.add.reduceat((a & 0x7F).astype(np.uint64) << (pos * np.uint64(7)), starts)

def zzv(u):
    u = u.astype(np.uint64)
    return (u >> np.uint64(1)).astype(np.int64) ^ -(u & np.uint64(1)).astype(np.int64)

def blocks(path):
    with open(path, "rb") as fh:
        while True:
            h = fh.read(4)
            if len(h) < 4: return
            hl = struct.unpack(">I", h)[0]; hdr = fh.read(hl); btype = None; dsize = 0
            for f, w, v in fields(hdr):
                if f == 1: btype = bytes(v).decode()
                elif f == 3: dsize = v
            blob = fh.read(dsize); raw = None
            for f, w, v in fields(blob):
                if f == 1: raw = bytes(v)
                elif f == 3: raw = zlib.decompress(bytes(v))
            yield btype, raw

# ---------------- protobuf writing ----------------
def uv(n):
    out = bytearray()
    while n > 0x7F: out.append((n & 0x7F) | 0x80); n >>= 7
    out.append(n); return bytes(out)

def key(f, w): return uv((f << 3) | w)
def ld(f, b): return key(f, 2) + uv(len(b)) + b
def zzenc(n): return (n << 1) ^ (n >> 63)

def enc_np(vals):
    """varint-encode a uint64 numpy array"""
    v = vals.astype(np.uint64)
    if not v.size: return b""
    nb = np.ones(v.size, np.int64); t = v >> np.uint64(7)
    while True:
        m = t > 0
        if not m.any(): break
        nb += m; t = t >> np.uint64(7)
    off = np.zeros(v.size + 1, np.int64); np.cumsum(nb, out=off[1:])
    out = np.zeros(off[-1], np.uint8)
    for k in range(int(nb.max())):
        sel = nb > k
        byte = ((v[sel] >> np.uint64(7 * k)) & np.uint64(0x7F)).astype(np.uint8)
        byte |= np.where(nb[sel] > k + 1, 0x80, 0).astype(np.uint8)
        out[off[:-1][sel] + k] = byte
    return out.tobytes()

def zzd(a):
    """zigzag of deltas"""
    a = a.astype(np.int64); d = np.diff(a, prepend=np.int64(0))
    return ((d << 1) ^ (d >> 63)).astype(np.uint64)

def write_blob(fh, btype, raw):
    z = zlib.compress(raw, 6); blob = key(2, 0) + uv(len(raw)) + ld(3, z)
    hdr = ld(1, btype.encode()) + key(3, 0) + uv(len(blob))
    fh.write(struct.pack(">I", len(hdr))); fh.write(hdr); fh.write(blob)

class Strings:
    def __init__(self): self.ix = {"": 0}; self.l = [""]
    def __call__(self, s):
        i = self.ix.get(s)
        if i is None: i = self.ix[s] = len(self.l); self.l.append(s)
        return i
    def table(self): return ld(1, b"".join(ld(1, s.encode("utf-8")) for s in self.l))

def block(st, group): return st.table() + ld(2, group)

def write_nodes(fh, ids, lat, lon, tags):
    """ids/lat/lon numpy (lat/lon in 1e-7 degrees); tags dict id -> list of (k, v)"""
    for a in range(0, len(ids), 8000):
        st = Strings(); I = ids[a:a + 8000]; kv = []
        for nid in I.tolist():
            for k, v in tags.get(nid, ()): kv.append(st(k)); kv.append(st(v))
            kv.append(0)
        dense = ld(1, enc_np(zzd(I))) + ld(8, enc_np(zzd(lat[a:a + 8000]))) + ld(9, enc_np(zzd(lon[a:a + 8000]))) + ld(10, enc_np(np.array(kv, np.uint64)))
        write_blob(fh, "OSMData", block(st, ld(2, dense)))

def enc_list(vals): return b"".join(uv(v) for v in vals)

class WayWriter:
    def __init__(self, fh, kind): self.fh = fh; self.kind = kind; self.buf = []; self.n = 0
    def add(self, item):
        self.buf.append(item); self.n += 1
        if len(self.buf) >= 8000: self.flush()
    def flush(self):
        if not self.buf: return
        st = Strings(); out = []
        for it in self.buf:
            if self.kind == "way":
                wid, tg, refs = it; prev = 0; d = []
                for r in refs: d.append(zzenc(r - prev)); prev = r
                out.append(ld(3, key(1, 0) + uv(wid) + ld(2, enc_list(st(k) for k, v in tg)) + ld(3, enc_list(st(v) for k, v in tg)) + ld(8, enc_list(d))))
            else:
                rid, tg, mem = it; prev = 0; d = []
                for m, t, r in mem: d.append(zzenc(m - prev)); prev = m
                out.append(ld(4, key(1, 0) + uv(rid) + ld(2, enc_list(st(k) for k, v in tg)) + ld(3, enc_list(st(v) for k, v in tg)) +
                              ld(8, enc_list(st(r) for m, t, r in mem)) + ld(9, enc_list(d)) + ld(10, enc_list(t for m, t, r in mem))))
        write_blob(self.fh, "OSMData", block(st, b"".join(out))); self.buf = []

# ---------------- filters ----------------
def clean(tags): return [(k, v) for k, v in tags if not k.startswith(JUNK)]

def in_addr(lon, lat):
    for a in ADDR_AREAS:
        if a[0] <= lon <= a[2] and a[1] <= lat <= a[3]: return True
    return False

def keep_way(t):
    hw = t.get("highway")
    if hw and hw not in HW_SKIP: return True
    if t.get("railway") in WAY_RAIL or t.get("public_transport"): return True
    if t.get("waterway") or t.get("natural") in ("water", "coastline", "bay") or t.get("water"): return True
    if t.get("leisure") in WAY_LEIS or t.get("landuse") in WAY_LAND: return True
    if t.get("name") and (t.get("amenity") or t.get("shop") or t.get("tourism") or t.get("office") or t.get("leisure") or t.get("building")): return True
    if t.get("amenity") == "bicycle_parking": return True
    if t.get("route") == "ferry": return True
    return False

def keep_rel(t):
    ty = t.get("type")
    if ty in ("route", "route_master"): return t.get("route") in ("bus", "subway", "train", "light_rail", "tram", "trolleybus", "railway", "bicycle", "monorail", "ferry") or ty == "route_master"
    if ty == "multipolygon": return bool(t.get("natural") in ("water", "bay") or t.get("water") or t.get("leisure") in WAY_LEIS or t.get("landuse") in WAY_LAND or t.get("waterway"))
    if ty == "public_transport": return True
    return False

def main(out, *srcs):
    lon0, lat0, lon1, lat1 = REGION
    tmpw = tempfile.TemporaryFile(); tmpr = tempfile.TemporaryFile()
    WW = WayWriter(tmpw, "way"); RW = WayWriter(tmpr, "rel")
    seen_w = set(); seen_r = set()
    out_ids = []; out_lat = []; out_lon = []; out_tags = {}
    for src in srcs:
        t0 = time.time()
        ids_l = []; lat_l = []; lon_l = []; ntags = {}; need = []
        nkept_w = 0
        for btype, raw in blocks(src):
            if btype != "OSMData": continue
            strings = None; groups = []; gran = 100; la_off = 0; lo_off = 0
            for f, w, v in fields(raw):
                if f == 1: strings_raw = v
                elif f == 2: groups.append(v)
                elif f == 17: gran = v
                elif f == 19: la_off = v
                elif f == 20: lo_off = v
            S = None
            def strs():
                return [bytes(s).decode("utf-8", "replace") for ff, ww, s in fields(strings_raw) if ff == 1]
            for g in groups:
                for f, w, v in fields(g):
                    if f == 2:  # dense nodes
                        bufs = {}
                        for ff, ww, vv in fields(v): bufs[ff] = vv
                        ids = np.cumsum(zzv(dec(bufs[1]))); la = np.cumsum(zzv(dec(bufs[8]))); lo = np.cumsum(zzv(dec(bufs[9])))
                        lat = (la_off + gran * la) // 100; lon = (lo_off + gran * lo) // 100     # 1e-7 degrees
                        m = (lon >= lon0 * 1e7) & (lon <= lon1 * 1e7) & (lat >= lat0 * 1e7) & (lat <= lat1 * 1e7)
                        if not m.any(): continue
                        ids_l.append(ids[m]); lat_l.append(lat[m]); lon_l.append(lon[m])
                        if 10 in bufs:
                            kv = dec(bufs[10]).astype(np.int64)
                            if kv.size and (kv != 0).any():
                                if S is None: S = strs()
                                zeros = np.flatnonzero(kv == 0); st0 = np.concatenate(([0], zeros[:-1] + 1))
                                has = (zeros - st0) > 0
                                for i in np.flatnonzero(has & m):
                                    seg = kv[st0[i]:zeros[i]].tolist()
                                    tg = [(S[seg[k]], S[seg[k + 1]]) for k in range(0, len(seg) - 1, 2)]
                                    td = dict(tg)
                                    if NODE_KEYS & td.keys() or td.get("highway") in ("bus_stop", "traffic_signals", "crossing") or (td.get("addr:housenumber") and in_addr(lon[i] / 1e7, lat[i] / 1e7)):
                                        ntags[int(ids[i])] = clean(tg)
                    elif f == 3:  # way
                        if not isinstance(ids_l, np.ndarray) and ids_l:
                            ids_a = np.concatenate(ids_l); lat_a = np.concatenate(lat_l); lon_a = np.concatenate(lon_l)
                            order = np.argsort(ids_a, kind="stable"); ids_a = ids_a[order]; lat_a = lat_a[order]; lon_a = lon_a[order]
                            ids_l = ids_a
                        if S is None: S = strs()
                        wid = 0; ks = vs = rf = b""
                        for ff, ww, vv in fields(v):
                            if ff == 1: wid = vv
                            elif ff == 2: ks = vv
                            elif ff == 3: vs = vv
                            elif ff == 8: rf = vv
                        if wid in seen_w: continue
                        kk = dec(ks).tolist(); vv2 = dec(vs).tolist()
                        tg = [(S[a], S[b]) for a, b in zip(kk, vv2)]; td = dict(tg)
                        if not keep_way(td):
                            if not (td.get("building") and td.get("addr:housenumber")): continue
                        refs = np.cumsum(zzv(dec(rf)))
                        if not isinstance(ids_l, np.ndarray) or not refs.size: continue
                        pos = np.searchsorted(ids_l, refs); pos[pos >= len(ids_l)] = 0
                        ok = ids_l[pos] == refs
                        if ok.sum() < 2 and not (td.get("building") and ok.any()): continue
                        if not keep_way(td):   # addressed building: only inside the address areas
                            p = pos[ok][0]
                            if not in_addr(lon_a[p] / 1e7, lat_a[p] / 1e7): continue
                        kept = refs[ok]
                        seen_w.add(wid); need.append(kept); nkept_w += 1
                        WW.add((wid, clean(tg), kept.tolist()))
                    elif f == 4:  # relation
                        if S is None: S = strs()
                        rid = 0; ks = vs = ro = mi = ty = b""
                        for ff, ww, vv in fields(v):
                            if ff == 1: rid = vv
                            elif ff == 2: ks = vv
                            elif ff == 3: vs = vv
                            elif ff == 8: ro = vv
                            elif ff == 9: mi = vv
                            elif ff == 10: ty = vv
                        if rid in seen_r: continue
                        tg = [(S[a], S[b]) for a, b in zip(dec(ks).tolist(), dec(vs).tolist())]
                        if not keep_rel(dict(tg)): continue
                        mem = list(zip(np.cumsum(zzv(dec(mi))).tolist(), dec(ty).tolist(), [S[x] for x in dec(ro).tolist()]))
                        seen_r.add(rid); RW.add((rid, clean(tg), mem))
                        for m_, t_, r_ in mem:
                            if t_ == 0: need.append(np.array([m_], np.int64))
        # nodes to keep from this file: referenced by kept ways or relations, or tagged
        if not isinstance(ids_l, np.ndarray):
            ids_l = np.concatenate(ids_l) if ids_l else np.zeros(0, np.int64); lat_a = np.concatenate(lat_l) if lat_l else ids_l; lon_a = np.concatenate(lon_l) if lon_l else ids_l
            order = np.argsort(ids_l, kind="stable"); ids_l = ids_l[order]; lat_a = lat_a[order]; lon_a = lon_a[order]
        want = np.unique(np.concatenate(need + [np.array(sorted(ntags), np.int64)])) if (need or ntags) else np.zeros(0, np.int64)
        pos = np.searchsorted(ids_l, want); pos[pos >= len(ids_l)] = 0
        ok = ids_l[pos] == want; pos = pos[ok]
        out_ids.append(ids_l[pos]); out_lat.append(lat_a[pos]); out_lon.append(lon_a[pos])
        for k, v in ntags.items(): out_tags.setdefault(k, v)
        print(os.path.basename(src), "ways kept", nkept_w, "nodes kept", int(ok.sum()), "tagged", len(ntags), "%.0fs" % (time.time() - t0), flush=True)
        del ids_l, lat_a, lon_a, ntags, need
    WW.flush(); RW.flush()
    ids = np.concatenate(out_ids); lat = np.concatenate(out_lat); lon = np.concatenate(out_lon)
    ids, first = np.unique(ids, return_index=True); lat = lat[first]; lon = lon[first]
    with open(out, "wb") as fh:
        hb = ld(4, b"OsmSchema-V0.6") + ld(4, b"DenseNodes") + ld(16, b"rackfinder clip_pbf")
        write_blob(fh, "OSMHeader", hb)
        write_nodes(fh, ids, lat, lon, out_tags)
        for t in (tmpw, tmpr):
            t.seek(0)
            while True:
                c = t.read(1 << 24)
                if not c: break
                fh.write(c)
    print("wrote", out, os.path.getsize(out), "bytes;", len(ids), "nodes,", WW.n, "ways,", RW.n, "relations", flush=True)

if __name__ == "__main__":
    main(*sys.argv[1:])
