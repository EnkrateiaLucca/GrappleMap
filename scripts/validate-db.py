#!/usr/bin/env python3
"""Structural validator for the GrappleMap database (GrappleMap.txt).

This mirrors the parsing rules in src/persistence.cpp (readSeqs / decodePosition)
so that malformed records are caught before they reach the C++ tools or the
website generator. It is intentionally dependency-free (standard library only)
so it can run anywhere, including CI, without a build step.

Format recap (see README.md "What is the database format?"):

  * A record is a block of *description* lines followed by one or more
    *position* blocks.
  * A description line is any line that does NOT start with a space. The first
    description line is the record's name; other recognised lines are
    "tags: ...", "ref: ...", and "properties: ...".
  * A position block is exactly 4 indented lines. Each indented line is 4
    spaces followed by 69 base-62 digits (23 joints x 2 players x 3 axes x 2
    digits = 276 digits, split over 4 lines).
  * A record with exactly one position block is a *node* (named position);
    a record with two or more is a *transition* (edge).

Exit status is non-zero if any ERROR is found. WARNINGs never fail the build.
"""

import argparse
import os
import re
import sys

# --- format constants (kept in sync with src/players.hpp / src/persistence.cpp)
JOINT_COUNT = 23           # see JOINTS macro in src/players.hpp
PLAYERS = 2
AXES = 3
DIGITS_PER_COORD = 2
POSE_LINES = 4             # decodePosition consumes 4 indented lines per position
DATA_CHARS_PER_LINE = (PLAYERS * JOINT_COUNT * AXES * DIGITS_PER_COORD) // POSE_LINES  # 69
INDENT = "    "            # 4 spaces

BASE62 = re.compile(r"^[a-zA-Z0-9]+$")
TAG_RE = re.compile(r"^[a-z0-9_]+$")
POSE_LINE_RE = re.compile(r"^ {4}[a-zA-Z0-9]{%d}$" % DATA_CHARS_PER_LINE)
KNOWN_PREFIXES = ("tags:", "ref:", "properties:")


class Report:
    def __init__(self):
        self.errors = []
        self.warnings = []

    def error(self, line_nr, msg):
        self.errors.append((line_nr, msg))

    def warn(self, line_nr, msg):
        self.warnings.append((line_nr, msg))


def is_pose_line(line):
    # persistence.cpp treats any line whose first byte is a space as position data.
    return line.startswith(" ")


def parse_records(lines):
    """Split raw lines into records: (desc_lines, pose_lines, start_line_nr).

    desc_lines and pose_lines are lists of (line_nr, text).
    """
    records = []
    desc, pose = [], []
    in_pose = False
    start = 1

    def flush():
        if desc or pose:
            records.append((desc[:], pose[:], start))

    for i, raw in enumerate(lines, start=1):
        line = raw.rstrip("\n")
        if is_pose_line(line):
            pose.append((i, line))
            in_pose = True
        else:
            if in_pose:
                # description after a pose block => new record begins
                flush()
                desc, pose = [], []
                start = i
                in_pose = False
            if not desc and not pose:
                start = i
            desc.append((i, line))
    flush()
    return records


def validate(path):
    rep = Report()
    with open(path, encoding="utf-8") as f:
        lines = f.readlines()

    records = parse_records(lines)
    if not records:
        rep.error(0, "database is empty or contains no records")
        return rep, {}

    node_names = {}   # name -> first line_nr, for duplicate detection
    stats = {"nodes": 0, "transitions": 0, "records": len(records)}

    for desc, pose, start in records:
        # --- pose block integrity -------------------------------------------
        if not pose:
            rep.error(start, "record has a description but no position data")
            continue

        for ln, text in pose:
            if not POSE_LINE_RE.match(text):
                if len(text) != len(INDENT) + DATA_CHARS_PER_LINE:
                    rep.error(ln, "position line is %d chars, expected %d"
                              % (len(text), len(INDENT) + DATA_CHARS_PER_LINE))
                elif not BASE62.match(text[len(INDENT):]):
                    rep.error(ln, "position line contains non-base62 characters")
                else:
                    rep.error(ln, "malformed position line")

        if len(pose) % POSE_LINES != 0:
            rep.error(pose[0][0],
                      "position block has %d lines, not a multiple of %d"
                      % (len(pose), POSE_LINES))
            continue

        n_positions = len(pose) // POSE_LINES

        # --- description checks ---------------------------------------------
        if not desc:
            rep.error(start, "position block has no preceding description")
            continue

        name_ln, name = desc[0]
        if name.strip() == "":
            rep.error(name_ln, "record has an empty name")
        elif name.startswith(KNOWN_PREFIXES):
            rep.error(name_ln,
                      "record name line looks like metadata (%r); a name is expected first"
                      % name.split(":", 1)[0])

        # Positions are expected to be tagged; transitions (edges) frequently
        # carry no tags, which is fine, so we only require tags on positions.
        tag_lines = [(ln, t) for ln, t in desc if t.startswith("tags:")]
        if not tag_lines and n_positions == 1:
            rep.warn(name_ln, "position %r has no 'tags:' line" % name)
        for ln, t in tag_lines:
            toks = t[len("tags:"):].split()
            if not toks:
                rep.warn(ln, "empty 'tags:' line")
            for tok in toks:
                if not TAG_RE.match(tok):
                    rep.error(ln, "invalid tag %r (expected [a-z0-9_]+)" % tok)

        # 'properties:' is an open vocabulary in the C++ (only 'detailed' and
        # 'bidirectional' are acted on), so we don't police property names here.

        # --- classification & duplicate detection ---------------------------
        if n_positions == 1:
            stats["nodes"] += 1
            if name in node_names:
                rep.warn(name_ln, "duplicate position name %r (first seen at line %d)"
                         % (name, node_names[name]))
            else:
                node_names[name] = name_ln
        else:
            stats["transitions"] += 1

    return rep, stats


def main():
    ap = argparse.ArgumentParser(description="Validate the GrappleMap database file.")
    ap.add_argument("db", nargs="?", default=None,
                    help="path to GrappleMap.txt (default: auto-detect)")
    ap.add_argument("--strict", action="store_true",
                    help="treat warnings as errors")
    args = ap.parse_args()

    path = args.db
    if path is None:
        here = os.path.dirname(os.path.abspath(__file__))
        path = os.path.join(here, os.pardir, "GrappleMap.txt")
    if not os.path.isfile(path):
        print("error: database file not found: %s" % path, file=sys.stderr)
        return 2

    rep, stats = validate(path)

    for ln, msg in sorted(rep.warnings):
        print("WARNING line %d: %s" % (ln, msg))
    for ln, msg in sorted(rep.errors):
        print("ERROR line %d: %s" % (ln, msg))

    if stats:
        print("checked %d records: %d positions, %d transitions"
              % (stats.get("records", 0), stats.get("nodes", 0),
                 stats.get("transitions", 0)))
    print("%d error(s), %d warning(s)" % (len(rep.errors), len(rep.warnings)))

    if rep.errors or (args.strict and rep.warnings):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
