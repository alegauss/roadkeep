"""Which of the gate's findings a write refuses, and which are the gate's alone (RK498).

L1 says the schema is enforced **where the text is created** and `lint` is only the backstop.
Nothing said which findings that covers. So the family was found one at a time, by somebody
meeting it: RK147 (a prose file's limits), RK412 (the seam every line write passes), RK497 (a
ledger sentence naming a path the repository lacks) — the last of them by a bad commit.

:data:`PREVENTION` is the enumeration. One row per code `remedying.codes()` can emit, in one
of three states, and the closure below is the deliverable rather than the rows: a code added
tomorrow with no row is red here until somebody says which side it is on.

**A row is measured or declared, and the absence of a probe is how you tell.** `refused` and
`open` rows carry an argv this suite actually runs against a throwaway project — `refused`
means the write refuses that input and writes nothing, `open` means the write accepts it and
the gate then reports the code. `gate` rows carry a sentence and no probe: they are a claim,
not a measurement, and the way to upgrade one is to add a probe and watch which way it goes.

What the first run found. The task was filed naming two open codes; probing 30 of the 84
found **five** — the whole `char.*` family a caller's prose can carry (a tab, a zero-width
codepoint, a space that is not one), a dep on an id nothing carries, and a `Block X` dep on
the block the line is being filed into, which writes a line that can never start. That is
the argument for the register: the estimate was low by more than half, in the direction that
costs commits, and the two it named were the two somebody happened to trip. RK499 then
closed the three `char.*` rows and RK500 the other two, which is what a row moving from
`open` to `refused` looks like: the same probe, the other outcome, and a re-opened door
turns it red. :data:`OPEN` is empty now, and that is a statement about the 30 codes this
file probes — never about the 54 it declares, which is the number the next pass raises.

A `refused` row claims the write refuses **the input that would create the finding**, not
that it refuses under that code's name — the door is a schema violation with its own
message, and asserting the gate's vocabulary at the write would tie two surfaces together
that RK423 deliberately keeps apart.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pytest

from roadkeep.cli import EXIT_OK, main
from roadkeep.config import Config
from roadkeep.linting import lint
from roadkeep.remedying import codes

#: About the file rather than about a line: no write of this tool composes a file's bytes,
#: its encoding, its line endings or whether it is on disk at all.
FILE = "about the file and not a line: no write composes its bytes, its endings or its existence"
#: A state a *later* write, or a change elsewhere, creates about a line that already exists.
#: The write that composed it was right when it ran, so there was nothing to refuse.
LATER = "a later write makes it true of an earlier line, which was correct when it was written"
#: Reachable only by a hand edit or a textual merge — which is the state the gate exists for.
#: Every verb here either derives the field or refuses the shape.
HAND = "only a hand edit or a merge reaches it: every verb derives this field or refuses it"
#: A state a write creates on purpose, and names the door for in its own answer.
MEANT = "a write creates it deliberately and names the door for it in the same answer"
#: About the served schema, which no write of this tool composes either — a tool's
#: description is `cli.py`'s prose and the `TOOLS` table, so what spends this budget is a
#: source edit and the door is a read (RK1059).
SURFACE = "about the served schema: what spends it is a source edit, not a write of a line"
#: About the **rule** and not about any record it judged (RK1068). No write composes a
#: grammar either — `[grammar.<role>]` is the author's declaration (L6) — and the finding is
#: an inference over a whole file, which no single write is in a position to make.
RULE = "about the declared rule, inferred from every record at once: no write sees the set"
#: About a **vendored copy of this tool's own surfaces** (RK1192). Not `FILE`, which says no
#: write composes the bytes — `install` composes exactly these — and not `LATER`, which is about
#: a line an earlier write left correct. What makes this true is the *engine* moving past a copy
#: that was right when it was written, which is a fact about two versions and about no record at
#: all, so there is no write of a line that could have refused it.
WIRED = "about a vendored surface: the install that wrote it was right, and the engine moved on"

SYMPTOM = "A second symptom that is plainly long enough"
WHY = "Because of some other reason."
LONG = "x" * 400


@dataclass(frozen=True)
class Prevented:
    """One code the gate can emit, and whether the write path holds it."""

    code: str
    #: `refused` — the write refuses the input. `open` — the write accepts it and the gate
    #: reports. `gate` — the gate's alone, and :attr:`because` says why.
    state: str
    #: The argv, after `-C <root>`. Required on `refused` and `open`, absent on `gate`: it is
    #: what makes those two rows a measurement instead of an opinion.
    probe: tuple[str, ...] = ()
    #: Why no write could hold it. Required on `gate` and empty on the other two.
    because: str = ""


def _add(*flags: str) -> tuple[str, ...]:
    return ("add", "--block", "A", *flags)


PREVENTION: tuple[Prevented, ...] = (
    # -- the fields a caller writes, which is where L1 already holds ----------
    Prevented("why.empty", "refused", _add("--symptom", SYMPTOM, "--why", "")),
    Prevented("why.too-long", "refused", _add("--symptom", SYMPTOM, "--why", LONG + ".")),
    Prevented("why.no-terminator", "refused", _add("--symptom", SYMPTOM, "--why", "Because it does")),
    Prevented("why.sentences", "refused", _add("--symptom", SYMPTOM, "--why", "One thing. Two things.")),
    Prevented("why.newline", "refused", _add("--symptom", SYMPTOM, "--why", "Because\nof it.")),
    Prevented("why.control", "refused", _add("--symptom", SYMPTOM, "--why", "Because\x07of it.")),
    Prevented("why.whitespace", "refused", _add("--symptom", SYMPTOM, "--why", "Because of it. ")),
    Prevented("symptom.empty", "refused", _add("--symptom", "", "--why", WHY)),
    Prevented("symptom.too-long", "refused", _add("--symptom", LONG, "--why", WHY)),
    Prevented("symptom.markup", "refused", _add("--symptom", "**A bold symptom of a kind**", "--why", WHY)),
    Prevented("symptom.sentence", "refused", _add("--symptom", "A symptom ending in a stop.", "--why", WHY)),
    Prevented("symptom.newline", "refused", _add("--symptom", "A symptom\nin two", "--why", WHY)),
    Prevented("symptom.control", "refused", _add("--symptom", "A symptom\x07of a kind", "--why", WHY)),
    Prevented("symptom.whitespace", "refused", _add("--symptom", SYMPTOM + " ", "--why", WHY)),
    Prevented("line.too-long", "refused", _add("--symptom", "x" * 110, "--why", "y" * 190 + ".")),
    # RK1618. The field the whole role exists for, measured at its own door: a dismissal with
    # a blank premise is the unfalsifiable note this store replaces, so the write refuses it
    # in the gate's own words rather than filing an entry nothing can ever reopen.
    Prevented(
        "premise.missing",
        "refused",
        ("dismiss", "--block", "A", "--symptom", SYMPTOM, "--why", WHY, "--premise", "  "),
    ),
    Prevented("part.blank", "refused", ("ship", "RK1", "--part", "", "--why", "Half of it works.")),
    Prevented("part.too-long", "refused", ("ship", "RK1", "--part", "y" * 200, "--why", "Half works.")),
    Prevented("status.unknown", "refused", _add("--marker", "\U0001f937", "--symptom", SYMPTOM, "--why", WHY)),
    Prevented("block.missing", "refused", ("add", "--block", "Z", "--symptom", SYMPTOM, "--why", WHY)),
    Prevented("path.missing", "refused", ("ship", "RK1", "--why", "It works, in `src/gone.py`.")),
    Prevented("deps.duplicate", "refused", _add("--dep", "RK1", "--dep", "RK1", "--symptom", SYMPTOM, "--why", WHY)),
    Prevented("deps.compound", "refused", _add("--dep", "RK1+RK5", "--symptom", SYMPTOM, "--why", WHY)),
    Prevented("deps.range", "refused", _add("--dep", "RK1..RK5", "--symptom", SYMPTOM, "--why", WHY)),
    Prevented("deps.marker", "refused", _add("--dep", "RK1(x)", "--symptom", SYMPTOM, "--why", WHY)),
    Prevented("deps.self", "refused", ("amend", "RK1", "--dep", "RK1")),
    # RK1229. Measured, and the measurement is the point: this was **written**, the line
    # stopped parsing, and every verb that reaches a task by id then answered that nothing
    # carries it — a state the tool wrote, no verb of it reaches, and its own guard forbids
    # repairing by hand.
    Prevented("deps.unrenderable", "refused", ("amend", "RK1", "--dep", "DD1 (a note)")),
    # RK1297. All four measured against a project that declares no `[requirements]`, which is
    # every project until one opts in — so `requires.unknown` is what an undeclared vocabulary
    # refuses, and the three shape rows are refused ahead of it by their own arm.
    Prevented("requires.unknown", "refused", _add("--requires", "ps5", "--symptom", SYMPTOM, "--why", WHY)),
    Prevented("requires.format", "refused", _add("--requires", " ps5", "--symptom", SYMPTOM, "--why", WHY)),
    Prevented("requires.unrenderable", "refused", _add("--requires", "ps5)", "--symptom", SYMPTOM, "--why", WHY)),
    Prevented("requires.duplicate", "refused", _add("--requires", "ps5", "--requires", "ps5", "--symptom", SYMPTOM, "--why", WHY)),
    # The two RK1012 gave the gate, refused at the door since `section add` existed: a
    # section with no prose is a heading, and a section is named by its heading.
    Prevented(
        "body.empty",
        "refused",
        _add("--symptom", SYMPTOM, "--why", WHY, "--section", "A design", "--section-body", "  "),
    ),
    Prevented(
        "title.empty",
        "refused",
        _add("--symptom", SYMPTOM, "--why", WHY, "--section", " ", "--section-body", "A paragraph."),
    ),
    Prevented(
        "body.promise",
        "refused",
        _add(
            "--symptom", SYMPTOM,
            "--why", WHY,
            "--section", "A design",
            "--section-body", "A paragraph naming RK999 as an example of the shape.",
        ),
    ),
    # Closed by RK499, which is why the rows are here rather than under `open`: the same
    # probes now measure a refusal, and a re-opened door turns one of them red.
    Prevented("char.tab", "refused", _add("--symptom", SYMPTOM, "--why", "Because\tof it.")),
    Prevented("char.invisible", "refused", _add("--symptom", SYMPTOM, "--why", "Because​of it.")),
    Prevented("char.space", "refused", _add("--symptom", SYMPTOM, "--why", "Because of it.")),
    # Closed by RK1497, and measured before it was written: over the fields of three real
    # corpora the signature fires zero times, which is what puts it at the door rather than
    # leaving it a note somebody may ignore.
    Prevented(
        "char.mangled",
        "refused",
        _add("--symptom", SYMPTOM, "--why", "Because a menu Ã© semeado."),
    ),
    # Closed by RK500, the pair a write can decide about the backlog in front of it.
    Prevented("deps.unknown", "refused", _add("--dep", "RK999", "--symptom", SYMPTOM, "--why", WHY)),
    Prevented("deps.cycle", "refused", _add("--dep", "Block A", "--symptom", SYMPTOM, "--why", WHY)),
    # -- the file itself ------------------------------------------------------
    Prevented("char.bom", "gate", because=FILE),
    Prevented("char.mixed-endings", "gate", because=FILE),
    Prevented("file.missing", "gate", because=FILE),
    Prevented("file.not-text", "gate", because=FILE),
    Prevented("budget.absent", "gate", because=FILE),
    # The same reading one table over (RK1529): the entry is a declaration and the file it
    # names is somebody else's — a hook renamed, a manifest a release step stopped writing —
    # so nothing this tool writes is the moment it stops being true.
    Prevented("incidental.absent", "gate", because=FILE),
    # `FILE` names this one exactly — *its endings* (RK1105). A checkout's convention is the
    # one property of a governed file no write of this tool has any say in.
    Prevented("budget.translated", "gate", because=FILE),
    Prevented("budget.tool", "gate", because=SURFACE),
    Prevented("budget.session", "gate", because=SURFACE),
    # RK1286. `SURFACE` for the same reason one read further out: a brief is composed per
    # call from the line, its design and four allowances, so there is no moment of writing
    # for L1 to refuse at — what grew it is a row added to the answer, somewhere else.
    Prevented("read.over", "gate", because=SURFACE),
    # RK1288. The absence beside it, and `SURFACE` for the same reason: what refused the
    # brief is a fact about the answer being composed, not about any line a write put there.
    Prevented("read.unpriced", "gate", because=SURFACE),
    # RK1106. `LATER` and not `HAND`: the write that put the citation in was right when it ran,
    # and what made it dangle is a `ship` or a `section drop` somewhere else — which those two
    # verbs do report, at the moment they create it. This is the backstop for the caller who
    # was told and did not act, so there is nothing here for an `add` to have refused.
    Prevented("ref.dangling", "gate", because=LATER),
    # RK1168. `LATER` for the same reason and by a different write: the citation was local and
    # correct when it was written, and declaring `[refs]` re-addressed every heading in its file
    # at once — an edit to `roadkeep.toml`, which no door of this tool makes and none can refuse.
    Prevented("ref.crossed", "gate", because=LATER),
    # RK1380. `LATER` again, and by the same kind of write as the two above: the prose was
    # correct when it passed the door, and what makes it wrong is a law leaving the table —
    # an edit to a rationale section, which the tool refuses nothing about because the six
    # are the project's own to state. An `add` has nothing to check here: the citation is
    # inside a paragraph, and reading which token in it is a law is what the gate does once.
    Prevented("law.unknown", "gate", because=LATER),
    # RK1550. The citation runs the other way — from prose into the code — and the same
    # reason holds twice over: the symbol is named inside a paragraph, and it goes stale
    # at a *rename* that happens long after the sentence was written and refused nothing.
    Prevented("code.renamed", "gate", because=LATER),
    Prevented("grammar.unreadable", "gate", because=RULE),
    Prevented("block.unorganised", "gate", because=FILE),
    Prevented("export.unmarked", "gate", because=FILE),
    # RK1266. The roadmap's other bullet, and the same two prose fields refused at the same
    # door — added when the scrape stopped missing a code with a hyphen in its head.
    Prevented(
        "non-goal.lead",
        "refused",
        ("non-goal", "add", "--lead", LONG, "--why", WHY),
    ),
    Prevented(
        "non-goal.why",
        "refused",
        ("non-goal", "add", "--lead", "A short lead", "--why", LONG),
    ),
    # RK1265. The roadmap's third list, and its two prose fields are refused at the door the
    # way every other prose field is — the probes are what make that a measurement.
    Prevented(
        "criterion.lead",
        "refused",
        ("criterion", "add", "--block", "A", "--lead", LONG, "--why", WHY),
    ),
    Prevented(
        "criterion.why",
        "refused",
        ("criterion", "add", "--block", "A", "--lead", "A short lead", "--why", LONG),
    ),
    # RK1693. The verdict line's two fields, refused where `validate` composes it: a token the
    # parser does not enumerate, and a sentence past the ledger's own `why` limit.
    Prevented("validation.verdict", "refused", ("validate", "RK5", "great", "--saw", WHY)),
    Prevented("validation.saw", "refused", ("validate", "RK5", "worked", "--saw", LONG)),
    # And the two no write can produce: `validate` collapses a second verdict into the one it
    # writes, and refuses a line the roadmap still holds open.
    Prevented("validation.repeated", "gate", because=HAND),
    Prevented("validation.open", "gate", because=HAND),
    # RK1682. `FILE` for `priority.config`'s reason exactly: the row is a value somebody wrote
    # into `roadkeep.toml`, which no verb writes and the guard deliberately does not govern, so
    # there was never a door that could have refused a name three units too wide.
    Prevented("project.name", "gate", because=FILE),
    Prevented("project.description", "gate", because=FILE),
    Prevented("project.icon", "gate", because=FILE),
    Prevented("priority.config", "gate", because=FILE),
    Prevented("priority.unmigrated", "gate", because=FILE),
    Prevented("engine.disagreement", "gate", because=FILE),
    Prevented("install.stale", "gate", because=WIRED),
    # RK1482. The same reason one code over, and the sharper case of it: what this reports is
    # a page the project has never had, which no write of this tool could have refused because
    # no write of this tool was ever asked to make it.
    Prevented("install.absent", "gate", because=WIRED),
    # RK1222. `FILE` for a reason the constant states exactly: no write of this tool composes
    # a query — the pathspec and the regex are the author's (L4, one level down), written into
    # a rationale section as prose, so there is no door that could have refused this one.
    Prevented("remaining.unmatched", "gate", because=FILE),
    # RK1228. `LATER` in its purest form: the write that composed this line was correct, and
    # what makes the note true is an edit somewhere else entirely — source moving under a
    # task while its line stands still. No door of this tool sees that pair.
    Prevented("task.worked", "gate", because=LATER),
    # RK1234. The same statement about a block, so the same reason: what makes it true is
    # every one of those lines' source moving, and no write of this tool observes a diff.
    Prevented("block.worked", "gate", because=LATER),
    # RK1238. The write path is guarded against exactly this (RK1235), so what reaches the
    # gate is a state no write of this tool could have made: the copy running became the
    # older one when somebody pinned a newer, which is an edit to `roadkeep.toml` or a
    # `/plugin update` that did not happen.
    Prevented("gate.behind", "gate", because=LATER),
    # -- true of an earlier line because of a later write ---------------------
    Prevented("id.paused-and-open", "gate", because=LATER),
    Prevented("id.paused-and-gone", "gate", because=LATER),
    # RK1618. The fourth carrier's three, and the same reading: each is a pair of files a
    # single write could not have created, made true by whichever of the two ran second.
    Prevented("id.dismissed-and-open", "gate", because=LATER),
    Prevented("id.dismissed-and-gone", "gate", because=LATER),
    Prevented("id.dismissed-and-paused", "gate", because=LATER),
    Prevented("block.emptied", "gate", because=LATER),
    Prevented("block.reopened", "gate", because=LATER),
    Prevented("deps.retired", "gate", because=LATER),
    Prevented("deps.stale", "gate", because=LATER),
    Prevented("export.stale", "gate", because=LATER),
    Prevented("id.two-files", "gate", because=LATER),
    # RK1031. The write path already refuses `add --id <reserved>` — a reservation is in
    # `scan`, so `refuse_reuse` sees it like any other occurrence — which means this code is
    # never what a write creates. What reaches it is the declaration arriving *after* the
    # line: somebody reserves an address the backlog already carries.
    Prevented("id.reserved", "gate", because=LATER),
    Prevented("part.unexpected", "gate", because=LATER),
    Prevented("ref.mismatch", "gate", because=LATER),
    Prevented("section.orphan", "gate", because=LATER),
    Prevented("section.stale", "gate", because=LATER),
    Prevented("section.unpaired", "gate", because=LATER),
    Prevented("section.unreachable", "gate", because=LATER),
    Prevented("priority.block", "gate", because=LATER),
    Prevented("priority.block-empty", "gate", because=LATER),
    Prevented("priority.block-paused", "gate", because=LATER),
    Prevented("priority.block-unstarted", "gate", because=LATER),
    Prevented("priority.deferred", "gate", because=LATER),
    Prevented("priority.retired", "gate", because=LATER),
    Prevented("priority.shipped", "gate", because=LATER),
    Prevented("priority.unknown", "gate", because=LATER),
    # -- a hand edit or a merge ------------------------------------------------
    Prevented("block.format", "gate", because=HAND),
    Prevented("block.repeated", "gate", because=HAND),
    Prevented("block.unrecorded", "gate", because=HAND),
    Prevented("deps.format", "gate", because=HAND),
    Prevented("deps.unexpected", "gate", because=HAND),
    Prevented("id.duplicate", "gate", because=HAND),
    Prevented("id.format", "gate", because=HAND),
    Prevented("line.non-canonical", "gate", because=HAND),
    Prevented("line.unparsed", "gate", because=HAND),
    Prevented("priority.duplicate", "gate", because=HAND),
    # RK1265, and `id.duplicate`'s reason exactly one list over: `add` refuses a lead its
    # block already carries, and nothing renders a bullet with no bold head — so both states
    # arrive by a hand edit or a merge, which is what the gate is for.
    Prevented("criterion.duplicate", "gate", because=HAND),
    Prevented("criterion.shape", "gate", because=HAND),
    # RK1318, and the one criterion finding whose write path is not a criterion verb: the
    # address existed when the bullet was written, so `criteria._addressed` was right to
    # accept it and could not have known. What spends it is `block drop` (RK1316) or
    # `renumber` (RK1317), and both now carry the list — so what reaches the gate is a hand
    # edit, a textual merge, or a tree governed before either of them shipped.
    Prevented("criterion.orphan", "gate", because=HAND),
    # RK1266, and the twins of the two above: `non-goal add` refuses a lead the list already
    # carries, and nothing renders a bullet with no bold head — `scoping.Unshaped` is the
    # refusal that says so at the one verb that would have.
    Prevented("non-goal.duplicate", "gate", because=HAND),
    Prevented("non-goal.shape", "gate", because=HAND),
    Prevented("priority.shape", "gate", because=HAND),
    Prevented("ref.ambiguous", "gate", because=HAND),
    Prevented("ref.format", "gate", because=HAND),
    Prevented("ref.sigil", "gate", because=HAND),
    Prevented("section.ambiguous", "gate", because=HAND),
    Prevented("section.duplicate", "gate", because=HAND),
    Prevented("status.shipped", "gate", because=HAND),
    Prevented("status.unrepresentable", "gate", because=HAND),
    Prevented("remaining.format", "gate", because=HAND),
    Prevented("section.too-long", "gate", because=HAND),
    # -- created on purpose, with the door named in the same answer -----------
    Prevented("ref.unresolved", "gate", because=MEANT),
    Prevented("ref.missing", "gate", because=MEANT),
    Prevented("deps.block", "gate", because=MEANT),
    # RK1761. `add --dep` and `amend --add-dep` say it at write time and do not refuse: the
    # table may be about to be declared, and a refusal would order the two edits for nobody.
    Prevented("deps.sibling-undeclared", "gate", because=MEANT),
    Prevented("deps.collective", "gate", because=MEANT),
    # RK1287. `MEANT` for `deps.collective`'s reason exactly: it is a note and not a defect,
    # said because a report that omits without saying so reads as one that covered
    # everything — and the door beside it is the read that answers the whole question.
    # RK1551. `MEANT` again, and one step further: this reports a note the gate chose
    # *not* to make, so there is nothing for a write to refuse — the suppression is a
    # relationship between a design and a constraint, seen only where both are read.
    Prevented("non-goal.settled", "gate", because=MEANT),
    Prevented("read.priced", "gate", because=MEANT),
    # RK1434, and `RULE`'s reason pointed at two records instead of one: what this reports is a
    # relationship between a non-goal and a task, and neither write is in a position to see it
    # — `non-goal add` is composed against a backlog that may not hold the line yet, and `add`
    # against a scope the author is not reading. Only a pass over both at once can ask.
    Prevented("non-goal.reaches", "gate", because=RULE),
    # RK1433, and `MEANT` on the strength of the row that closes it: `ship --part` is the one
    # write that puts ⏳ on a line, it cannot compose the criterion (L4), and since this task
    # it names `criterion add --task <id>` in the same answer — which is what makes the gate
    # the backstop here rather than the only place the question is asked.
    Prevented("criterion.absent", "gate", because=MEANT),
)

#: The codes a write could refuse and does not. Asserted against the rows in both
#: directions, so closing one is a decision somebody writes down rather than a row quietly
#: changing state — RK491's rule for :data:`UNHELD`, applied to the other half of L1.
OPEN = frozenset()

CONFIG = """prefix = "RK"
[files]
roadmap = "ROADMAP.md"
changelog = "CHANGELOG.md"
improvements = "IMPROVEMENTS.md"
dismissed = "DISMISSED.md"
[criteria]
[non_goals]
"""
#: Two open lines under Block A, because `deps.collective` is *many* and one member is not
#: many: the probe adds a third and the finding is about what `Block A` then expands to.
ROADMAP = """# Roadmap

## Block A — The model

- 📋 **RK1** (deps: —) **A first symptom that is long enough** — Because of a reason. → §RK1
- 📋 **RK2** (deps: —) **A second symptom that is long enough** — Because of one more. → §RK2

## Block B — Authoring

## Non-goals

- **No web UI and no server.** Files and a CLI.
"""
LEDGER = """# Shipped

## Block A — The model

- ✅ **RK5** **An earlier symptom of some kind** — Because it was done.

## Block B — Authoring
"""
PROSE = """# Design rationale

## Block A — The model

### §RK1 The first design

A paragraph about the first thing, long enough to read as a rationale for it.

### §RK2 The second design

A paragraph about the second thing, long enough to read as a rationale for it too.
"""
#: Declared and empty, because that is what makes `premise.missing` a measurement (RK1618):
#: the door refuses a blank premise, and a probe of a refusal needs a store the write could
#: have reached. Nothing is filed here — an entry would be an id this fixture's own ids have
#: to step around, for a row that is about the write and not about the file.
DISMISSALS = """# Ruled out

## Block A — The model

## Block B — Authoring
"""
GOVERNED = ("ROADMAP.md", "CHANGELOG.md", "IMPROVEMENTS.md", "DISMISSED.md")


def project(root: Path) -> Config:
    """A throwaway project, plus the one `src/` a path claim is decided against (RK217)."""
    (root / "roadkeep.toml").write_text(CONFIG, encoding="utf-8", newline="")
    for name, body in zip(GOVERNED, (ROADMAP, LEDGER, PROSE, DISMISSALS)):
        (root / name).write_text(body, encoding="utf-8", newline="")
    (root / "src").mkdir()
    (root / "src" / "kept.py").write_text("x = 1\n", encoding="utf-8")
    return Config.discover(root)


def _probed() -> tuple[Prevented, ...]:
    return tuple(one for one in PREVENTION if one.probe)


# -- the closure, which is the deliverable ------------------------------------


def test_every_code_the_gate_can_emit_has_a_row():
    """A set any code can be missing from is one more docstring. `remedying.codes()` is the
    authoritative list — RK421 already holds it total over what the gate emits — so a code
    added tomorrow fails here until somebody says which side of L1 it falls on."""
    stated = set(codes())
    assert stated, "the remedy table stopped yielding codes: the closure is reading nothing"
    covered = {one.code for one in PREVENTION}
    assert covered == stated, {"emitted, no row": stated - covered, "row, not emitted": covered - stated}


def test_every_row_is_addressed_once_and_is_measured_or_declared():
    """The distinction the whole file rests on: a probe is a measurement and a sentence is a
    claim, and a row that carried both would let an opinion ride on a green test."""
    addressed = [one.code for one in PREVENTION]
    assert len(addressed) == len(set(addressed)), addressed
    for one in PREVENTION:
        assert one.state in ("refused", "open", "gate"), one.code
        if one.state == "gate":
            assert one.because and not one.probe, f"{one.code}: a gate row is a sentence alone"
        else:
            assert one.probe and not one.because, f"{one.code}: {one.state} needs a probe"


def test_the_open_rows_are_the_ones_named():
    assert {one.code for one in PREVENTION if one.state == "open"} == OPEN


def test_how_much_of_the_register_is_measured():
    """The number the next pass reads before it trusts a `gate` row. Stated as a bound, not a
    count: what matters is that a third of the table is measured and the rest is declared, so
    a reader knows which half they are standing on. Raising it is adding probes."""
    share = len(_probed()) * 100 // len(PREVENTION)
    assert 30 <= share <= 60, share


# -- the measurements themselves ----------------------------------------------


@pytest.mark.parametrize("row", _probed(), ids=lambda one: one.code)
def test_the_probe_measures_what_its_row_claims(row, tmp_path, capsys):
    project(tmp_path)
    before = {name: (tmp_path / name).read_text(encoding="utf-8") for name in GOVERNED}
    try:
        code = main(["-C", str(tmp_path), *row.probe])
    except SystemExit as ended:
        # The parser refusing a value it enumerates, which argparse does by ending the process
        # (RK1693, `composing.runs`' reading of RK1595): a choice refused there is refused at
        # the door, and the code it exits with is the answer a caller sees.
        code = 0 if ended.code is None else int(ended.code)
    capsys.readouterr()
    if row.state == "refused":
        assert code != EXIT_OK, f"{row.code}: the write accepted it"
        after = {name: (tmp_path / name).read_text(encoding="utf-8") for name in GOVERNED}
        assert after == before, f"{row.code}: refused and wrote anyway"
        return
    # `open` is the other measurement, and it has to be both halves: the write accepted the
    # input *and* the gate reports this code about what it left. Either alone would let the
    # row survive a change that closed it.
    assert code == EXIT_OK, f"{row.code}: the write refused it — the row is now `refused`"
    # Re-read: a `Config` caches the documents it parsed, and the gate has to judge what the
    # write left rather than what it found.
    reported = {finding.code for finding in lint(Config.discover(tmp_path)).findings}
    assert row.code in reported, f"{row.code}: the gate no longer reports it — {sorted(reported)}"
