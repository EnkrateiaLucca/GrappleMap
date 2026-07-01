# Contributing to the GrappleMap

Thanks for your interest! The GrappleMap is public domain and explicitly meant
to be a collaborative effort. There are two quite different ways to help, and
they need different skills:

1. **Mapping technique** — adding and refining positions and transitions in the
   database. No programming required.
2. **Improving the software/website** — C++, JavaScript, and build tooling.

This guide covers the workflow for both, plus a reference for the database
format. For deeper tool-specific instructions see the existing manuals:

- [doc/web-editor.md](doc/web-editor.md) — the browser-based editor (start here)
- [doc/native-editor.md](doc/native-editor.md) — the GLFW editor (Linux)
- [doc/dev.md](doc/dev.md) — building the C++ tools
- [doc/todo.txt](doc/todo.txt) — ideas to work on

---

## 1. Mapping technique

The easiest path is the [web editor](http://eel.is/GrappleMap/editor/). Read
[doc/web-editor.md](doc/web-editor.md) first — it explains browsing, editing,
local edits vs. reorientations, and the important rule that *identity
transitions are not allowed*.

When you save, the editor writes the database back to a `GrappleMap.txt` file.
To contribute your changes:

1. Diff your file against the original to review exactly what changed (Meld,
   `git diff`, etc.).
2. Open a pull request with the changed `GrappleMap.txt`, **or** get in touch
   with Eelis (`grapplemap@contacts.eelis.net`).

Because `GrappleMap.txt` is one large file, it helps reviewers if your PR is
scoped to one coherent change (e.g. "add half-guard knee-slide entries" rather
than a mixed batch).

### Guidelines for good entries

- **Cite a source.** Add a `ref:` line pointing at the instructional the
  technique comes from (author, title, section/timestamp). The map is meant to
  be an index into the literature.
- **Tag positions** with their domain (`half_guard`, `side_control`, …) and any
  salient controls or grips (`crossface`, `kimura`, `underhook`, …). See
  existing entries for the vocabulary in use.
- **Keep transitions textbook-plain.** The map shows the bare form of a
  technique, not tactics or variations.
- **No gi-specific techniques** — clothing is not modeled.

---

## 2. Improving the software

The repository builds with [SCons](https://scons.org/). To build the native
tools on Ubuntu:

```sh
scripts/apt-install-devtools.sh
cd src
scons -j8 grapplemap-glfw-editor
```

See [doc/dev.md](doc/dev.md) for more targets. The web interface is built from
the same C++ via Emscripten (the `libgrapplemap.js` target in `src/SConstruct`)
plus the JavaScript in `src/` (`search.js`, `explorer.js`, `composer.js`, …).

### Workflow

1. Fork the repository and create a topic branch.
2. Keep each PR focused on a single concern.
3. Match the surrounding code style (the C++ uses `-Wall -Wextra -pedantic`; the
   JavaScript is plain, dependency-free browser code).
4. If your change affects the database, make sure it still parses (see below).

---

## 3. The database format

`GrappleMap.txt` is a plain text file. It is an ad-hoc but diff-friendly format:
textual diffs show exactly which positions and transitions changed, and names,
tags, and references can be edited in any text editor.

### Records

The file is a sequence of **records**. Each record is a block of *description*
lines followed by one or more *position blocks*:

```
full guard\nkimura
tags: full_guard kimura bottom_supine top_kneeling top_posture_broken
ref: Some Instructional, Volume 2 @ 12:34
    ANaAxzxXaBCzBTaGA5zYbZFiCDaHzPzUaEEKI5bABQEjbsJOD3fFEHABe1EQGBeDMKBHc
    eNyJldxI5w4c4NvLZaKKIv8e4JIMObdLCvyfUIYNYaILNuVfJHSCmfEIKD3dGNsEeb8PB
    CzdAzpKxgWAIADbVB2HneXAKAMdnBIIdfwBKxUiqFeFTeoHXyCbMHvzYbMKLqzbZNHvgb
    FQAsWbxJEx1dZNxvzeHIJvHdFJRuxfkI4uIelJqusgwJBt7ebIhvEbMKEsIb4Puq5cXRp
```

**Description lines** are any lines that do *not* begin with a space:

- The **first** description line is the record's **name**. `\n` in a name is a
  literal display line break (not an actual newline).
- `tags: ...` — space-separated tags, each matching `[a-z0-9_]+`.
- `ref: ...` — a citation for the source instructional.
- `properties: ...` — space-separated properties. `top`/`bottom` label whose
  move it is; `bidirectional` marks a transition usable in both directions;
  `detailed` doubles keyframe density from 5 to 10 per second (see the
  web-editor manual).

**Position blocks** are the indented lines. Each block is exactly **4 lines**,
and each line is a 4-space indent followed by **69 base-62 digits**
(`a`–`z`, `A`–`Z`, `0`–`9`). A block encodes the coordinates of 23 joints for
each of the 2 players (23 × 2 × 3 axes × 2 digits = 276 digits, split over the
4 lines).

### Positions vs. transitions

- A record with **exactly one** position block is a **position** (a vertex in
  the graph).
- A record with **two or more** position blocks is a **transition** (an edge);
  the blocks are its keyframes.

Two positions with identical poses are the same graph node, which is how the
whole database connects into one directed graph. Transitions may reorient the
players (mirror, player swap, rotation, horizontal translation) at their
endpoints; a transition whose end is merely a reorientation of its start (an
*identity transition*) is not allowed.

### Checking your changes

The authoritative parser lives in `src/persistence.cpp`. As a quick, build-free
sanity check, the repository includes helper scripts (if present in your
checkout):

- `scripts/validate-db.py` — structural validation of `GrappleMap.txt`
  (line widths, record structure, tag hygiene, duplicate names).
- `scripts/db-files.py` — explode the database into one file per record for
  easier review, and recombine it losslessly.

Run them with plain Python 3, no dependencies:

```sh
python3 scripts/validate-db.py
```
