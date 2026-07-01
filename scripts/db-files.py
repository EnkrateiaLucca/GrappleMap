#!/usr/bin/env python3
"""Explode GrappleMap.txt into one file per record, and recombine losslessly.

The database is a single ~2.6 MB text file, which makes pull requests hard to
review: a one-line tag change and a whole new technique look equally like "the
big file changed". This tool provides an *optional*, non-destructive workflow:

    scripts/db-files.py split GrappleMap.txt db/     # one file per record
    ...edit / review / diff individual records...
    scripts/db-files.py join  db/ GrappleMap.txt     # rebuild the single file

The round trip is byte-for-byte lossless: `join` of a freshly `split` database
reproduces the original file exactly (verified by `check`). GrappleMap.txt
remains the canonical artifact; this is just a lens for humans and code review.

Record boundaries follow src/persistence.cpp: a line beginning with a space is
position data; a description line that follows position data starts a new
record. Files are named `NNNNN_<type>_<slug>.txt` where NNNNN preserves the
original order (that ordering, not the filename, is what `join` relies on).
"""

import argparse
import os
import re
import sys


def split_records(text):
    """Yield (index, kind, name, record_text) preserving exact bytes.

    Concatenating every record_text in order reproduces `text` exactly.
    """
    lines = text.splitlines(keepends=True)
    records = []
    cur = []
    in_pose = False

    def kind_and_name(chunk):
        stripped = [l.rstrip("\n") for l in chunk]
        name = stripped[0] if stripped else ""
        n_pose = sum(1 for l in stripped if l.startswith(" "))
        kind = "position" if n_pose == 4 else "transition"
        return kind, name

    for raw in lines:
        line = raw.rstrip("\n")
        is_pose = line.startswith(" ")
        if not is_pose and in_pose:
            records.append(cur)
            cur = []
        cur.append(raw)
        in_pose = is_pose
    if cur:
        records.append(cur)

    for i, chunk in enumerate(records):
        kind, name = kind_and_name(chunk)
        yield i, kind, name, "".join(chunk)


def slug(name, maxlen=48):
    s = name.replace("\\n", "-")
    s = re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-").lower()
    return (s[:maxlen] or "unnamed")


def cmd_split(args):
    with open(args.db, encoding="utf-8") as f:
        text = f.read()
    os.makedirs(args.outdir, exist_ok=True)
    count = 0
    for i, kind, name, record_text in split_records(text):
        fname = "%05d_%s_%s.txt" % (i, kind, slug(name))
        with open(os.path.join(args.outdir, fname), "w", encoding="utf-8") as f:
            f.write(record_text)
        count += 1
    print("wrote %d records to %s/" % (count, args.outdir))
    return 0


def read_dir(indir):
    names = [n for n in os.listdir(indir) if n.endswith(".txt")]
    # NNNNN_ prefix preserves original order; sort numerically by that prefix.
    def key(n):
        m = re.match(r"(\d+)_", n)
        return (int(m.group(1)) if m else 1 << 30, n)
    parts = []
    for n in sorted(names, key=key):
        with open(os.path.join(indir, n), encoding="utf-8") as f:
            parts.append(f.read())
    return "".join(parts)


def cmd_join(args):
    text = read_dir(args.indir)
    with open(args.db, "w", encoding="utf-8") as f:
        f.write(text)
    print("wrote %s from %s/" % (args.db, args.indir))
    return 0


def cmd_check(args):
    """Verify split->join round-trips byte-for-byte against the given db."""
    import tempfile
    with open(args.db, encoding="utf-8") as f:
        original = f.read()
    tmp = tempfile.mkdtemp(prefix="gm-dbfiles-")
    for i, kind, name, record_text in split_records(original):
        fname = "%05d_%s_%s.txt" % (i, kind, slug(name))
        with open(os.path.join(tmp, fname), "w", encoding="utf-8") as f:
            f.write(record_text)
    rebuilt = read_dir(tmp)
    if rebuilt == original:
        print("OK: round trip is byte-for-byte identical (%d bytes)" % len(original))
        return 0
    print("MISMATCH: rebuilt database differs from original", file=sys.stderr)
    return 1


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("split", help="explode a db file into per-record files")
    p.add_argument("db")
    p.add_argument("outdir")
    p.set_defaults(func=cmd_split)

    p = sub.add_parser("join", help="rebuild a db file from per-record files")
    p.add_argument("indir")
    p.add_argument("db")
    p.set_defaults(func=cmd_join)

    p = sub.add_parser("check", help="verify split+join round-trips losslessly")
    p.add_argument("db")
    p.set_defaults(func=cmd_check)

    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
