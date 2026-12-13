"""`roadkeep.toml` — the format's variability, declared per project (RK3, L6).

Three real projects, one format: Shio numbers `SH` and has no strategy file, Turing
numbers `T` and has one, Cursarei keeps its roadmap under `docs/roadmap/`. The moment
any of that is hardcoded the tool serves exactly one repository, so everything that
differs is a key here and everything that does not is in :mod:`roadkeep.kernel.schema`.

Two decisions that matter more than the file format:

* **An unknown key is refused, never ignored.** A mistyped `symptom_max` that silently
  falls back to the default is a limit the author believes is in force and is not —
  the same failure the whole tool exists to remove, one layer down. Refusals are
  batched and name the allowed keys.
* **Config is found by walking up**, like git. A command run from a subdirectory has to
  reach the same backlog as one run from the root, or the answer depends on the shell's
  working directory.

Reading order: `roadkeep.toml` first, then `[tool.roadkeep]` in `pyproject.toml`. A
project that already has one config file does not need a second.
"""

from __future__ import annotations

import re
import tomllib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path, PureWindowsPath
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # a string annotation under `from __future__ import annotations` (RK261)
    from roadkeep.kernel.document import Document
from roadkeep.kernel.schema import (
    DEFAULT_GRAMMARS,
    DEFAULT_HEADING_WORD,
    DEFERRED,
    DISMISSED,
    DROPPABLE,
    IN_PROGRESS,
    MARKER_NAMES,
    OPEN_MARKERS,
    PARTIAL,
    REF_PREFIX_RE,
    REF_SEPARATOR,
    RETIRED,
    SHIPPED,
    UNDESIGNED,
    Dep,
    DepKind,
    Grammar,
    Schema,
)

CONFIG_NAME = "roadkeep.toml"
PYPROJECT = "pyproject.toml"

#: The governed files. A project declares the ones it has; the rest are absent,
#: not empty — `strategy` missing means Shio, not a Shio with an empty strategy. The
#: same is true of `deferred` (RK96), which is why it is not in :data:`DEFAULT_PATHS`:
#: a project that never pauses anything has no store, rather than an empty one.
#:
#: `decisions` is the sixth and the one adopters ask for by name (RK1269): read as this format
#: an ADR is the pair already written here — an id, a marker, one falsifiable claim and a
#: reason — and the only difference is the departure. A roadmap line leaves by three doors and
#: a decision leaves by one, being superseded, so nothing in that file is ever deleted and it
#: grows only by decisions somebody actually made. **A named role and not an open tuple**: a
#: role no machinery knows is a file with no schema, which is the convention this tool replaces.
#:
#: `dismissed` is the seventh (RK1618), and the one whose subject never was a task: `delivered`
#: says what a block shipped and `reversals` what it undid, and neither answers the third
#: question a proposal meets — *was this looked at already and deliberately not filed?* The
#: entry carries the subject, the reason and the premise it holds while, which is the field a
#: later commit breaks. Not the decisions file: a decision is a constraint the project chose and
#: a dismissal a finding it ruled out, and one list holding both makes *we decided X* and *we
#: checked Y* one kind of sentence.
ROLES = (
    "roadmap",
    "changelog",
    "improvements",
    "strategy",
    "deferred",
    "decisions",
    "dismissed",
)

#: The governed files a `→ §<anchor>` pointer may address (RK172). Both, because `[files]`
#: declares strategy as a governed role and a line pointing at it is already in the model.
#: Here rather than beside either reader, because the gate and `show` resolving against
#: different sets is exactly what RK186 was: one of them called a section the other found.
#: Order is where a design goes when there is none yet — improvements first.
#:
#: `decisions` is the third (RK1361), and it is the one file here that carries **both** —
#: the records and the prose about them. That is the difference between the two kinds of
#: body and not an exception to the shape: a design section says how the work was built and
#: is correctly deleted by the ship that finishes it, while a decision's body says what was
#: weighed and what it costs, which is the half no store keeps and the half no `ship`
#: deletes. Last in the order, because a design with nowhere to go still goes to
#: `improvements`: nothing derives this role, and every body in it is one a caller named.
PROSE_ROLES = ("improvements", "strategy", "decisions")

#: Where a **task's** design section may go — the subset of :data:`PROSE_ROLES` that answers
#: "this line has a rationale and it lives somewhere" (RK1361). Not the same question: a
#: pointer may address any prose file, and a design has two candidates. `decisions` is
#: deliberately absent, and that absence is the whole distinction the third prose role
#: introduced — a decision's body is written *about a decision*, so a `defer` that cannot
#: find a design file must not report a decisions file as somewhere the design could live.
DESIGN_ROLES = ("improvements", "strategy")

#: The roles whose records are **lines**, which the gate reads and `govern` measures a field
#: over (RK1279, RK1361). Stated, not derived: it was "a declared role that is not a prose
#: one" until `decisions` became both, and that derivation then failed the way it was written
#: to fail loudly and did not — reporting a widest over three files where four hold lines,
#: and accepting a limit the fourth already breaks. Two overlapping sets are what the format
#: has, so each is named.
#:
#: `dismissed` is the fifth (RK1618): a finding ruled out is filed as a line, so a file this
#: gate did not read would be the one place the format is a convention again — which is exactly
#: what the per-user memory directory holding twenty-five of them already was.
LINE_ROLES = ("roadmap", "changelog", "deferred", "decisions", "dismissed")

DEFAULT_PATHS: Mapping[str, str] = {
    "roadmap": "docs/ROADMAP.md",
    "changelog": "docs/CHANGELOG.md",
    "improvements": "docs/IMPROVEMENTS.md",
}

#: Where the strategy file goes when a scaffold is asked for one (RK1186). **Beside the table
#: and not in it**, and the difference is what that table is: it declares the layout a project
#: *has* when it declares none, so a `strategy` row made `Config.missing()` report an absent
#: strategy file on every unconfigured project — measured immediately, by the test that asserts
#: that layout. This says where `init --strategy` would put one, which is a scaffold's decision.
#:
#: Here rather than in `adopting`, because L6's own invariant says so: two modules may spell a
#: governed file's default name, and the one that scaffolds is not one of them.
STRATEGY_PATH = "docs/STRATEGY.md"

#: Where the deferred store goes when a scaffold is asked for one (RK1259). Beside the table
#: for :data:`STRATEGY_PATH`'s reason and for the one this file already gives above it: a
#: project that never pauses anything has no store rather than an empty one, so the layout it
#: *has* does not include this and the layout `init --deferred` writes does.
#:
#: The verb exists because the alternative is where the refusal lands. `defer` will not
#: scaffold on the way past — a store invented at the moment one is needed is a format decided
#: by a verb — so until this the remedy was a toml key and a skeleton no command offered to
#: write, read out at the moment a pause reason had just been composed.
DEFERRED_PATH = "docs/DEFERRED.md"

#: Where the decision record goes when one is asked for (RK1269). Beside the two above and for
#: their reason: a project that has recorded no decision has no file, and `declare decisions`
#: is what writes one — never a `ship --decides` on the way past, a store invented at the moment
#: one is needed being a format decided by a verb.
DECISIONS_PATH = "docs/DECISIONS.md"

#: Where the dismissed store goes when one is asked for (RK1618). Beside the three above and
#: for their reason: a project that has ruled nothing out has no file, and `declare dismissed`
#: is what writes one — never a `dismiss` on the way past, a store invented at the moment one
#: is needed being a format decided by a verb.
DISMISSED_PATH = "docs/DISMISSED.md"

_TOP_KEYS = frozenset(
    {
        "prefix",
        "ids",
        "ref_scheme",
        "files",
        "limits",
        "markers",
        "id_sources",
        "reserved_ids",
        "priority",
        "budgets",
        "ledger",
        "rules",
        "non_goals",
        # RK1265. The positive twin of the list above, governed on its own declaration.
        "criteria",
        "headings",
        "report",
        "claims",
        "refs",
        "tools",
        # RK1286. What the read that replaces reading the file may cost.
        "reads",
        "grammar",
        # RK1180. Which labels are standing categories rather than projects.
        "blocks",
        # RK1192. Whether the wired surfaces are held where they are, deliberately.
        "install",
        # RK1297. What a line may say has to be *present* before it can be finished.
        "requirements",
        # RK1496. What a commit here touches for reasons that are not the work.
        "history",
        # RK1682. What this project is called, for a reader that has only the folder name.
        "project",
        # RK1692. Whether a person's verdict is asked of shipped work, and from which entry.
        "validation",
        # RK1716. The sibling projects a dep may name as `<name>: <id>`.
        "projects",
    }
)
#: `[projects.<name>]` — a sibling project governed by roadkeep, whose ledger answers a dep
#: written `<name>: <id>` or `<name>: <id>–<id>` (RK1716). `path` is its checkout, absolute or
#: relative to this root, and a bare string is the same path; `git` is a remote fetched shallow
#: into a cache where no checkout exists, at `ref` or the default branch. Read, never written.
_PROJECTS_KEYS = frozenset({"path", "git", "ref"})
#: What a sibling may be called: a word a dep can spell before its colon, never a path.
_PROJECT_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\-]*$")
#: `[validation]` — where the question *has a person tried this* starts (RK1692). Declared
#: means governed, and the one key names the first ledger entry the question is asked of:
#: everything shipped before it is history and answers nothing. Absent, looking starts at the
#: next ship after the table was declared, which is the reading that needs no id chosen. An
#: id and never a date: the ledger is ordered by the ships that wrote it, and a date would be
#: a second ordering to keep true.
_VALIDATION_KEYS = frozenset({"from"})
#: `[history]` — what a reader of this project's commits may not take at face value (RK1496).
#: One key, because there is one such fact and it is a **declaration**: `unclosed` drops a
#: commit that touched governed files and nothing else, on the argument that such a commit is
#: the tool's own write. A project whose hook stamps a version into every commit has no such
#: commit — this repository is one (RK153) — so the filter that makes the report honest is
#: inert on the very fixture that proves the format.
#:
#: Declared and never derived, which is the whole of the choice. The alternative was asking a
#: diff whether a one-line change looks like a version bump, and cleverness in a history reader
#: is how a false negative gets written; *the files my own pre-commit touches* is a fact about
#: somebody's repository and not one roadkeep may encode. So the project that has a hook says
#: so, once, in the file every other per-project rule is read out of (L6).
_HISTORY_KEYS = frozenset({"incidental"})
#: `[grammar.<role>]` — the shape of a role's records, which L6 declared everything about
#: except (RK1064). Three keys and no fourth: what a record starts from, which markers it
#: may carry, and which slots it does without. `states` is not among them — whether a file
#: *is* a status is a fact about the tool's own roles, so a project may reshape a line and
#: never invent a state for which no verb exists.
_GRAMMAR_KEYS = frozenset({"extends", "markers", "drop"})
#: `[tools]` — what one served tool may cost a session (RK1059). Its own table and not a
#: `[budgets]` entry, because every key there is a **path** and this cost is not a file: it
#: is composed per session from the parser, the config and the `TOOLS` table, so an entry
#: under a name no file has would break the one thing that table's refusals can say.
#:
#: Per tool and not per list, which is the decision RK464 deliberately left open. A ceiling
#: on the total fails on whichever tool is added last and names nothing; a per-tool one is
#: refused by the tool that grew, which is the tool whose description somebody just edited —
#: and `cost --tools` already ranks them, so the read that composes the fix exists.
_TOOLS_KEYS = frozenset({"characters", "session"})
#: `[reads] brief` — what the one read that replaces reading the file may cost (RK1286). Its
#: own table and not a `[budgets]` entry, for `[tools]`' reason exactly: every key there is a
#: **path**, and a brief is composed per call from the line, its design, the deps, the
#: non-goals and four allowances. Not `[limits]` either — that table is the widths of the
#: fields a line carries, and this is the size of an answer about one.
_READS_KEYS = frozenset({"brief", "list", "show"})
#: `[install]` — whether this project holds its wired launcher, hook and skill at the version
#: they are, where a version names **the commit that wrote them** and not a release (RK1192,
#: RK1543). Its own table and not a `[rules]` entry, because every key there is a prose rule
#: one governed *file* is not held to, and this is about the harness around them.
#:
#: The clause is in the sentence a listing prints because that is where the question is asked
#: (RK1543). roadkeep stamps a patch number into `__init__.py` on **every commit** (RK153) and
#: cuts no releases: 1,746 commits and one tag, and the action, the plugin and a checkout are
#: all consumed by ref. So `pinned = true` pins a commit's stamp, `wired` records the commit
#: that last wrote the surfaces, and an adopter reading either is holding a revision — which
#: changes what pinning means and was nowhere written down.
_INSTALL_KEYS = frozenset({"pinned", "enforced", "wired"})
#: `[claims]` — how long a claim on a line reads as held (RK151). Its own table for the reason
#: `[headings]` has one: a bare `held` beside `prefix` would read as one of the limits, and it
#: is not a limit on any field — it is the one number in the claim mechanism that is a
#: judgement about how long work takes.
_CLAIMS_KEYS = frozenset({"held"})
#: `[requirements]` — the words a `(requires: …)` group may draw on (RK1297). Its own table for
#: `[markers]`' reason: the vocabulary is one part of a shape whose other parts are a caller's
#: (`pick --have`) and a line's, and a bare `requirements` beside `priority` would read as a
#: list this backlog is subject to rather than one its lines quote from. `declared` takes a
#: list of words or a table mapping each to what having it means (RK1467), and the second is
#: what a refusal quotes: a caller told a whole line is withheld for `upstream` can weigh that
#: only if something says what `upstream` was declared to be.
_REQUIREMENTS_KEYS = frozenset({"declared"})
#: `[headings]` — the word a project files work under (RK75). Its own table and not a top
#: key, because the heading is a shape with more than one part and the next question about
#: it (a sub-block that carries no word at all) belongs under the same heading.
_HEADING_KEYS = frozenset({"word", "permanent"})
#: `[ids]` — the shape of an id, where a project already spells one the format refused
#: (RK106). Its own table for the reason `[headings]` is: the spelling has more than one
#: part, and a bare `pad` beside `prefix` would read as one of the limits.
_IDS_KEYS = frozenset({"pad", "suffix"})
#: `[non_goals]` — the two fields the roadmap's other bullet has (RK70). Opt-in for RK66's
#: reason: two live corpora wrote theirs as free prose, and a default that reported findings
#: on the first run is a gate that gets bypassed instead of adopted.
_SCOPE_KEYS = frozenset({"lead", "why"})
_BUDGET_KEYS = frozenset({"lines", "bytes"})
#: Which slots the ledger's lines carry (RK43, RK48). Its own table because the shape of a
#: file is one decision with two parts, and `markers.ledger` put half of it under a heading
#: that cannot name the other half: a symptom is not a marker.
_LEDGER_KEYS = frozenset({"marker", "symptom"})
#: The rules a role may switch off (`[rules.<role>]`, RK52). Not limits, because they
#: are not numbers, and not `[ledger]`, because that table says which *slots* a line has.
#: `ref` joins them for RK66's reason: whether a line must point at a rationale section is
#: a convention, not a fact about the format, and a project that documents the opposite one
#: gets a finding for obeying itself.
_RULE_KEYS = {
    "one_sentence": "one_sentence",
    "terminator": "terminator",
    "ref": "ref_required",
}
_LIMIT_KEYS = {
    "symptom": "symptom_max",
    "why": "why_max",
    # What a partial entry's qualifier may cost (RK121). Per project like every other
    # limit (L6): `local half` and `the SH22 half` are one corpus's answer to "which part",
    # and a project whose halves have longer names has not made the qualifier a summary.
    "part": "part_max",
    "line": "line_max",
    # A section is prose, so its budget is words and its shape is a width (RK9).
    "section": "section_max",
    "prose": "prose_width",
}
_MARKER_KEYS = frozenset(
    {
        "open",
        "shipped",
        "retired",
        "deferred",
        # RK1618. The fifth file that states a status, and the fifth glyph a project may
        # spell its own way — for `deferred`'s reason exactly: a marker the package chose
        # would be this tool declaring a state in somebody else's file (L6).
        "dismissed",
        "undesigned",
        "working",
        "partial",
    }
)
# The invisible ones. A marker carrying U+FE0F renders identically and compares
# unequal, so a config that declares one puts every line in the file permanently
# out of round-trip. Refuse it where it is typed.
_INVISIBLE = {"️": "U+FE0F", "‍": "U+200D", "​": "U+200B"}


@dataclass(frozen=True, slots=True)
class Budget:
    """A file that is loaded every turn, and what it is allowed to cost (RK30).

    Declared here rather than in the file's own prose, which is the arrangement that let
    Shio's `agents.md` reach 186 KB while stating a 150-line rule at the bottom of itself:
    a budget nothing reads is a budget nothing enforces. Both numbers are optional and at
    least one is required — an entry that declares neither is refused, because it would
    read as a budget and hold nobody to anything.
    """

    path: Path
    lines: int | None = None
    #: Size on disk. Bytes and not tokens: the tool guesses at nothing, and 186 KB was the
    #: measurement that started this — roughly 46k tokens, spent on every single turn.
    bytes: int | None = None


def spent(raw: bytes) -> dict[str, int]:
    """What an always-loaded file costs, in the two units `[budgets]` declares (RK30).

    Bytes and not text, for the reason the gate reads them that way: a budget is about what
    a loader pays, and an instruction file is not a format this tool has any business
    decoding (L4). Here rather than in either reader, because the gate that refuses the
    overrun (RK30) and the read that reports the room before an edit (RK345) are two callers
    of one measurement — and two spellings of it would be the disagreement RK50 removed.

    **The terminator is normalised out and nothing else is** (RK1105). Counted raw, the byte
    number is a fact about the *checkout*: one commit of claude-tray's `AGENTS.md` is 24310
    bytes with CRLF and 23999 with LF under `core.autocrlf=input`, so a ceiling moves 311
    bytes per machine while `git diff` shows nothing, and a commit one byte inside its budget
    passes on the runner and is refused on the desk. A budget is a fact about the commit —
    that is what a reviewer reads and what CI gates — so `\\r\\n` is counted as the `\\n` the
    repository stores. What this checkout pays over that is real and is not dropped in
    silence: :func:`translated` is the difference, which `lint` states as a note and
    `budget` prints beside the number.
    """
    counted = raw.replace(b"\r\n", b"\n")
    return {"lines": counted.count(b"\n") + (0 if counted.endswith(b"\n") or not counted else 1),
            "bytes": len(counted)}


def translated(raw: bytes) -> int:
    """How many bytes this checkout carries that :func:`spent` did not count (RK1105).

    One per `\\r\\n`, which is the whole difference between the two measurements — a lone `\\r`
    is a byte in its own right in both, and `char.mixed-endings` is what has something to say
    about a file carrying two conventions.
    """
    return raw.count(b"\r\n")


@dataclass(frozen=True, slots=True)
class Scope:
    """What a governed non-goal may say, when a project declares its list governed (RK70).

    Two numbers and no marker, no id and no pointer: a non-goal has no lifecycle to state.
    The list is eight lines that change once a year, and an id would buy them a retirement,
    a rename and a second file to disagree with — so the lead *is* the address.
    """

    #: The bolded head, which is what a `brief` prints and what a duplicate is judged on.
    lead: int = 80
    #: The rest of the bullet. Longer than a task's `why` and not one sentence: the corpus
    #: argues these in two, and the file has no rationale section to send the second to.
    why: int = 320


@dataclass(frozen=True, slots=True)
class Sibling:
    """One `[projects.<name>]` entry (RK1716): where its ledger is read from.

    ``path`` wins where it is a directory on this machine, being fast and offline; ``git`` is
    what answers everywhere else, a CI runner included. Either may be absent, not both.
    """

    name: str
    path: Path | None = None
    git: str | None = None
    ref: str | None = None


@dataclass(frozen=True, slots=True)
class Project:
    """What a project says it is called, where it declared `[project]` (RK1682).

    A folder name is a fact about a path, and for a worktree it is the wrong one:
    `viglet/turing/2026.3` and `viglet/turing/2026.2` are one product and a junction named
    `latest` is a third name for one of them. Nothing else in the format lets that repository
    say *Turing*, and an unknown key is refused, so there was no informal version to adopt
    first — the table either exists in the schema or the field cannot be written at all.

    **Every field optional**, for `[non_goals]`' and `[criteria]`' reason: a default that
    reports a finding on the first run is a gate that gets bypassed rather than adopted. So
    declaring the table says only that this project has an identity to state, and each row is
    written when there is something true to put in it.

    Read and never composed. Nothing here is defaulted from the directory name, which would be
    the same guess one layer in, told apart from a declaration by nothing.
    """

    #: What the project is called, as a reader would print it in a list.
    name: str = ""
    #: One line about what it is. A row in somebody's listing, not a README paragraph.
    description: str = ""
    #: One emoji, for the same row where a name is too wide. Held to a width and not to a
    #: grapheme count: segmentation is a table this tool does not carry and would not take a
    #: dependency for (L2's economics), so the limit is the check. It stays worth declaring
    #: beside :attr:`logo` (RK1683): the fallback when the file is missing has to be
    #: something, and *nothing* is a hole in a row.
    icon: str = ""
    #: The project's actual mark, as a path **relative to the project root** and spelled with
    #: forward slashes (RK1683). Its own key and never an overloaded `icon`: a string that is
    #: sometimes a grapheme and sometimes a path is two schemas sharing one name, and every
    #: reader would have to tell them apart by sniffing.
    #:
    #: Held to shape and containment and **not to existence** — see :func:`_logo`, and the
    #: width the other three carry is deliberately absent: a path is not printed in the row,
    #: so there is no listing it can crowd, and the only thing a number here would refuse is
    #: a deep directory somebody chose.
    logo: str = ""

    def __bool__(self) -> bool:
        """Whether the table says anything, an open-and-empty one being a legal state."""
        return bool(self.name or self.description or self.icon or self.logo)


@dataclass(frozen=True, slots=True)
class Identity:
    """What each `[project]` row may cost, declared in `[limits]` beside the others (RK1682).

    Here rather than in `[project]` itself, which cannot hold both: `name` is the row and a
    `name` limit would be the same key twice. Here rather than in :class:`~roadkeep.kernel.
    schema.Schema` too, and that is the load-bearing half — the kernel is *one template, the
    task line*, and a project's own name is not a field of one. So these three are read onto
    the config and never reach the schema, and `[limits.<role>]` refuses them: a project has
    one name, and a per-file one would be an identity that disagrees with itself.

    **Counted in UTF-16 code units**, like every other width here, which the icon makes
    load-bearing rather than pedantic: a flag is two units and a ZWJ sequence more, so a limit
    written in characters would refuse emoji this accepts.
    """

    #: A label, so the two lists' `lead` measured on the same corpus.
    name: int = 60
    #: A sentence, so a task's `why`.
    why: int = 200
    #: One emoji, whole. The longest single grapheme anybody writes is a ZWJ sequence with two
    #: skin-tone modifiers, which measures 15; 16 clears it and refuses a word.
    icon: int = 16


@dataclass(frozen=True, slots=True)
class Validation:
    """Where this project asks whether a person tried what it shipped (RK1692).

    `start` is the table's `from` — a word Python keeps — and **None** is not an absent answer
    but the other one: looking starts at the next ship after the table was declared, which is
    read out of the history rather than chosen.
    """

    start: str | None = None


#: `[project]` — a name, a sentence, a glyph and the file the glyph stands in for. Anything a
#: reader wants beyond those is a fact about *how* the project is read, which belongs to the
#: reader. Three of the four are values held to a width; `logo` is a path held to a shape.
_PROJECT_KEYS = frozenset({"name", "description", "icon", "logo"})
#: The `[limits]` keys that bound `[project]` rather than a task line, mapped to their field
#: on :class:`Identity`. `description` is bounded by `why` because it is the same measurement
#: — one sentence about one thing — and a second number would be the same corpus read twice.
_IDENTITY_KEYS = {"name": "name", "description": "why", "icon": "icon"}
#: What `[limits]` accepts whole — the line's widths and the identity's. One name, because
#: `_reject_unknown` is the single gate on this file and `describing.TABLES` is a projection
#: of its call sites: a union composed at the call would be a set no reader could follow back.
_LIMITS_ACCEPTED = frozenset(_LIMIT_KEYS) | frozenset(_IDENTITY_KEYS)


#: `[claims] held`, in **minutes** — how long a claim reads as held before a later caller
#: steps over it (RK119, RK151). An hour by default: long enough that a worker mid-task still
#: holds the line, short enough that a claim nobody released clears inside one session.
CLAIM_HELD = 60
#: The longest window this will accept. The reason there is an expiry rather than a lock is
#: that a killed worker must not take a line out of the backlog for ever, so a window nobody
#: would wait out is the defect coming back under a config key (RK151) — one working day is
#: where that starts, an abandoned claim past it surviving a night. It is also what turns the
#: unit into a refusal: `held = 3600`, meant as seconds, is refused rather than obeyed.
CLAIM_HELD_MAX = 480


class ConfigError(ValueError):
    """Every problem with the file, not the first one found.

    An **unknown key adds a clause** (RK1150), and it is about this process rather than about the
    file: `unknown key 'headings.permanent' (allowed: headings.word)` is every word true, and the
    conclusion it invites — delete it, or fix a config that is already right — is wrong whenever
    the key belongs to a *later* roadkeep than the one reading. Reached from Shio, where the
    server resolves this package from the plugin cache and the project from a checkout.

    A key nothing ever declared is a typo and a key this build predates is an upgrade; the file
    cannot tell them apart, so both are named and the command that decides it is carried the way
    every `lint` finding carries one (RK14/15). Once per refusal and not once per key: three
    unknown keys are one skew, and the same sentence three times reads as three problems.

    **Which is why the keys it is about are printed last** (RK1610). The clause is appended to
    the whole message, so it reads as being about whatever the message ends on — true while
    every problem about a key was an unknown one, and false the moment a *misplaced* key could
    be reported beside it: a reader met `the header above it is what to move — unknown to this
    build: a typo…`, where the second half is about the other key entirely. Ordered rather than
    attached per problem, because attaching it per problem is exactly the three-times repetition
    the paragraph above rejects.

    :attr:`problems` keeps file order. Only the rendering moves, and only for the skew's own
    subject — a reader looking at the tuple sees the file, and a reader looking at the sentence
    sees the clause beside what it explains.
    """

    def __init__(self, problems: tuple[str, ...], path: Path | None = None) -> None:
        self.problems = tuple(problems)
        self.path = path
        where = f"{path}: " if path else ""
        skew = _skew(self.problems)
        said = self.problems
        if skew:
            said = tuple(
                sorted(said, key=lambda one: one.startswith("unknown key"))
            )
        super().__init__(where + "; ".join(said) + skew)


class Unwritable(ConfigError):
    """A write to this file the file's own parser would refuse, caught before it lands.

    RK1533 gave `govern` the rule and RK1576 gave it to the other four writers: **render what
    would be written, read it back, and refuse the whole write when the read says no.** It is
    :class:`~roadkeep.kernel.document.Document`'s round-trip (L3) for the one governed file
    that is not Markdown, and it is not optional here for a reason the other files do not have
    — *every verb reads this one*, `govern` among them, so a write that lands unreadable
    cannot be undone by a command and the repair is the hand edit the guard denies.

    What the caller is handed is the parser's own sentence. `config.py` owns the cross-key
    rules — three in `[markers]`, one in `[tools]` — and states each in words written for the
    author; a second wording composed at a write site would be two spellings of one rule.

    :attr:`what` is the caller's half and the only half that differs: `tools.characters =
    80000`, `declaring deferred`, `opening [non_goals]`. It leads the sentence because it is
    what the author typed, and it is a string rather than a pair of fields because the four
    writers have four shapes and none of them is an assignment twice over.
    """

    def __init__(self, what: str, said: str) -> None:
        self.what = what
        self.said = said
        super().__init__(
            (
                f"{what} would leave roadkeep.toml unreadable: {said} — nothing was "
                f"written, because every verb reads this file and one that lands here "
                f"cannot be undone by a command",
            )
        )


def readable(text: str, root: Path, source: Path | None, what: str) -> None:
    """Raise :class:`Unwritable` unless ``text`` is a config this parser would read (RK1576).

    Against the **composed string** and never against the file: the point is to know before
    the bytes land, and a check that read the disk afterwards would be reporting a state it
    had just created. One `Config.parse` of what the writer built, which costs a TOML parse of
    a file every command already parses once.

    Primitives and not a `Config`, because one of the four callers has not got one:
    `installing.record_wired` is handed the config's path and a version, the project it is
    recording into being the tree `install` just wired rather than the one this process was
    discovered in.
    """
    try:
        Config.parse(tomllib.loads(text), root, source)
    except ConfigError as refused:
        # Without the source path it prefixes: the caller knows which file they are governing,
        # and an absolute path in a message is about a machine rather than about a project —
        # which is the rule `provenance.invocation` states and every report here keeps.
        said = str(refused).removeprefix(f"{source}: ") if source else str(refused)
        raise Unwritable(what, said) from refused
    except tomllib.TOMLDecodeError as broken:
        # A composed line that will not lex at all, which no argument these verbs take should
        # produce — and if one ever does, this is the moment it costs nothing.
        raise Unwritable(what, f"the file would not parse as TOML: {broken}") from broken


#: The three bytes a Windows editor writes ahead of a UTF-8 file, which `tomllib` refuses by
#: specification — and refuses at line 1, column 1, where the statement is correct.
_BOM = b"\xef\xbb\xbf"


def _marked(path: Path, broken: tomllib.TOMLDecodeError) -> Exception:
    """A TOML refusal, re-read as the byte that caused it where that is what it is (RK1030).

    `Invalid statement (at line 1, column 1)` is `tomllib` answering about the first thing it
    could parse, which is `prefix = "RK"` — correct, and pointing at a line with nothing wrong
    with it. What is wrong is three bytes no editor shows, in the file a project writes before
    it has run anything, and on Windows the default route writes them: PowerShell 5.1's
    `Set-Content -Encoding utf8` and `Out-File` both add the mark.

    **Named and not stripped**, which is the difference from :func:`roadkeep.verbs.reading`'s
    answer to the same byte one file over. A prose field is a sentence somebody typed and the
    mark is the encoder's; this file is the project's own declaration, and a tool that quietly
    accepted one encoding variant of it would teach nothing — the author would meet the mark
    again in `git diff`, in their editor's next save, and in whatever reads the file next.

    Every other TOML error is handed back exactly as `tomllib` wrote it: this reads the bytes
    only after a refusal, and only to answer the one question the refusal could not.
    """
    try:
        if not path.read_bytes().startswith(_BOM):
            return broken
    except OSError:
        return broken
    return ConfigError(
        (
            f"the file opens with a byte-order mark (U+FEFF), which TOML has no reading "
            f"for — so the refusal below is about the first line it could parse and not "
            f"about anything wrong with it ({broken}). Re-save it as UTF-8 without a BOM; "
            f"in PowerShell, `Set-Content -Encoding utf8` and `Out-File` both write one",
        ),
        path,
    )


#: Every argument this CLI takes that carries a path, and which directory it is read from
#: (RK1103). RK1101 stated the rule for one verb and this is the reading that says where else
#: it applies — and the answer it produced is that there are **three** classes and not two.
#:
#: * ``project`` — names a file of the project, so a relative one is resolved against the root
#:   by :meth:`Config.locate`. `-C` selects the project and never the working directory, and
#:   over MCP the two are never the same tree.
#: * ``caller`` — names a file to *read from*, the way `cat` does. The caller's own, relative
#:   to the caller. Resolving one against the root would be a rule about somebody else's shell.
#: * ``repo`` — repo-relative **text**, and never resolved at all. A claim's scope becomes a
#:   `git add --` argument matched against what git reports, which is repo-relative already;
#:   resolving it would make `src/` absolute and stop it covering `src/a.py` (RK495). git's
#:   merge driver passes `%O`, `%A`, `%B` and `%P` under its own contract, which is this class
#:   arrived at from the other side.
#:
#: Held by `tests/test_config.py` against the parser, so a key naming no argument is a failure
#: rather than a classification that quietly stopped applying — the rule `_DIVERGENT` has.
#: What that test **cannot** say is that the table is complete: no property of an argparse
#: argument marks it as carrying a path (`--with` is `alongside`, `install --source` reads as
#: neither), so the guard is a scan for the obvious spellings and the rest is this list. That
#: limit is stated rather than papered over: a new path argument spelled `--out-dir` is caught,
#: one spelled `--target` is not.
PATH_ARGUMENTS: Mapping[str, Mapping[str, str]] = {
    # `-C` is the caller's, and it is the one row worth saying out loud: the flag that selects
    # the project is itself read from the process's directory, because there is no project to
    # be relative to until it has been answered. Every `project` row below is relative to what
    # this one found.
    "": {"directory": "caller"},
    # Both capture paths are the caller's, exactly as `replay`'s is (RK1141, RK1142): the file
    # lives under the project, and what is handed to the process is a path the process resolves
    # — a `-C` elsewhere does not make somebody's argument project-relative.
    "add": {"section_body_file": "caller", "capture": "caller"},
    "capture filed": {"path": "caller"},
    # `add`'s row one door over (RK1655): the design a reopen writes in the same
    # transaction is read from a file the caller names, and a path handed to this process
    # is one the process resolves.
    "reopen": {"section_body_file": "caller"},
    # A file *of the project* and resolved against its root (RK1264): this names where a
    # governed file is to be created, which is the same class every `[files]` value is — and
    # over MCP the caller's directory is not the tree `-C` selected, so the caller class would
    # put a role's file wherever the harness happened to launch this process.
    "declare": {"path": "project"},
    # A sibling's checkout, named relative to this project (RK1762): the path is written into
    # `[projects]` beside every other key there, which resolves against the config's root.
    "project add": {"path": "project"},
    "section add": {"body_file": "caller"},
    "section amend": {"body_file": "caller"},
    "merge": {
        "base": "repo",
        "ours": "repo",
        "theirs": "repo",
        "path": "repo",
    },
    "claim": {"path": "repo", "add_path": "repo"},
    # Two classes on one verb, and the pair is what makes the distinction concrete (RK1190):
    # `--file` names an every-turn file *of the project* and is resolved against the root,
    # while `--body-file` is a draft the caller is holding and is read the way `cat` reads one.
    "budget": {"file": "project", "body_file": "caller"},
    # The same `--file` one verb over (RK1272), and the same class: a `[budgets]` entry is
    # addressed by the path the config declares, which is project-relative by construction.
    "govern": {"file": "project"},
    "replay": {"path": "caller"},
    "adopt": {"path": "project", "alongside": "project"},
    "install": {"source": "caller"},
    # The three the scan below cannot see and this table did not name (RK1627). All `project`,
    # which is what they already do — `splice_into` resolves a target as `config.root / name`
    # and `--recorded-in` is asked of the repository as `path.missing` — so what was missing is
    # the *declaration* and never the behaviour. Found by the census of composed fields, which
    # is the register that asks what stands between an argument and a file: a path row whose
    # class nothing states is the question this table exists to answer, unanswered.
    "export": {"readme": "project", "site": "project"},
    "ship": {"recorded_in": "project"},
}

#: The dest spellings a scan can recognise as a path, which is the partial guard above.
PATH_SPELLINGS = ("path", "paths", "file", "files", "directory")


def role_door(role: str, *, restoring: bool = False) -> str:
    """The door every refusal over an undeclared role names, spelled once (RK1674).

    Not `declaring`, which `sections` and `authoring` each already spell for a different
    question — and `deferring` imports the first, so the name shadowed this one there and every
    `defer` onto an unopened store raised a `TypeError` instead of refusing.

    Five refusals say *this project declares no <role> file*, and RK1670 gave two of them the
    door by hand while `dismissing.NoStore` already had a third spelling of it — so the verb
    written for this refusal was named three ways and missing at two sites. One function, and
    each site places the clause in its own sentence.

    Only where :func:`declarable` says the call would land. The door is a *command*, and a
    command printed where it refuses is the defect every composed door in this package is
    swept for.

    ``restoring`` is the role whose key is already there and whose file is not (RK1675): the
    same call writes the file alone, and a sentence claiming it writes the key too would name
    a diff a reviewer then looks for and does not find.
    """
    from roadkeep.provenance import invocation  # noqa: PLC0415 - RK260, the refusal path only

    written = "the file its `[files]` key names" if restoring else "the file and the `[files]` key"
    return f"`{invocation()} declare {role}` writes {written}"


def declarable(config: Config, role: str) -> bool:
    """Whether `declare <role>` lands on this project, which is when :func:`role_door` is named.

    A **typo** does not, and was met by running the door rather than reading it (RK1674):
    every `--role` flag argparse does not constrain reaches `Config.path`, so `section drop
    --role strategey` was offered `declare strategey`, which `declare` refuses as neither a role
    nor a table.

    A role **declared with its file gone** does since RK1675, which is why the question is
    `on_disk` and no longer `has`: `declare` writes the file at the path the key names, so the
    one state it used to refuse with nothing to offer is now the state it answers.
    """
    return role in ROLES and not config.on_disk(role)


@dataclass(frozen=True, slots=True)
class Config:
    """Where the governed files are, and which format they are written in."""

    root: Path
    schema: Schema = field(default_factory=Schema)
    paths: Mapping[str, Path] = field(default_factory=dict)
    #: Files to scan for ids beyond the governed four (RK4). This repository keeps
    #: task ids in `agents.md`, and an id the scan misses is an id that gets reused.
    extra_id_sources: tuple[Path, ...] = ()
    #: Ids this project has spoken for without writing them as a line (RK1031). Shio reserves
    #: one per **epic** — `SH25`, `SH62` — each owning a sub-range whose sub-tasks ship under
    #: their own numbers, so the epic id is never a task and never an entry; it exists so a
    #: reader can name a body of work in one token.
    #:
    #: Declared and not inferred, because a reservation and a typo are the same string: the
    #: deriver skips these because they **are** taken, the gate stops reporting them as spent,
    #: and an id that is not on the list still fails exactly as it did.
    reserved: tuple[str, ...] = ()
    #: What jumps the queue, in order: an id or a `Block X`, and nothing else (RK11).
    #: *Declared*, because the alternative is a "## Priority queue" section written in
    #: prose — which Shio has, and which a tool that reads it would be interpreting
    #: rather than validating (L4).
    priority: tuple[str, ...] = ()
    #: Always-loaded files and what each may cost (RK30). Not a governed role: the tool
    #: writes none of these, it only refuses to let one grow unwatched.
    budgets: tuple[Budget, ...] = ()
    #: `[grammar.<role>]` — the shape of one role's records, where a project declares one
    #: (RK1064), keyed by role and applied by :meth:`schema_for`. Empty is every project
    #: that has not spoken about a shape, and then the grammars the tool ships are what
    #: apply: a role nobody declared is not a role without one.
    grammars: Mapping[str, Grammar] = field(default_factory=dict)
    #: `[tools] characters` — what one served tool may cost the session that connects the
    #: server (RK1059), or **None** where the project declares none, which is every project
    #: that does not serve the surface and every one that has not looked at the number yet.
    #: The same argument `budgets` makes about a resident file, about the schema: a cost
    #: nobody counts is a cost that moves, and every flag added to a served verb spends it
    #: in an edit whose diff shows one argument.
    #: What one brief may cost a tool result, in UTF-16 code units (RK1286). `None` where the
    #: project declared none, which is every project until it looks: the read exists to fit in
    #: one tool result, and until this nothing said what that was — the same absence RK30 named
    #: about a resident file and RK1059 about the served schema.
    brief_read: int | None = None
    #: `[reads] list` — what a whole-file listing may cost, in UTF-16 code units (RK1476).
    #: `brief`'s argument over the answer that has no id: `list` with no `--block` prints the
    #: file, and on a measured project the ledger's listing was 117,815 characters — composed,
    #: returned, and then refused by the transport, which is a refusal roadkeep never learns
    #: about because it exited 0 having answered. So the only bound that can exist is one the
    #: verb applies to itself. `None` where the project declared none, which is every project
    #: whose files are still short enough that nobody has looked.
    list_read: int | None = None
    #: `[reads] show` — what one join of several ids may cost, in UTF-16 code units (RK1685).
    #: `list`'s argument for the answer whose width the caller chose: `show` takes one id or
    #: several, and a call naming forty of them composes a payload the transport refuses while
    #: roadkeep exits 0 having answered. That the caller named every id narrows the blame and
    #: not the bytes — the ceiling still has to be one the verb applies to itself, because it
    #: is the only party that learns the answer did not arrive. `None` where the project
    #: declared none, which is every project until a fan-out is wide enough to look.
    show_read: int | None = None
    tool_characters: int | None = None
    #: `[tools] session` — what the whole served surface may cost at the handshake: every
    #: tool plus the instructions, which is the figure `cost --session` prints (RK1097).
    #: **None** where the project declares none, and separate from `characters` because they
    #: refuse different edits — one description growing, against the list growing by one more
    #: verb that is individually unremarkable. Measured across three projects before it was
    #: offered: the count is 52 in all of them and the totals differ by 1.4%, so this is a
    #: number about the package a project installs and not about the project.
    tool_session: int | None = None
    #: `[limits.<role>]` — the numbers one file is held to instead of the shared ones
    #: (RK50), keyed by role and applied by :meth:`schema_for`. Empty is the common case:
    #: a project declares one only where a file's economics differ, which in practice is a
    #: ledger of history against a roadmap refused at insertion.
    limits: Mapping[str, Mapping[str, int]] = field(default_factory=dict)
    #: `[rules.<role>]` — a prose rule one file is not held to (RK52), applied by
    #: :meth:`schema_for` alongside that file's limits.
    rules: Mapping[str, Mapping[str, bool]] = field(default_factory=dict)
    #: `[refs]` — the namespace a prose role's outline addresses live in (RK340), keyed by
    #: role and applied by :meth:`schema_for`. Empty is every project that has not declared
    #: one, and the behaviour is exactly what it was: one flat set of addresses across both
    #: prose files, which is right for a project whose two files never collide and is the
    #: `section.ambiguous` nothing could configure away for the one where they do.
    refs: Mapping[str, str] = field(default_factory=dict)
    #: `[non_goals]` — declared when this project's non-goals are governed too (RK70), and
    #: **None** when they are prose, which is what every project's were before it opted in.
    non_goals: Scope | None = None
    #: `[criteria]` — the same two numbers about the **positive twin** (RK1265): what must be
    #: true for a block to be finished, where a non-goal says what is not built. Opt-in for the
    #: reason that one is, and separately: a project may govern one list and not the other, and
    #: a criterion that inherited the non-goals' limits would be judged by numbers measured on
    #: a different corpus.
    criteria: Scope | None = None
    #: `[project]` — what this project calls itself (RK1682), and **None** where it has not
    #: said: a reader of many checkouts then knows it is holding a folder name rather than a
    #: name, which is the distinction the table exists to make.
    project: Project | None = None
    #: `[validation]` — **None** where this project has not asked whether a person tried what
    #: it shipped (RK1692), which is the state `unvalidated` answers with no list at all: a
    #: project adopting the question finding its whole history in it has been handed a backlog
    #: nobody will start, the adoption gate `[criteria]` is opt-in against.
    validation: Validation | None = None
    #: `[limits] name/description/icon` — the widths those three rows are held to. Always a
    #: value, unlike the table it bounds: a limit undeclared is this build's number, and only
    #: the identity itself is opt-in.
    identity: Identity = field(default_factory=Identity)
    #: `[report] upstream` — where a capture of a defect *in this tool* would be filed
    #: (RK87), as `owner/repo`. Configuration and not a constant, so a fork reports to
    #: itself (L6); **None** means `report --issue` refuses rather than guessing a
    #: destination, since a wrong one is a private repository's contents in a stranger's
    #: tracker. Nothing is ever sent from here — this only addresses the command a person
    #: runs.
    upstream: str | None = None
    #: `[history] incidental` — paths a commit here touches for reasons that are not the work
    #: (RK1496), posix-separated and relative to the root. Read beside the governed files by
    #: `unclosed`, so a commit that amended a roadmap line and got a version stamped into it by
    #: a hook still reads as the tool's own write. Empty on every project without such a hook,
    #: which is the ordinary case and the one RK1473 was measured on.
    incidental: tuple[str, ...] = ()
    #: `[projects]` — each sibling and where its ledger is read from (RK1716), in declared
    #: order. Empty on every project that declares none, where a `<name>: <id>` dep stays the
    #: free text it always was.
    projects: tuple[Sibling, ...] = ()
    #: `[claims] held` — how many **minutes** a claim on a line reads as held (RK151). Per
    #: project, because how long a task takes is the one thing about a claim that differs
    #: between backlogs (L6), and bounded by :data:`CLAIM_HELD_MAX`, because a window nobody
    #: would wait out is the lock this was designed not to be.
    held: int = CLAIM_HELD
    #: `[blocks] standing` — the labels that receive work forever and are empty only in the
    #: sense that nobody has filed the next one yet (RK1180). A project block empties once and is
    #: done; a standing category — *realignment of what already shipped*, a triage lane — empties
    #: whenever it is caught up. Measured in one session on such a block: declared, emptied and
    #: dropped **three times**, each drop followed within the hour by a finding that re-declared
    #: it. Per label and not `[headings] permanent`, which is the same fact about a whole project:
    #: a backlog can hold nine blocks that finish and one that never does.
    standing: frozenset[str] = frozenset()
    #: `[install] pinned` — whether this project holds its wired surfaces at the version they
    #: are, deliberately (RK1192). Off by default, so nothing changes for a project that has
    #: not said, and the gate reports a launcher, hook or skill behind the engine answering
    #: here — which is the state that leaves a session with no door in, and which until now
    #: only `install --check` reported, a command nobody thinks to run.
    #:
    #: Declared by a project that has chosen its version and is not the tool's to overrule.
    #: The alternative to this key is a finding a reader learns to skip, which is how a gate
    #: stops being read — the same argument `[headings] permanent` makes one table over.
    #: It silences the *finding* and not the state: `install --check` and `engines` both
    #: still answer, because what is pinned is a decision and not a fact about the files.
    install_pinned: bool = False
    #: `[install] enforced` — whether the engine writing here is held to the plugin the
    #: harness registered (RK1240). A **different pair** from the one above: `pinned` is about
    #: the surfaces vendored into this project against the engine answering, and this is about
    #: that engine against the registered plugin. RK1235's write refusal and RK1238's gate
    #: note read this one; borrowing `pinned` read a project that had quieted a finding as
    #: having asked for a refusal on every write.
    install_enforced: bool = False
    #: `[install] wired` — the engine version that last wrote this project's surfaces, or `""`
    #: where none has (RK1462). Written by `install` and read by the check, because the
    #: comparison it makes is *bytes differ* and never *which side is newer*: this project's
    #: engine is the vendored 0.2.4 and its committed launcher carried a fix from a far later
    #: one, so `install.stale` called the surface behind — behind in the sense of different,
    #: which on that file meant ahead — and the repair it named wrote the pre-fix version back.
    #:
    #: Recorded here and not stamped into the surfaces, which is the cheaper half of the same
    #: fact: those are byte-compared against the plugin's own copies, so a version inside one
    #: would be a difference every check then had to learn to ignore. `""` on a project wired
    #: before this key existed, which reads as *unknown* and behaves exactly as before — the
    #: first `install` after the upgrade records it.
    install_wired: str = ""
    #: What each declared requirement **is**, where `[requirements] declared` was written as a
    #: table rather than a list (RK1467). Empty otherwise, which is every project until one
    #: writes a sentence: the vocabulary is the contract and this is a courtesy on top of it —
    #: read by the refusal that withholds a line, so a caller can weigh it rather than believe
    #: it. Not on the schema: it shapes no line, it decides what a message can say.
    requirement_means: Mapping[str, str] = field(default_factory=dict)
    #: `[headings] permanent` — whether this project's block headings outlive the work filed
    #: under them (RK1121). Here and not on the schema: it shapes no line, it decides whether a
    #: door is offered, which is `held`'s kind of fact rather than the grammar's.
    permanent_headings: bool = False
    source: Path | None = None

    # -- construction ------------------------------------------------------

    @classmethod
    def default(cls, root: str | Path = ".") -> Config:
        """The layout of a project that has not declared one."""
        base = Path(root).resolve()
        return cls(
            root=base,
            paths={role: base / rel for role, rel in DEFAULT_PATHS.items()},
        )

    @classmethod
    def discover(cls, start: str | Path = ".") -> Config:
        """Walk up for a config; fall back to the defaults at ``start``."""
        found = find_config(start)
        return cls.load(found) if found else cls.default(start)

    @classmethod
    def load(cls, path: str | Path) -> Config:
        path = Path(path).resolve()
        with path.open("rb") as handle:
            try:
                document = tomllib.load(handle)
            except tomllib.TOMLDecodeError as broken:
                raise _marked(path, broken) from None
        if path.name == PYPROJECT:
            document = document.get("tool", {}).get("roadkeep", {})
        return cls.parse(document, root=path.parent, source=path)

    @classmethod
    def parse(
        cls, data: Mapping[str, object], root: str | Path, source: Path | None = None
    ) -> Config:
        base = Path(root).resolve()
        problems: list[str] = []
        _reject_unknown(data, _TOP_KEYS, "", problems)

        prefixes = _prefixes(data.get("prefix"), problems)
        ids = _ids(data.get("ids"), problems)
        heading_word = _heading_word(data.get("headings"), problems)
        ref_scheme = _string(data, "ref_scheme", "id", problems)
        markers = _markers(data.get("markers"), problems)
        ledger = _ledger(data.get("ledger"), problems)
        limits = _limits(data.get("limits"), problems)
        per_role = _by_role(data.get("limits"), problems)
        rules = _rules(data.get("rules"), problems)
        paths = _paths(data.get("files"), base, problems)
        refs = _refs(data.get("refs"), ref_scheme, paths, problems)
        extras = tuple(
            base / name for name in _string_list(data.get("id_sources"), "id_sources", problems)
        )
        reserved = tuple(
            dict.fromkeys(_string_list(data.get("reserved_ids"), "reserved_ids", problems))
        )
        priority = tuple(_string_list(data.get("priority"), "priority", problems))
        budgets = _budgets(data.get("budgets"), base, problems)
        tool_characters, tool_session = _tool_budget(data.get("tools"), problems)
        brief_read, list_read, show_read = _read_budget(data.get("reads"), problems)
        grammars = _grammars(data.get("grammar"), problems)
        non_goals = _scope(data.get("non_goals"), problems)
        criteria = _scope(data.get("criteria"), problems, "criteria")
        project = _project(data.get("project"), problems)
        validation = _validation(data.get("validation"), problems)
        identity = _identity(data.get("limits"), problems)
        upstream = _upstream(data.get("report"), problems)
        incidental = _incidental(data.get("history"), problems)
        projects = _projects(data.get("projects"), base, problems)
        held = _held(data.get("claims"), problems)
        permanent = _permanent_headings(data.get("headings"), problems)
        standing = _standing_blocks(data.get("blocks"), problems)
        requirements = _requirements(data.get("requirements"), problems)
        pinned = _pinned_surfaces(data.get("install"), problems)
        enforced = _enforced_engine(data.get("install"), problems)
        wired = _wired_version(data.get("install"), problems)

        schema = None
        if not problems:
            try:
                schema = Schema(
                    prefixes=prefixes,
                    **ids,
                    heading_word=heading_word,
                    ref_scheme=ref_scheme,
                    **markers,
                    **ledger,
                    **limits,
                    requirements=requirements,
                    # Where each of those numbers was written, so a refusal over one names
                    # the line somebody reviews rather than only the number (RK1067).
                    origins=_origins(source, _scalars(data.get("limits"))),  # RK1067
                )
            except ValueError as error:  # a valid TOML file can still be a wrong format
                problems.append(str(error))
        if schema is not None:
            _check_priority(schema, priority, problems)
            _check_reserved(schema, reserved, problems)
            _check_start(schema, validation, problems)
        if problems:
            raise ConfigError(tuple(problems), source)

        assert schema is not None
        return cls(
            root=base,
            schema=schema,
            paths=paths,
            extra_id_sources=extras,
            reserved=reserved,
            priority=priority,
            budgets=budgets,
            brief_read=brief_read,
            list_read=list_read,
            show_read=show_read,
            tool_characters=tool_characters,
            tool_session=tool_session,
            grammars=grammars,
            limits=per_role,
            rules=rules,
            refs=refs,
            non_goals=non_goals,
            criteria=criteria,
            project=project,
            validation=validation,
            identity=identity,
            upstream=upstream,
            incidental=incidental,
            projects=projects,
            held=held,
            permanent_headings=permanent,
            standing=standing,
            install_pinned=pinned,
            install_enforced=enforced,
            install_wired=wired,
            requirement_means=_requirement_means(data.get("requirements")),
            source=source,
        )

    # -- using it ----------------------------------------------------------

    def has(self, role: str) -> bool:
        """Whether this build has a path it **would use** for ``role`` (RK1604).

        One of three questions the name could be read as, and it was carrying all three: 109
        callers, one line, no docstring. The other two have different answers on the same tree
        and are asked here by different names:

        * *Did the project declare it?* — not this. On a tree with no `roadkeep.toml` this says
          true for `roadmap`, `changelog` and `improvements`, whose paths are :data:`DEFAULTS`.
          `config --json` answers that one, per key, off the file the project wrote.
        * *Is there a file?* — :meth:`on_disk`, which is this question and then `is_file()`.

        RK1544 is what the ambiguity cost. Its first reading asked this for the roles a brief
        consults and produced a clause naming `deferred` and `strategy` on this repository —
        roles it has chosen not to declare, where the figure is whole — while staying silent
        about the ledger and improvements file genuinely absent on the tree the read is for.
        Two wrong answers from one call.

        This is still the right question for most callers, and for a role with no default it is
        all three at once: nothing has a path for `deferred` until a project declares one. The
        ambiguity is exactly the three roles :data:`DEFAULTS` covers.
        """
        return role in self.paths

    def on_disk(self, role: str) -> bool:
        """Whether ``role`` has a path here **and a file at it** (RK1604).

        :meth:`has` and then `is_file()`, which forty-one call sites spelled out — `config.has(
        role) and config.path(role).is_file()`, or its negation — because the question they
        were asking had no name. That is the shape this package removes wherever it finds it
        (RK1507, RK1542, RK1602): two spellings of one fact, kept in step by nobody.

        A path with nothing at it is the ordinary state and not an error: `init` writes three
        files and a project declares roles it has not created yet, so *declared and absent* is
        what an adoption looks like from here.
        """
        found = self.paths.get(role)
        return found is not None and found.is_file()

    def path(self, role: str) -> Path:
        """Where ``role``'s file is, or a `KeyError` naming the verb that declares one.

        **The door, and not only the absence** (RK1670). This said what the project has not
        got and what stands in its place — two thirds of what a refusal owes, and the third is
        the one act that answers it. `declare`'s own description says *reach for it when a verb
        refuses over an undeclared role or table*, so the verb was written for this refusal and
        this refusal did not name it; RK1328 made the same repair one vocabulary over, where
        `[non_goals]` named a hand edit to configuration this tool owns the writes to.

        Every read and write that resolves a file comes through here, which is why the door is
        composed on the **raise** alone: `invocation()` is a PATH lookup behind an
        `lru_cache`, and paying it on the hot path to spell a message nobody is reading would
        be the cost RK260 measured, backwards.

        **And only where it lands** (RK1674). Four `--role` flags reach here unconstrained, so
        a typo did too and was offered `declare <typo>` — a door `declare` refuses. Where the
        word is no role, the answer is the vocabulary, which is what the caller got wrong.
        """
        try:
            return self.paths[role]
        except KeyError:
            has = ", ".join(sorted(self.paths)) or "none"
            then = (
                f"{role_door(role)}, and every verb that reads it follows"
                if declarable(self, role)
                else f"{role!r} is no role: `[files]` names {', '.join(ROLES)}"
            )
            raise KeyError(
                f"this project declares no {role!r} file (has: {has}) — {then}"
            ) from None

    def schema_for(self, role: str) -> Schema:
        """The changelog is the same format in its ledger configuration, not another.

        The deferred store (RK96) is the third such configuration and the same claim: one
        format, one marker set per file, and the file a line sits in is what states its
        status — never a second grammar.

        Plus whatever `[limits.<role>]` says (RK50) — the same format again, held to this
        file's own numbers, because a ledger of history and a roadmap line are refused at
        opposite ends of the work.

        The shape comes from a **declaration** since RK1064: the grammar this project wrote
        for the role, or the one the tool ships for it, applied by `Schema.under` either
        way. `as_ledger` and `as_deferred` are still the names those two grammars go by and
        are what every other caller reaches for; what changed is that neither is where the
        shape is stated, so a project overriding one is not overriding a method.
        """
        declared = self.grammars.get(role) or DEFAULT_GRAMMARS.get(role)
        schema = self.schema.under(declared) if declared else self.schema
        own: dict[str, object] = {**self.limits.get(role, {}), **self.rules.get(role, {})}
        if role in self.limits:
            # The role's own citations layered over the shared ones (RK1067), so a `why`
            # refused in the changelog names `[limits.changelog].why` and not the number
            # the roadmap is held to — which is the whole reason RK50 exists, reaching the
            # author at the moment they are standing over one of the two.
            own["origins"] = tuple(
                {**dict(schema.origins), **dict(_origins(self.source, self.limits[role], role))}
                .items()
            )
        # The namespace this role's addresses live in (RK340), carried on the schema for the
        # reason every other per-role difference is: the file travels with the rules it is
        # read under, so nothing downstream has to be handed a role beside a document.
        if role in self.refs:
            own["ref_prefix"] = self.refs[role]
        return replace(schema, **own) if own else schema

    def document(self, role: str) -> Document:
        """Load a governed file under the right schema — the one seam every command uses.

        The project travels with the file, which is what lets a save re-derive the blocks
        projected from it (RK188): a document that arrived any other way has no project and
        writes exactly itself.

        `Document` is reached here and not at module level (RK261). This module is imported by
        every command in the package, and the guard imports it to answer *where* a write was
        going — it never opens the file, and paid 9 ms for the model that would. Measured, it is
        not a cost moved: 22 of the 37 modules import `document` directly, `cli.py` among them,
        so the commands that load a document already had it before this line runs.
        """
        from roadkeep.kernel.document import Document  # noqa: PLC0415 - RK261

        return replace(
            Document.load(self.path(role), self.schema_for(role)), config=self
        )

    def locate(self, path: str | Path) -> Path:
        """A path naming a file **of this project**, resolved against its root (RK1101).

        `-C` selects the project and never the working directory, so a relative path had two
        possible bases and the answer differed by argument: `budget --file agents.md` resolved
        against the root and `adopt ROADMAP.md` against whatever directory the process happened
        to be in. Two rules is worse than either, and this is the one the tool already kept for
        the file arguments that name governed files.

        The half that decided it is the served surface. Over MCP the process's directory is the
        session's and the project is `-C`'s, so a relative path was read from a tree the caller
        never named — loudly where the file is absent there, and **silently where it is not**:
        a real measurement of somebody else's backlog, reported under this project's prefix,
        markers and limits, with nothing in the output naming the tree it read.

        Only for a path that names a file of the project. A body file (`add --section-body-file`,
        `section amend --body-file`) is the caller's own and stays relative to the caller, the way
        `cat` is: it names a file to *read from* and can be anywhere, and nothing in this tool
        ever composes one.

        **A capture is not one of those, and RK1101 put it there** (RK1396). It lives under this
        project's own `.roadkeep/reports/`, `stats` counts it as this project's debt and `capture
        filed` refuses a path that is not "a capture this project holds" — so it was a file of
        the project by every reading except the one that resolved it. What made the cost visible
        is RK1395: both readers now *print* a project-relative path for one, so the tool composed
        a door and then refused it, with a message naming the very directory the file is in.
        """
        given = Path(path)
        return given if given.is_absolute() else self.root / given

    def relative(self, path: Path) -> str:
        """A path as the project spells it — output has to be machine-independent."""
        try:
            return Path(path).resolve().relative_to(self.root).as_posix()
        except ValueError:
            return Path(path).as_posix()

    def missing(self) -> tuple[str, ...]:
        """Declared roles with no file on disk — what `init` creates and `lint` reports."""
        return tuple(role for role, path in self.paths.items() if not path.exists())

    def id_sources(self) -> tuple[Path, ...]:
        """Every file that may carry an id, governed or not, in declaration order."""
        seen: dict[Path, None] = {}
        for role in ROLES:
            if role in self.paths:
                seen.setdefault(self.paths[role])
        for extra in self.extra_id_sources:
            seen.setdefault(extra)
        return tuple(seen)


def declares(directory: str | Path) -> Path | None:
    """The config **this directory itself** declares, or ``None`` (RK1581).

    The half :func:`find_config` walks, named because there are two questions and there was
    only ever one reading of them: *what governs this tree* is what every verb asks, and *does
    this tree declare its own* is what `install` asks — and the difference between them is the
    walk, not the file it looks for.

    `installing` had spelled the second by hand, as `(root / "roadkeep.toml").is_file()`, which
    is a whole file's worth of answer short: a project configured through `[tool.roadkeep]` in
    its `pyproject.toml` read as ungoverned **in its own root**, and was offered the `init`
    that would put a second config beside the one already governing it.
    """
    here = Path(directory)
    candidate = here / CONFIG_NAME
    if candidate.is_file():
        return candidate
    pyproject = here / PYPROJECT
    if pyproject.is_file() and _declares_roadkeep(pyproject):
        return pyproject
    return None


def find_config(start: str | Path = ".") -> Path | None:
    """The nearest `roadkeep.toml`, or a `pyproject.toml` that configures roadkeep."""
    here = Path(start).resolve()
    for directory in (here, *here.parents):
        if (found := declares(directory)) is not None:
            return found
    return None


def _declares_roadkeep(path: Path) -> bool:
    """Whether this `pyproject.toml` configures roadkeep — a probe, and it may not refuse.

    The mark is taken off **here and only here** (RK1030), because this decides whether a
    file is the project's config at all: a marked `pyproject.toml` parsed as-is is a
    `TOMLDecodeError`, which this swallows, so discovery walked past a file that declares
    `[tool.roadkeep]` and every verb then ran on defaults — the encoding defect turning into
    silence rather than a refusal, which is the one outcome worse than the refusal.

    Found here, refused in :meth:`Config.load`, which reads the bytes as they are and says
    what the mark is. The strip is a question about *which file* and never about its content.
    """
    try:
        raw = path.read_bytes()
    except OSError:
        return False
    try:
        data = tomllib.loads(raw.removeprefix(_BOM).decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError):
        return False
    return "roadkeep" in data.get("tool", {})


def _skew(problems: tuple[str, ...]) -> str:
    """The reading an unknown key cannot rule out, or `""` where none was reported (RK1150).

    Keyed off the problem text this module writes, one function over — a code would be a second
    vocabulary for the same set, and this file's problems are prose by construction (`lint` is
    where findings carry codes). `engines` is the door because it is the one command that answers
    *which copies answer here*: the build that writes, the plugin's own, and the gate's.
    """
    if not any(one.startswith("unknown key") for one in problems):
        return ""
    from roadkeep.provenance import invocation  # noqa: PLC0415 - RK260, the refusal path only

    return (
        " — unknown to this build: a typo if nothing declares it, an upgrade if a newer "
        f"roadkeep does, and `{invocation()} engines` names the copies answering here"
    )


# -- reading one key at a time, collecting what is wrong -------------------


def _reject_unknown(
    data: Mapping[str, object], allowed: frozenset[str], where: str, problems: list[str]
) -> None:
    """Every key this schema does not declare, said as **two** readings and not one (RK1150).

    The message used to name the key and the allowed set, which is the older schema presented as
    though it were the schema: `unknown key 'headings.permanent' (allowed: headings.word)` was a
    key a *later* roadkeep added, read by a build that predates it, and the cheapest action the
    sentence suggested was deleting a key the project needs. Reached from Shio, where the server
    resolves this package from the plugin cache and the project from a checkout.

    A key no version ever declared is a typo and a key *this* build does not have is an upgrade,
    and nothing in the file separates them — so both are named, and the clause carries the one
    command that decides it (RK14/15's rule, on the refusal that reads a config rather than a
    line). `engines` is that command: it prints the copy that writes beside the plugin's own.

    **And a third reading, where the key is not unknown at all** (RK1610). Measured twice while
    building RK1559's fixtures, both times by writing valid TOML in the wrong order:
    `priority = ["RK1"]` after a `[files]` header is `files.priority`, and `roadmap = 10` after
    `[limits]` is `limits.roadmap`. Both were refused as unknown; both keys exist, one table
    away. RK1064's sentence is right about the case it was written for and wrong about this
    one — it points a reader at their spelling and at their version, and the edit is a header
    three lines up they cannot see from the message.

    The answer was already assembled: `describing.TABLES` is the whole map, for the surface
    `config` prints. So a key this build knows **somewhere** names where, and RK1064's clause
    is kept for the key that truly is unknown — told apart by the word the problem opens with,
    which is what :func:`_unknown_clause` reads.
    """
    # RK260, the refusal path only, and `_skew`'s import one function over: `provenance` sits
    # below this module, a refusal is already the slow branch, and the door this problem names
    # is spelled as the machine can reach it (RK254).
    from roadkeep.provenance import invocation  # noqa: PLC0415

    for key in data:
        if key in allowed:
            continue
        elsewhere = _tables_holding(key, where)
        if elsewhere:
            # Several, where a name lives under several tables (RK1610): `why` is a key of
            # `[limits]`, `[non_goals]` and `[criteria]`, and naming one of the three would be
            # this reader guessing which table the author meant.
            problems.append(
                f"misplaced key '{where}{key}': this build declares it as "
                f"{', '.join(elsewhere)} — `{invocation()} declare --move {where}{key}` "
                f"moves the line, and takes `--to` where several tables declare it"
            )
            continue
        problems.append(
            f"unknown key '{where}{key}' (allowed: "
            f"{', '.join(where + name for name in sorted(allowed))})"
        )


def _tables_holding(key: str, where: str) -> tuple[str, ...]:
    """Every table this build declares ``key`` under, other than the one it was written in.

    Read from `describing.TABLES`, which is the map `config --json` already prints (RK1610):
    a second list of the same names here is the drift this package exists to stop, and the
    two were written a year apart with no route between them.

    Imported inside the call for RK260's reason and the one this path has of its own —
    `describing` imports this module, so the edge only exists downwards, and a refusal is
    already the slow branch. Every failure is *no suggestion*: a reader that cannot answer
    leaves RK1064's sentence standing, which is the answer this rule narrows and never
    replaces.
    """
    try:
        from roadkeep.describing import TABLES  # noqa: PLC0415 - RK260, the refusal path only
    except ImportError:  # pragma: no cover - a partial install has nothing to suggest
        return ()
    written = where.rstrip(".")
    return tuple(
        f"`{name}.{key}`" if name else f"`{key}` at the top level"
        for name, keys in TABLES.items()
        if key in keys and name != written
    )


def _string(
    data: Mapping[str, object], key: str, default: str, problems: list[str]
) -> str:
    value = data.get(key, default)
    if not isinstance(value, str):
        problems.append(f"{key} must be a string, got {type(value).__name__}")
        return default
    return value


def _prefixes(raw: object, problems: list[str]) -> tuple[str, ...]:
    """`prefix` — one family, or the list a backlog numbered by track needs (RK74).

    A string stays a string in the file, because three of the four live corpora number one
    family and `prefix = ["RK"]` would be a list nobody asked for. A list is read in
    declaration order: the first is what `add` mints under when no family is named, and
    the order is the author's, so a message that reprints it prints their list back.
    """
    if raw is None:
        return ("RK",)
    if isinstance(raw, str):
        return (raw,)
    if isinstance(raw, list) and all(isinstance(item, str) for item in raw):
        if not raw:
            problems.append("prefix must name at least one family")
            return ("RK",)
        return tuple(raw)
    problems.append(
        "prefix must be a string, or a list of strings for a backlog that numbers "
        "by track"
    )
    return ("RK",)


def _ids(raw: object, problems: list[str]) -> dict[str, object]:
    """`[ids]` — the width the number is padded to, and whether a sub-letter is legal (RK106).

    Both default to the shape every project had before this table existed, so a config that
    declares nothing reads exactly as it did. Two live corpora declare one: Dumont pads `D01`
    through `D09` on every line, and Turing carries `T24b`, `T221a` and `T227a` from tasks
    split after their numbers were cited in commits and issues.

    What is being declared is a *spelling*, never a scheme — the non-goal is contiguity,
    reuse and ordering, which are properties of real backlogs, and a project stating the
    width it already writes is the opposite of a scheme imposed on it (L6).
    """
    default: dict[str, object] = {"id_pad": 1, "id_suffix": False}
    if raw is None:
        return default
    if not isinstance(raw, Mapping):
        problems.append("ids must be a table with 'pad' and 'suffix'")
        return default
    _reject_unknown(raw, _IDS_KEYS, "ids.", problems)
    pad = raw.get("pad", 1)
    if not isinstance(pad, int) or isinstance(pad, bool) or pad < 1:
        problems.append(
            "ids.pad must be a positive integer: it is the width the number is "
            "zero-filled to, and 1 is an unpadded id"
        )
        pad = 1
    suffix = raw.get("suffix", False)
    if not isinstance(suffix, bool):
        problems.append("ids.suffix must be true or false")
        suffix = False
    return {"id_pad": pad, "id_suffix": suffix}


def _heading_word(raw: object, problems: list[str]) -> str:
    """`[headings] word` — what this project files work under (RK75).

    Defaults to `Block`, so a project that never declares it is unchanged. Declared by the
    three of four adopting corpora that chose otherwise: Dumont files under `## Track A`,
    cursarei under `## Fase 0`, and each was getting a finding per line for its own word.
    """
    if raw is None:
        return DEFAULT_HEADING_WORD
    if not isinstance(raw, Mapping):
        problems.append("headings must be a table with 'word'")
        return DEFAULT_HEADING_WORD
    _reject_unknown(raw, _HEADING_KEYS, "headings.", problems)
    word = raw.get("word", DEFAULT_HEADING_WORD)
    if not isinstance(word, str):
        problems.append("headings.word must be a string")
        return DEFAULT_HEADING_WORD
    return word


def _standing_blocks(raw: object, problems: list[str]) -> frozenset[str]:
    """`[blocks] standing` — the labels whose emptiness means *caught up* (RK1180).

    Empty by default, so nothing changes for a project that has not said. A label listed here
    empties the way a queue does rather than the way a project does, and three answers change
    with it: `ship` says caught up instead of finished, the offer to drop the heading is not
    made, and a queue token over it is no longer an order over nothing.

    Labels and never a per-block table of properties: what a block *is* is one bit, and a table
    would invite the second, which is a plan this tool would then be keeping.
    """
    if not isinstance(raw, Mapping):
        if raw is not None:
            problems.append("blocks must be a table, e.g. [blocks] standing = [\"N\"]")
        return frozenset()
    value = raw.get("standing", ())
    if isinstance(value, str) or not isinstance(value, Sequence):
        problems.append('blocks.standing must be a list of labels, e.g. standing = ["N"]')
        return frozenset()
    labels = [one for one in value if isinstance(one, str) and one.strip()]
    if len(labels) != len(list(value)):
        problems.append("blocks.standing takes block labels as strings")
    return frozenset(one.strip() for one in labels)


def _permanent_headings(raw: object, problems: list[str]) -> bool:
    """`[headings] permanent` — whether an emptied heading is one this project ever drops.

    Off by default, so nothing changes for a project that has not said (RK1121). Declared by
    one whose headings are the structure of the backlog rather than a grouping of live work:
    measured here across a session, **nine ships, six offers to withdraw a heading — D, B, F,
    B, C, E — and no block ever dropped.** The offer's own clause said `where this project
    drops one`, which is the sentence knowing the answer it cannot read: whether a finished
    block is a heading to take out is a fact about the plan, and this is where the plan speaks.

    It silences the *offer* and not the state: the ship still prints `finished`, and the gate's
    `block.emptied` note (RK269) still records the transition. What emptied is history and what
    to do about it is the project's — the split every configurable rule here keeps.
    """
    if not isinstance(raw, Mapping):
        # Not a second refusal: `_heading_word` reads the same table and reports the shape.
        return False
    value = raw.get("permanent", False)
    if not isinstance(value, bool):
        problems.append("headings.permanent must be true or false")
        return False
    return value


def _pinned_surfaces(raw: object, problems: list[str]) -> bool:
    """`[install] pinned` — whether this project holds its wired surfaces where they are.

    The half RK1192 could not ship without. The gate now reports a launcher, hook or skill
    behind the engine answering here, and it fires every turn through the `Stop` hook — so a
    project that has *decided* to sit on an older surface would be told about that decision
    on every turn for as long as it holds. A finding a reader learns to skip is how a gate
    stops being read, which costs more than the check is worth.

    Off by default, exactly as `[headings] permanent` is and for its reason: nothing changes
    for a project that has not spoken, and the key exists so the project can. And it silences
    the *finding* and never the state — `install --check` still reports the drift on demand
    and `engines` still adjudicates the three copies, because what is declared here is a
    decision about which version to run and not a claim that the files agree.
    """
    if not isinstance(raw, Mapping):
        return False
    _reject_unknown(raw, _INSTALL_KEYS, "install.", problems)
    return _install_flag(raw, "pinned", problems)


def _enforced_engine(raw: object, problems: list[str]) -> bool:
    """`[install] enforced` — whether the engine writing here is held to the registered one.

    Split from `pinned` (RK1240), and the reason is that the two are about **different pairs
    of copies**. `pinned` is a decision about the surfaces vendored into this project against
    the engine answering here — RK1192's subject, and what its docstring declares. RK1235's
    write refusal and RK1238's gate note are about the engine answering here against the
    plugin the harness registered, which is a comparison that key never mentioned.

    Borrowing it read a project that had quieted one finding as having asked for a refusal on
    every write, and in the direction that costs most: :attr:`~roadkeep.installing.Engines.
    verdict` calls **any** version difference `behind`, so a project deliberately sitting on
    an older vendored copy whose plugin cache moved forward was refused and sent to the copy
    it had chosen against.

    Its own key removes both. Declaring this is a project saying *the registered plugin is the
    copy that should write here*, which is exactly the standing a refusal that names
    `engines --invoke` needs — and off by default, so nothing fires for a project that has
    not said so.
    """
    if not isinstance(raw, Mapping):
        return False
    return _install_flag(raw, "enforced", problems)


def _wired_version(raw: object, problems: list[str]) -> str:
    """`[install] wired` — the engine version that last wrote this project's surfaces (RK1462).

    Not a decision, unlike the two booleans beside it: this is a **record**, written by
    `install` and read by the check so that *which side is newer* is answerable at all. The
    check compares bytes, and bytes differ in both directions — a project whose engine is
    older than its surfaces was offered a downgrade in the vocabulary of an update.

    `""` where nothing declared one, which is every project wired before this key and is
    read as *unknown* rather than as *zero*: an absent record cannot order the two copies, so
    the check behaves exactly as it did and the next `install` writes the version down.
    """
    if not isinstance(raw, Mapping):
        return ""
    value = raw.get("wired", "")
    if not isinstance(value, str):
        problems.append("install.wired must be the version string install wrote")
        return ""
    return value


def _install_flag(raw: Mapping[str, object], key: str, problems: list[str]) -> bool:
    """One boolean under `[install]`, refused the same way for both (RK1240)."""
    value = raw.get(key, False)
    if not isinstance(value, bool):
        problems.append(f"install.{key} must be true or false")
        return False
    return value


def _markers(raw: object, problems: list[str]) -> dict[str, object]:
    """The `[markers]` table as :class:`Schema` keywords — the four the format varies by."""
    default: dict[str, object] = {
        "markers": OPEN_MARKERS,
        "shipped_marker": SHIPPED,
        "retired_marker": RETIRED,
        "deferred_marker": DEFERRED,
        "dismissed_marker": DISMISSED,
        "undesigned": UNDESIGNED,
        "working": IN_PROGRESS,
        "partial": PARTIAL,
    }
    if raw is None:
        return default
    if not isinstance(raw, Mapping):
        problems.append(
            "markers must be a table with 'open', 'shipped', 'retired' and 'deferred'"
        )
        return default
    _reject_unknown(raw, _MARKER_KEYS, "markers.", problems)
    open_markers = tuple(_string_list(raw.get("open"), "markers.open", problems))
    shipped = _one_marker(raw, "shipped", SHIPPED, problems)
    retired = _one_marker(raw, "retired", RETIRED, problems)
    deferred = _one_marker(raw, "deferred", DEFERRED, problems)
    dismissed = _one_marker(raw, "dismissed", DISMISSED, problems)
    if shipped == retired:
        problems.append(
            "markers.shipped and markers.retired must differ: a ledger where both "
            "read the same cannot say whether the work was done"
        )
    if deferred in (shipped, retired):
        # Checked here rather than in the schema, where the open-set clash is: this pair
        # only meets inside `as_ledger`, so a project that spelled them the same would get
        # its refusal from a method call instead of from the file it typed them in.
        problems.append(
            "markers.deferred must differ from shipped and retired: a paused task that "
            "reads as a departure is the one distinction the state exists to make"
        )
    if dismissed in (shipped, retired, deferred):
        # The same cross-key check one marker over (RK1618), and the same reason it is here:
        # the dismissed store's marker meets these three only inside `as_dismissed`, so a
        # project spelling two of them alike would be refused by a method call rather than by
        # the table it typed them in.
        problems.append(
            "markers.dismissed must differ from shipped, retired and deferred: a finding "
            "ruled out that reads as a departure or a pause is a record of work, which is "
            "what it is a record of never having been"
        )
    undesigned = _undesigned(raw, open_markers or OPEN_MARKERS, problems)
    spelled = open_markers or OPEN_MARKERS
    working = _narrowed(raw, "working", IN_PROGRESS, spelled, problems, _WORKING_WHY)
    partial = _narrowed(raw, "partial", PARTIAL, spelled, problems, _PARTIAL_WHY)
    for marker in (*open_markers, shipped, retired, deferred, dismissed):
        _reject_invisible(marker, problems)
    if "ledger" in raw:
        # Moved to its own table by RK48, and refused rather than aliased: two spellings of
        # one flag are two spellings that can disagree, and a config error that names its
        # replacement costs one edit against a setting that silently stops being read.
        problems.append(
            "markers.ledger moved to [ledger] marker (RK48): the ledger's shape is one "
            "table, since [ledger] symptom cannot live under markers"
        )
    return {
        "markers": open_markers or OPEN_MARKERS,
        "shipped_marker": shipped,
        "retired_marker": retired,
        "deferred_marker": deferred,
        "dismissed_marker": dismissed,
        "undesigned": undesigned,
        "working": working,
        "partial": partial,
    }


def _ledger(raw: object, problems: list[str]) -> dict[str, object]:
    """Which slots the ledger's own lines carry — the marker (RK43) and the symptom (RK48).

    Both default to *present*, so a project that declares nothing keeps the format this
    repository's own ledger is written in, and a ledger written before the tool declares
    the two absences it already has.
    """
    default = {"ledger_marker": True, "ledger_symptom": True}
    if raw is None:
        return default
    if not isinstance(raw, Mapping):
        problems.append("ledger must be a table with 'marker' and 'symptom'")
        return default
    _reject_unknown(raw, _LEDGER_KEYS, "ledger.", problems)
    return {
        "ledger_marker": _flag(raw, "marker", True, problems),
        "ledger_symptom": _flag(raw, "symptom", True, problems),
    }


def _flag(
    raw: Mapping[str, object], key: str, default: bool, problems: list[str]
) -> bool:
    value = raw.get(key, default)
    if not isinstance(value, bool):
        problems.append(f"ledger.{key} must be true or false")
        return default
    return value


def _undesigned(
    raw: Mapping[str, object], open_markers: tuple[str, ...], problems: list[str]
) -> tuple[str, ...]:
    """Which open markers mean the design is still to be written (RK83).

    Undeclared, it is the built-in list narrowed to what this project actually opens with,
    so a backlog whose marker set never spells 💭 gets an empty one instead of a default
    naming a codepoint it does not use. Declared, every entry has to be an open marker:
    a marker `pick` sets aside and no line can carry is a `--designed` that silently does
    nothing, and this is the file it was typed in.
    """
    if "undesigned" not in raw:
        return tuple(m for m in UNDESIGNED if m in open_markers)
    declared = tuple(_string_list(raw.get("undesigned"), "markers.undesigned", problems))
    stray = [m for m in declared if m not in open_markers]
    if stray:
        problems.append(
            f"markers.undesigned names {' '.join(stray)}, which markers.open does not: "
            "a marker no line may carry is a distinction `pick` can never act on"
        )
    return tuple(m for m in declared if m in open_markers)


#: Why a marker no open line may carry is refused, per key — the clause a config error ends
#: on, which is the only part of this rule that differs between the two (RK1519, RK1556).
_WORKING_WHY = (
    "a claim is a marker on an open line, so a marker no line may carry is a claim "
    "nothing can take"
)
_PARTIAL_WHY = (
    "a half-shipped line stays open, so a marker no line may carry is a partial "
    "nothing can be left at"
)


def _narrowed(
    raw: Mapping[str, object],
    key: str,
    default: str,
    open_markers: tuple[str, ...],
    problems: list[str],
    why: str,
) -> str:
    """One open marker a mechanism is written and read at (RK1519, RK1556).

    :func:`_undesigned`'s rule for a single marker, and the same two branches. Undeclared, it
    is the built-in one **narrowed to what this project actually opens with** — so a backlog
    whose marker set never spells 🛠 gets no working marker rather than one naming a codepoint
    no line may carry. Declared, it has to be an open marker: a marker written outside the open
    set is a line the schema then refuses, which is the failure this key exists to have ended.

    Empty is a real answer and the doors say so. Nothing here invents one from the open set:
    the only guess available is "the open marker that is not undesigned", and on the project
    this was measured against that is 📋 — the marker a fresh `add` writes, so claiming would
    move a line to the state it starts in and every reader would agree nothing had happened.

    One function since RK1556 gave the shape its second member, which is the bar the raise
    that stayed a raise was held to one task earlier (RK1555): `working` and `partial` differ
    in the key, the built-in and the clause a refusal ends on, and in nothing else — so a
    second copy of the two branches is two readings of one rule that can come to disagree.
    """
    if key not in raw:
        return default if default in open_markers else ""
    declared = raw.get(key)
    if not isinstance(declared, str):
        problems.append(f"markers.{key} must be a string")
        return ""
    if declared not in open_markers:
        problems.append(
            f"markers.{key} names {declared}, which markers.open does not: {why}"
        )
        return ""
    return declared


def _one_marker(
    raw: Mapping[str, object], key: str, default: str, problems: list[str]
) -> str:
    value = raw.get(key, default)
    if not isinstance(value, str):
        problems.append(f"markers.{key} must be a string")
        return default
    return value


def _reject_invisible(marker: str, problems: list[str]) -> None:
    for char, name in _INVISIBLE.items():
        if char in marker:
            problems.append(
                f"marker {marker.replace(char, '')!r} carries {name}, which is "
                f"invisible in an editor and unequal to the bare character: every "
                f"line would be permanently out of round-trip"
            )


def _check_priority(
    schema: Schema, priority: tuple[str, ...], problems: list[str]
) -> None:
    """A priority entry names a task or a block, and is typed by the same code deps are.

    Refused rather than ignored, like every other key here: an entry `pick` cannot
    resolve is a queue the author believes is in force and is not, and a *silent* one is
    worse than none — the tool would then answer "lowest ready id" while looking like it
    had applied a declaration.
    """
    for token in priority:
        kind = schema.classify_dep(Dep(token))
        if kind is DepKind.TASK and not schema.id_pattern().match(token):
            problems.append(f"priority: not an id of this project: {token!r}")
        elif kind in (DepKind.RANGE, DepKind.EXTERNAL):
            problems.append(
                f"priority: {token!r} is neither an id nor 'Block X': a queue is an "
                f"order over work this backlog holds, so nothing else can be first"
            )


def _check_reserved(
    schema: Schema, reserved: tuple[str, ...], problems: list[str]
) -> None:
    """A reserved id is an id of this project, and refused where it is not (RK1031).

    The whole value of the list is that a token on it is *taken* and a token off it is a
    hazard, and both readings are worthless if the list can hold something the deriver
    cannot compare against a number. A word that is not an id would sit there looking like a
    reservation and reserve nothing — which is the silent state this declaration exists to
    replace, wearing the declaration's own name.
    """
    for token in reserved:
        if not schema.id_pattern().match(token):
            problems.append(
                f"reserved_ids: not an id of this project: {token!r} — a reservation is an "
                f"address the deriver skips, so it has to be one the deriver can read"
            )


def _scalars(raw: object) -> dict[str, object]:
    """The keys a table sets directly, less its sub-tables — `[limits]` without a role's."""
    if not isinstance(raw, Mapping):
        return {}
    return {key: value for key, value in raw.items() if not isinstance(value, Mapping)}


def _limits(raw: object, problems: list[str]) -> dict[str, int]:
    """`[limits]` — the numbers every governed file is held to, before any role says less.

    A sub-table is a role's own (`[limits.changelog]`, RK50) and is read by :func:`_by_role`;
    it is skipped here rather than rejected, so one table can carry both.
    """
    if raw is None:
        return {}
    if not isinstance(raw, Mapping):
        problems.append("limits must be a table")
        return {}
    scalars = {key: value for key, value in raw.items() if not isinstance(value, Mapping)}
    # The identity widths are legal here and are *not* returned: they bound `[project]` and
    # never a line, so they are read onto the config by :func:`_identity` and never reach the
    # schema (RK1682). One `_reject_unknown` all the same — a key refused by one reader and
    # accepted by the other is the disagreement this table has exactly one answer to.
    _reject_unknown(scalars, _LIMITS_ACCEPTED, "limits.", problems)
    return _read_limits(scalars, "limits", problems)


def _identity(raw: object, problems: list[str]) -> Identity:
    """`[limits] name/description/icon` — what a `[project]` row may cost (RK1682).

    Never per role, which :func:`_by_role` enforces by not accepting them: a project has one
    name, so a `[limits.changelog] name` would be an identity that disagrees with itself in a
    file nobody reads it out of.

    Defaulted rather than optional, unlike the table they bound: `[project]` is opt-in because
    a project may have nothing to say, and a width is what holds whatever it does say — so an
    undeclared limit is :class:`Identity`'s number and not an absent gate.
    """
    if not isinstance(raw, Mapping):
        return Identity()
    numbers: dict[str, int] = {}
    for key, field_name in _IDENTITY_KEYS.items():
        if key not in raw:
            continue
        value = raw[key]
        if not isinstance(value, int) or isinstance(value, bool) or value < 1:
            problems.append(f"limits.{key} must be a positive integer")
            continue
        numbers[field_name] = value
    return Identity(**numbers)


def _project(raw: object, problems: list[str]) -> Project | None:
    """`[project]` — what this project is called, where it says so at all (RK1682).

    None undeclared, which is the whole of opting in: a reader that asks the engine gets
    *nothing declared* rather than a name guessed off the last path segment, and the two are
    different answers. An empty table is legal and says the project has an identity it has not
    filled in yet — the same state `declare project` leaves.

    What is refused here is shape, and only shape: a row that is not a string, an empty one,
    and one carrying a line break. A **width** is not refused here — it is a `lint` finding,
    for the reason a symptom over its limit is: a config that stops parsing closes every verb
    behind it, and a long name is a row to shorten, not a project to brick.
    """
    if raw is None:
        return None
    if not isinstance(raw, Mapping):
        problems.append("project must be a table of name = …, description = …, icon = …")
        return None
    _reject_unknown(raw, _PROJECT_KEYS, "project.", problems)
    values: dict[str, str] = {}
    for key in sorted(_PROJECT_KEYS):
        if key not in raw:
            continue
        value = raw[key]
        if not isinstance(value, str) or not value.strip():
            problems.append(f"project.{key} must be a non-empty string")
            continue
        if "\n" in value or "\r" in value:
            problems.append(
                f"project.{key} must be one line: a reader prints this in a row, and a "
                f"break in it is a row that breaks the listing around it"
            )
            continue
        if key == "logo" and not _logo(value.strip(), problems):
            continue
        values[key] = value.strip()
    return Project(**values)


#: A URL, as far as this needs to tell one from a path: a scheme of **two or more** characters
#: before the colon. Two and not one, so a Windows drive (`C:/mark.svg`) falls to the absolute
#: check below it and is refused with the sentence about machines rather than about schemes.
_SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]+:")


def _logo(value: str, problems: list[str]) -> bool:
    """`[project] logo` — shape and containment, and deliberately not existence (RK1683).

    A path relative to the project root, and the relativity is the point: an absolute path is
    a statement about one machine, committed to a repository other machines clone. A URL is
    refused for one step further along the same argument — it is a statement about one host,
    and what it names can change without the commit that named it.

    Checked on **both** flavours of absolute, not on this interpreter's. `Path("/mark.svg")`
    is relative on Windows and absolute on Linux, so a config written on one and gated on the
    other would pass one machine and fail the next — which is the class of defect this key's
    whole rule is about. Forward slashes for the same reason, one layer down: a backslash is a
    separator on one OS and an ordinary filename character on the other.

    **Existence is not checked**, and that is a decision rather than an omission. A gate that
    stats the disk reports a finding on a sparse checkout, on a submodule nobody fetched and
    on an LFS pointer, none of which is a configuration defect — and existence at lint time is
    not existence at read time anyway. Whether the bytes are there is the reader's question,
    answered where the picture is drawn.
    """
    if _SCHEME.match(value):
        problems.append(
            "project.logo must be a path inside the project and not a URL: a mark served "
            "from a host is one that can change without the commit that named it"
        )
        return False
    if "\\" in value:
        problems.append(
            "project.logo must be spelled with forward slashes: a backslash separates on "
            "one operating system and is part of the filename on the other"
        )
        return False
    return _contained(value, "project.logo", problems)


def _contained(value: str, where: str, problems: list[str]) -> bool:
    """A path this config declares, held to the root it is relative to (RK1683, RK1684).

    Shared by `[files].<role>` and `[project] logo`, which is the whole of RK1684: one table
    cannot hold two path keys with two containment policies, and it held them for as long as
    only one key had ever been checked.

    **Absolute on either flavour**, never on this interpreter's. `Path("/etc/ROADMAP.md")`
    carries no drive, so Windows called it relative and resolved it under `C:\\`, while Linux
    refused the same committed bytes — which is precisely what `[files]`' own refusal said it
    was preventing. So the platform half is not a new rule here; it is the rule that was
    already written, finally applied on both machines.

    **Climbing out is new**, and refused rather than reported, for the reason the parse
    refuses every other shape: a governed file outside the root is one the clone does not
    carry, and every path this tool then prints — the `git add --` line, the report's own
    file column — addresses somewhere the repository is not. Both silent failures, which is
    what picks these two out: a backslash spelling fails loudly on the other platform, and a
    refusal there would widen this to a key that has shipped for a hundred versions.

    Segments are read the Windows way on purpose, since that reader splits on both separators
    — so `..\\other` is caught as a climb even where the spelling itself is accepted.
    """
    if value.startswith(("/", "\\")) or PureWindowsPath(value).is_absolute():
        problems.append(
            f"{where} must be relative to the project root: an absolute path is checked in "
            f"and then wrong on every other machine"
        )
        return False
    if ".." in PureWindowsPath(value).parts:
        problems.append(
            f"{where} must stay inside the project root: a path that climbs out of it names "
            f"a file the clone does not carry"
        )
        return False
    return True


def _by_role(raw: object, problems: list[str]) -> dict[str, dict[str, int]]:
    """`[limits.<role>]` — where one file is held to a different number (RK50).

    A roadmap line is refused at insertion, where the refusal costs a retry; a ledger line
    is history, and Turing's reads 938 characters at the median against a `line` of 320.
    Judging the second by the first is a report about work nobody will redo, so the number
    is per role — and per *role*, not per path, because the role is what the format knows.
    """
    if not isinstance(raw, Mapping):
        return {}
    out: dict[str, dict[str, int]] = {}
    for role, value in raw.items():
        if not isinstance(value, Mapping):
            continue
        where = f"limits.{role}"
        if role not in ROLES:
            problems.append(
                f"{where}: not a governed role ({', '.join(sorted(ROLES))}): a limit "
                f"for a file the format does not know is a limit nothing reads"
            )
            continue
        # The same accepted set as the shared table, and the identity widths refused after it
        # by name (RK1682). Not a narrower `_reject_unknown`: that function's call sites are
        # what `describing.TABLES` publishes, so two sets under one table name would be a key
        # the file refuses and the read cannot say it refuses — and *unknown key* is the wrong
        # sentence anyway. The key is known; it is the role that makes no sense.
        _reject_unknown(value, _LIMITS_ACCEPTED, f"{where}.", problems)
        for key in _IDENTITY_KEYS:
            if key in value:
                problems.append(
                    f"{where}.{key}: not per role — a project has one name, one description "
                    f"and one icon, so this width is `[limits] {key}` and nothing else"
                )
        found = _read_limits(value, where, problems)
        if found:
            out[role] = found
    return out


def _rules(raw: object, problems: list[str]) -> dict[str, dict[str, bool]]:
    """`[rules.<role>]` — a rule one file is not held to (RK52, RK66).

    Only per role: `why` is one sentence ending in a stop *because* the remainder belongs in
    the section the line points at. That reasoning is a roadmap's. A ledger adopted with
    history in it holds 233 paragraphs that were written before the rule existed, and no edit
    available to their author makes them one sentence — so the project declares the file
    exempt, rather than the tool deciding the rule never mattered there. The write path reads
    the same declaration, so what a project exempts it may also record.

    `ref = false` is the third, and it is the same shape of decision: Shio's process guide
    says a task with no rationale section carries no pointer, and three of its lines are a
    finding for obeying it. Both positions are defensible, which is what makes this
    configuration rather than a default to argue about (L6). It defaults to *required*, so
    nothing changes for a project that never declares it — and only the demand is
    negotiable, never the resolution: a pointer that is written must still point at
    something, which :mod:`roadkeep.linting` checks whatever this says.
    """
    if not isinstance(raw, Mapping):
        if raw is not None:
            problems.append("rules must be a table of per-role tables")
        return {}
    out: dict[str, dict[str, bool]] = {}
    for role, value in raw.items():
        where = f"rules.{role}"
        if role not in ROLES:
            problems.append(
                f"{where}: not a governed role ({', '.join(sorted(ROLES))}): a rule for a "
                f"file the format does not know is a rule nothing reads"
            )
            continue
        if not isinstance(value, Mapping):
            problems.append(f"{where} must be a table of rule = true|false")
            continue
        _reject_unknown(value, frozenset(_RULE_KEYS), f"{where}.", problems)
        if role == "changelog" and "ref" in value:
            # The ledger has no pointer to demand or to waive: `ship` deletes §<id> in the
            # same transaction that writes the entry, so `ref = true` here would put every
            # line that ever ships permanently in violation, and `ref = false` states what
            # `as_ledger` already guarantees. Refused rather than ignored, like every other
            # key in this file.
            problems.append(
                f"{where}.ref: the ledger carries no pointer at all — the rationale "
                f"section is deleted when the task ships, so there is none to require"
            )
            continue
        found = {
            field: _flag(value, key, True, problems)
            for key, field in _RULE_KEYS.items()
            if key in value
        }
        if found:
            out[role] = found
    return out


def _refs(
    raw: object, ref_scheme: str, declared: Mapping[str, Path], problems: list[str]
) -> dict[str, str]:
    """`[refs]` — which namespace a prose role's outline addresses live in (RK340).

    Its own table and not a fourth key under `[rules.<role>]`, which says which rules a file
    is *not held to* and whose every value is a flag: a namespace is a name, and a string
    among booleans is the shape that made `markers.ledger` carry half of two decisions.

    Three refusals, each of them a way for a namespace to fail to be one:

    * **A prose role only.** The roadmap and the ledger hold lines and not headings, so a
      prefix on one addresses nothing — and the deferred store carries the section a pause
      kept, which is the prose role it came from and not a fourth namespace.
    * **Under an outline only.** The id scheme's anchor *is* the id, and ids are already one
      namespace this format refuses to spend twice; prefixing them would put a second address
      on a section whose first one the roadmap derives.
    * **Unique.** Two roles sharing a prefix is the collision this exists to end, one level
      up, and it would be the harder one to see: the addresses would agree and the files
      would not.

    A role a project does not declare is refused too. It reads as configuration nothing
    applies, and the one thing worse than an unresolvable address is a declaration the author
    believes resolved it.
    """
    if raw is None:
        return {}
    if not isinstance(raw, Mapping):
        problems.append("refs must be a table of role = \"<prefix>\"")
        return {}
    out: dict[str, str] = {}
    for role, value in raw.items():
        where = f"refs.{role}"
        if role not in PROSE_ROLES:
            problems.append(
                f"{where}: not a prose role ({', '.join(PROSE_ROLES)}): only a file that "
                f"declares headings has addresses to put in a namespace"
            )
            continue
        if not isinstance(value, str) or not REF_PREFIX_RE.match(value):
            problems.append(
                f"{where} must be one word of letters and digits starting with a letter: "
                f"it is written in front of an address as <prefix>{REF_SEPARATOR}<x.y>"
            )
            continue
        if ref_scheme != "outline":
            problems.append(
                f"{where}: a namespace is for ref_scheme = \"outline\" — under \"id\" the "
                f"anchor is the task's own id, which is already unique across the project"
            )
            continue
        if role not in declared:
            problems.append(
                f"{where}: this project declares no {role!r} file, so the namespace "
                f"addresses nothing — declare it under [files], or drop this line"
            )
            continue
        taken = next((other for other, one in out.items() if one == value), None)
        if taken is not None:
            problems.append(
                f"{where}: {value!r} is already {taken}'s namespace, and two roles sharing "
                f"one is the collision a namespace exists to end"
            )
            continue
        out[role] = value
    return out


def _read_limits(raw: Mapping[str, object], where: str, problems: list[str]) -> dict[str, int]:
    out: dict[str, int] = {}
    for key, field_name in _LIMIT_KEYS.items():
        if key not in raw:
            continue
        value = raw[key]
        if not isinstance(value, int) or isinstance(value, bool):
            problems.append(f"{where}.{key} must be an integer")
            continue
        out[field_name] = value
    return out


def _scope(raw: object, problems: list[str], table: str = "non_goals") -> Scope | None:
    """`[non_goals]` — declared at all means governed, and each number may be left default.

    An empty table is legal and is the shortest way to opt in: what a project is declaring
    is *that* the list is a schema, and the two limits are what it may then also tune (L6).

    ``table`` is which of the two lists is being read (RK1265). `[criteria]` is the same two
    numbers about the positive twin, so the reader is one function and only the problems it
    reports name the key — two copies would be two opt-ins that came to accept different shapes.
    """
    if raw is None:
        return None
    if not isinstance(raw, Mapping):
        problems.append(f"{table} must be a table of lead = …, why = …")
        return None
    _reject_unknown(raw, _SCOPE_KEYS, f"{table}.", problems)
    numbers: dict[str, int] = {}
    for key in sorted(_SCOPE_KEYS):
        if key not in raw:
            continue
        value = raw[key]
        if not isinstance(value, int) or isinstance(value, bool) or value < 1:
            problems.append(f"{table}.{key} must be a positive integer")
            continue
        numbers[key] = value
    return Scope(**numbers)


#: `[report]` — one key, and refused like every other. A table with room for a token or a
#: URL is a table somebody puts a token in; the only thing declarable here is *where* a
#: defect in this tool would be filed, and filing it is still a command a person types.
_REPORT_KEYS = frozenset({"upstream"})

#: `owner/repo`, which is what `gh --repo` takes. Checked because the alternative to a
#: shape here is a shape guessed by whatever the operator pipes the capture into.
_UPSTREAM = re.compile(r"^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$")


def _requirement_means(raw: object) -> dict[str, str]:
    """What each declared requirement **is**, where the project said so (RK1467).

    `[requirements] declared` may be written as a list of words or as a table mapping each to
    a sentence, and this reads the second half of the second form. One key and not two, so
    there is no pair to police: a `means` beside `declared` could name a word nothing declares,
    and the shape that cannot be wrong is the one where the sentence hangs off the word.

    Measured on a project whose line carried `requires: upstream`. `pick` set it aside with
    every ready line and answered *nothing to pick*; what the work needed, once somebody read
    past that, was a step in an action already in the repository the caller did have, and the
    upstream half shrank to a pin bump. Nothing anywhere said what `upstream` had been declared
    to mean, so the refusal could not be weighed — only believed.

    Empty for the list form and for anything unreadable, which is every project until one
    writes a sentence: the vocabulary is the contract and this is a courtesy on top of it.
    """
    if not isinstance(raw, Mapping):
        return {}
    stated = raw.get("declared")
    if not isinstance(stated, Mapping):
        return {}
    return {
        str(word): value.strip()
        for word, value in stated.items()
        if isinstance(value, str) and value.strip()
    }


def _requirements(raw: object, problems: list[str]) -> tuple[str, ...]:
    """`[requirements] declared` — the vocabulary a `(requires: …)` group quotes from (RK1297).

    Empty undeclared, which is what makes the axis opt-in and refusable at once: a project
    that never wrote this table refuses the first requirement an author types, and the
    refusal names the table instead of listing nothing. Nothing here is defaulted for the
    reason `[non_goals]` is not — a built-in vocabulary would be this tool deciding what a
    backlog's world contains, and `hardware` means nothing to a project that ships prose.

    Every token is held to the shape the line can carry, and it is checked *here* rather
    than only at the write: a word with a comma in it splits into two on the way back out,
    so a vocabulary nothing could quote would be declared once and refuse every `add` after
    it, in a file the author is not looking at.
    """
    if raw is None:
        return ()
    if not isinstance(raw, Mapping):
        problems.append("requirements must be a table")
        return ()
    _reject_unknown(raw, _REQUIREMENTS_KEYS, "requirements.", problems)
    # A table declares the same vocabulary **and what each word means** (RK1467): the keys are
    # the words, so every reader below is unchanged and the sentences are read separately.
    stated = raw.get("declared")
    named = (
        list(stated)
        if isinstance(stated, Mapping)
        else _string_list(stated, "requirements.declared", problems)
    )
    declared = tuple(dict.fromkeys(named))
    bad = [one for one in declared if not one or one.strip() != one or _UNQUOTABLE.search(one)]
    if bad:
        problems.append(
            f"requirements.declared names {', '.join(repr(one) for one in bad)}, which a "
            f"line cannot carry: the group closes at the first ')' and separates on ',', so "
            f"a requirement is one word with neither"
        )
    return tuple(one for one in declared if one not in bad)


#: What a requirement may not contain, for the reason the deps group has the same rule: the
#: `(requires: …)` slot closes at the first `)` and splits on `, `, so either inside a token is
#: line that stops parsing and no verb reaches again.
_UNQUOTABLE = re.compile(r"[(),]")


def _held(raw: object, problems: list[str]) -> int:
    """`[claims] held` — minutes, bounded at both ends (RK151).

    The bound is the design and not a guard rail. Below a minute a claim expires before the
    worker has read the brief it came with; above :data:`CLAIM_HELD_MAX` an abandoned claim
    outlives the session that abandoned it, which is the lock this mechanism exists not to be.
    Between them the number is a judgement about this backlog, which is why it is declarable
    at all — and the refusal names the unit, because the one way to be badly wrong here is to
    write seconds in a key that reads minutes.
    """
    if raw is None:
        return CLAIM_HELD
    if not isinstance(raw, Mapping):
        problems.append("claims must be a table of held = <minutes>")
        return CLAIM_HELD
    _reject_unknown(raw, _CLAIMS_KEYS, "claims.", problems)
    value = raw.get("held")
    if value is None:
        return CLAIM_HELD
    if not isinstance(value, int) or isinstance(value, bool) or not 1 <= value <= CLAIM_HELD_MAX:
        problems.append(
            f"claims.held must be minutes, from 1 to {CLAIM_HELD_MAX}: a claim shorter than "
            f"that expires before the brief is read, and a longer one is the lock an expiry "
            f"exists not to be"
        )
        return CLAIM_HELD
    return value


def _validation(raw: object, problems: list[str]) -> Validation | None:
    """`[validation]` — opt-in, and `from` an id when it is written (RK1692)."""
    if raw is None:
        return None
    if not isinstance(raw, Mapping):
        problems.append("validation must be a table, with an optional from = '<id>'")
        return None
    _reject_unknown(raw, _VALIDATION_KEYS, "validation.", problems)
    value = raw.get("from")
    if value is None:
        return Validation()
    if not isinstance(value, str):
        problems.append("validation.from must be the id of a ledger entry, as a string")
        return Validation()
    return Validation(start=value)


def _check_start(
    schema: Schema, validation: Validation | None, problems: list[str]
) -> None:
    """`validation.from` is an id of this project (RK1692), refused where it is not.

    The shape at the read and never the file: that the ledger carries the entry is asked where
    the start is placed, because reading the ledger here would charge every command — the hook
    among them — for a table only two reads consult.
    """
    if validation is None or validation.start is None:
        return
    if not schema.id_pattern().match(validation.start):
        problems.append(
            f"validation.from: not an id of this project: {validation.start!r} — it names "
            f"the first ledger entry a verdict is asked of"
        )


def _upstream(raw: object, problems: list[str]) -> str | None:
    if raw is None:
        return None
    if not isinstance(raw, Mapping):
        problems.append("report must be a table of upstream = 'owner/repo'")
        return None
    _reject_unknown(raw, _REPORT_KEYS, "report.", problems)
    value = raw.get("upstream")
    if value is None:
        return None
    if not isinstance(value, str) or not _UPSTREAM.match(value):
        problems.append("report.upstream must be 'owner/repo'")
        return None
    return value


def _projects(raw: object, base: Path, problems: list[str]) -> tuple[Sibling, ...]:
    """`[projects]` — each sibling and where it is read from (RK1716).

    The path is resolved here and **not checked for existence**, nor the remote for reach: a
    sibling unavailable on this machine is a dep that resolves as unresolvable with that
    reason, which is an answer about the dep, while a refused config would take every other
    command down with it.
    """
    if raw is None:
        return ()
    if not isinstance(raw, Mapping):
        problems.append("projects must be a table of name = 'path' or name = { path = … }")
        return ()
    out: list[Sibling] = []
    for name, value in raw.items():
        where = f"projects.{name}"
        if not _PROJECT_NAME.match(name):
            problems.append(f"{where}: a sibling is named by a word a dep can spell, not {name!r}")
            continue
        fields = value if isinstance(value, Mapping) else {"path": value}
        if isinstance(value, Mapping):
            _reject_unknown(value, _PROJECTS_KEYS, f"{where}.", problems)
        spelled = {key: fields.get(key) for key in ("path", "git", "ref")}
        wrong = [k for k, v in spelled.items() if v is not None and not (isinstance(v, str) and v.strip())]
        if wrong:
            problems.append(f"{where}.{wrong[0]} must be a non-empty string")
            continue
        if spelled["path"] is None and spelled["git"] is None:
            problems.append(f"{where} must say where the sibling is, as path = '…' or git = '…'")
            continue
        if spelled["ref"] is not None and spelled["git"] is None:
            problems.append(f"{where}.ref names a revision of a remote, and no git = '…' is declared")
            continue
        out.append(
            Sibling(
                name=name,
                path=(base / spelled["path"]).resolve() if spelled["path"] else None,
                git=spelled["git"],
                ref=spelled["ref"],
            )
        )
    return tuple(out)


def _incidental(raw: object, problems: list[str]) -> tuple[str, ...]:
    """`[history] incidental` — paths a commit touches that are not the work (RK1496).

    Refused the way every other path key here is: relative, posix-separated, and named rather
    than matched. **Still no globs** — a pattern is a rule about files nobody has listed, and
    the argument for declaring this is that a project states what its own hook writes rather
    than a reader guessing at a shape.

    **A directory is named with a trailing slash** (RK1686), and that is not the rule above
    loosening but the same rule about a different population. RK1496 was written for a hook
    stamping a version into three files: enumerable, stable, and a project can name them. A
    project that commits its generated art has 37 sprites and the `.import` sidecar its engine
    writes beside each — 74 paths the *generator* names, and a new one every time it runs. So
    `docs/design/art/` is still the project stating what it owns; what stays refused is `*`
    and `?`, which are a shape guessed at rather than a place named.
    """
    if raw is None:
        return ()
    if not isinstance(raw, Mapping):
        problems.append("history must be a table with 'incidental'")
        return ()
    _reject_unknown(raw, _HISTORY_KEYS, "history.", problems)
    value = raw.get("incidental")
    if value is None:
        return ()
    named = _string_list(value, "history.incidental", problems)
    out: list[str] = []
    for one in named:
        if Path(one).is_absolute():
            problems.append(f"history.incidental '{one}' must be relative to the project root")
            continue
        if "*" in one or "?" in one:
            problems.append(
                f"history.incidental '{one}' is a pattern: name the file, or the directory "
                f"with a trailing '/' — a glob is a rule about files nobody has listed"
            )
            continue
        # As git spells one, which is what the reader compares against: a backslash here is a
        # path that silently matches nothing, and matching nothing is this filter doing less.
        out.append(one.replace("\\", "/"))
    return tuple(out)


def incidental_for(declared: Sequence[str], path: str) -> str:
    """Which declared entry accounts for this path, or `""` where none does (RK1686).

    One matcher, because the key means one thing: `unclosed` asks whether a commit carried
    only what is not the work, and `weight` asks how much of a commit was. Two readers
    spelling the membership test differently is one key with two meanings, which is what a
    trailing slash would otherwise have quietly produced — a prefix matching in the reader
    that grew it and nowhere else.

    The **entry** and not a boolean, because a reader counting what each declaration was the
    reason for needs the declaration and has only the path.
    """
    for one in declared:
        if one.endswith("/") and path.startswith(one):
            return one
        if path == one:
            return one
    return ""


def _budgets(raw: object, base: Path, problems: list[str]) -> tuple[Budget, ...]:
    """`[budgets]` — a path to what it may cost. Refused, like every other key here."""
    if raw is None:
        return ()
    if not isinstance(raw, Mapping):
        problems.append("budgets must be a table of path = { lines = …, bytes = … }")
        return ()
    out: list[Budget] = []
    for name, value in raw.items():
        where = f"budgets.'{name}'"
        if not isinstance(value, Mapping):
            problems.append(f"{where} must be a table with 'lines' and/or 'bytes'")
            continue
        _reject_unknown(value, _BUDGET_KEYS, f"{where}.", problems)
        if Path(name).is_absolute():
            problems.append(
                f"{where} must be relative to the project root: an absolute path is "
                f"checked in and then wrong on every other machine"
            )
            continue
        if not _BUDGET_KEYS & set(value):
            # Declared *nothing*, which is a different mistake from declaring a number
            # this rejected: reporting both would send the reader to fix the wrong line.
            problems.append(
                f"{where} declares neither lines nor bytes: an entry that holds nobody "
                f"to anything reads as a budget and is the arrangement being replaced"
            )
            continue
        numbers = _positive(value, where, problems)
        if numbers:
            out.append(Budget(path=(base / name).resolve(), **numbers))
    return tuple(out)


def _positions(source: Path | None) -> dict[tuple[str, str], int]:
    """Which line of the config each `table.key` is written on (RK1067).

    Read off the text and never through the parse, for :func:`_declared_at`'s reason:
    `tomllib` keeps no positions, and a refusal that cited `roadkeep.toml:0` would be the
    one address in this tool that opens nothing. Coarse on purpose — the first assignment
    of a key under a header — because what a reader needs is the line to go and look at,
    and a second parser written to be exact about it is a second parser to keep right.
    """
    if source is None:
        return {}
    try:
        text = source.read_text(encoding="utf-8")
    except OSError:
        return {}
    found: dict[tuple[str, str], int] = {}
    table = ""
    for lineno, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        header = re.match(r"^\[([^\]]+)\]$", stripped)
        if header:
            table = header.group(1)
            continue
        key = re.match(r'^([A-Za-z_][A-Za-z0-9_]*|"[^"]+")\s*=', stripped)
        if key and (table, key.group(1)) not in found:
            found[(table, key.group(1))] = lineno
    return found


def _origins(
    source: Path | None, declared: Mapping[str, object], role: str = ""
) -> tuple[tuple[str, str], ...]:
    """Where each limit this project set was declared, as the clause a refusal prints.

    Only the keys the project actually wrote: a limit it never declared has no line, and
    :meth:`Schema.source_of` says *this tool's default* rather than inventing a citation —
    which of the two numbers a refusal is about being exactly the fact the author needs.
    """
    if source is None:
        return ()
    where = source.name
    table = f"limits.{role}" if role else "limits"
    at = _positions(source)
    out: list[tuple[str, str]] = []
    for key, attribute in _LIMIT_KEYS.items():
        # Either spelling, because the two callers hold different ones: the top-level table
        # arrives as it was written (`why`) and a role's arrives already translated to the
        # field it sets (`why_max`), and a citation that only knew one would silently drop
        # every per-role number — the ones RK50 exists for and the ones most worth citing.
        if key not in declared and attribute not in declared:
            continue
        lineno = at.get((table, key))
        address = f"{where}:{lineno}" if lineno else where
        out.append((attribute, f"{address} [{table}].{key}"))
    return tuple(out)


def _grammars(raw: object, problems: list[str]) -> dict[str, Grammar]:
    """`[grammar.<role>]` — one role's shape, refused key by key like every other table.

    Every name is checked against a closed set and never taken (RK1064): a `drop` naming a
    field this format does not have is a slot the author believes is gone, which is the
    same failure an unignored `symptom_max` typo is one layer down. The role itself is
    checked too — a grammar for a file `[files]` does not declare is a shape nothing reads.
    """
    if raw is None:
        return {}
    if not isinstance(raw, Mapping):
        problems.append("grammar must be a table of role = { extends = …, drop = […] }")
        return {}
    out: dict[str, Grammar] = {}
    for role, value in raw.items():
        where = f"grammar.{role}"
        if role not in ROLES:
            problems.append(f"{where} is not a role ({', '.join(ROLES)})")
            continue
        if not isinstance(value, Mapping):
            problems.append(f"{where} must be a table with {', '.join(sorted(_GRAMMAR_KEYS))}")
            continue
        _reject_unknown(value, _GRAMMAR_KEYS, f"{where}.", problems)
        extends = value.get("extends", "roadmap")
        if not isinstance(extends, str) or extends not in ROLES:
            problems.append(f"{where}.extends is not a role ({', '.join(ROLES)})")
            continue
        markers = _named(value.get("markers"), MARKER_NAMES, f"{where}.markers", problems)
        drop = _named(value.get("drop"), DROPPABLE, f"{where}.drop", problems)
        # The states a role carries are the tool's own and not a project's to declare, so
        # what a shipped grammar said stays said: a project reshapes the line under it.
        states = DEFAULT_GRAMMARS.get(role, Grammar()).states
        out[role] = Grammar(extends=extends, markers=markers, drop=drop, states=states)
    return out


def _named(
    raw: object, allowed: Mapping[str, str], where: str, problems: list[str]
) -> tuple[str, ...]:
    """A list of names from a closed set, or a problem naming what the set holds."""
    if raw is None:
        return ()
    names = _string_list(raw, where, problems)
    unknown = [name for name in names if name not in allowed]
    if unknown:
        problems.append(
            f"{where} names {', '.join(unknown)}, which is not one of "
            f"{', '.join(sorted(allowed))}"
        )
        return ()
    return tuple(dict.fromkeys(names))


def _read_budget(
    raw: object, problems: list[str]
) -> tuple[int | None, int | None, int | None]:
    """`[reads]` — what an answer this tool composes may cost the caller (RK1286, RK1476, RK1685).

    Opt-in and refused like every other key here rather than defaulted, which is `[tools]`'
    rule and `[criteria]`'s: a ceiling this tool chose for somebody's answer would be a number
    nobody looked at, and a gate that reported on the first run is one that gets bypassed.

    Three keys, and **independent** — unlike `[tools]`, where `session` is a sum over what
    `characters` governs and is meaningless without it. `brief` bounds the read that replaces
    reading the roadmap, `list` bounds the listing over a whole file and `show` bounds one
    join of several ids; a project may want any of them without the others, and the table's
    own refusal is the one that fires when it declares none.
    """
    keys = ("brief", "list", "show")
    if raw is None:
        return None, None, None
    if not isinstance(raw, Mapping):
        problems.append("reads must be a table of brief = <characters>")
        return None, None, None
    _reject_unknown(raw, _READS_KEYS, "reads.", problems)
    if all(raw.get(key) is None for key in keys):
        # `[tools]`' own refusal: a table that holds nobody to anything reads as a budget and
        # is exactly the arrangement being replaced.
        problems.append(
            "reads declares no brief, no list and no show: a table that holds nobody to "
            "anything reads as a budget and is the arrangement being replaced"
        )
        return None, None, None
    found: list[int | None] = []
    for key in keys:
        value = raw.get(key)
        if value is not None and (
            not isinstance(value, int) or isinstance(value, bool) or value < 1
        ):
            problems.append(f"reads.{key} must be a positive integer")
            value = None
        found.append(value)
    return found[0], found[1], found[2]


def _tool_budget(raw: object, problems: list[str]) -> tuple[int | None, int | None]:
    """`[tools]` — what one served tool may cost, and what the whole surface may (RK1059/1097).

    Refused like every other key here rather than defaulted: a ceiling this tool chose for
    somebody's surface would be a number nobody looked at, which is the state RK464 named
    and declined to fix by guessing.

    `session` is optional beside a declared `characters` and never instead of it. Per tool is
    the one that names an author — it is refused by whoever just edited that description —
    and it was right about *which* tool to blame and silent about the sum, which is how this
    repo reached 52 tools and 50,673 characters against a ceiling of 135,200 nobody chose.
    A total is the only rule that catches a list growing by verbs each of which is
    unremarkable, and it is offered rather than imposed for exactly RK1059's reason.
    """
    if raw is None:
        return None, None
    if not isinstance(raw, Mapping):
        problems.append("tools must be a table of { characters = … }")
        return None, None
    _reject_unknown(raw, _TOOLS_KEYS, "tools.", problems)
    if "characters" not in raw:
        # The same mistake `[budgets]` names: an entry that holds nobody to anything reads
        # as a budget and is exactly the arrangement being replaced. `session` alone does not
        # answer it: a surface under its total with one 30,000-character tool in it is the
        # state per-tool exists to refuse.
        problems.append(
            "tools declares no characters: a table that holds nobody to anything reads "
            "as a budget and is the arrangement being replaced"
        )
        return None, None
    numbers: dict[str, int | None] = {"characters": None, "session": None}
    for key in ("characters", "session"):
        if key not in raw:
            continue
        number = raw[key]
        if not isinstance(number, int) or isinstance(number, bool) or number < 1:
            problems.append(f"tools.{key} must be a positive integer")
            continue
        numbers[key] = number
    if numbers["characters"] is None:
        return None, None
    if numbers["session"] is not None and numbers["session"] < numbers["characters"]:
        # Not arithmetic pedantry: a total below what one tool may cost makes the per-tool
        # number unreachable, so one of the two was typed without reading the other.
        problems.append(
            f"tools.session is {numbers['session']} and tools.characters is "
            f"{numbers['characters']}: a surface may not cost less than one tool in it"
        )
        return numbers["characters"], None
    return numbers["characters"], numbers["session"]


def _positive(
    value: Mapping[str, object], where: str, problems: list[str]
) -> dict[str, int]:
    """The budget's two numbers, each one a positive integer or a problem."""
    out: dict[str, int] = {}
    for key in sorted(_BUDGET_KEYS):
        if key not in value:
            continue
        number = value[key]
        if not isinstance(number, int) or isinstance(number, bool) or number < 1:
            problems.append(f"{where}.{key} must be a positive integer")
            continue
        out[key] = number
    return out


def _paths(raw: object, base: Path, problems: list[str]) -> dict[str, Path]:
    if raw is None:
        return {role: base / rel for role, rel in DEFAULT_PATHS.items()}
    if not isinstance(raw, Mapping):
        problems.append("files must be a table of role = path")
        return {}
    _reject_unknown(raw, frozenset(ROLES), "files.", problems)
    out: dict[str, Path] = {}
    for role in ROLES:
        if role not in raw:
            continue
        value = raw[role]
        if not isinstance(value, str):
            problems.append(f"files.{role} must be a string path")
            continue
        # RK1684. The same reading `[project] logo` gets, and the same function: this key
        # asked `Path.is_absolute()`, which is whichever interpreter is running, so the
        # sentence it printed about *every other machine* was the one thing it could not keep.
        if not _contained(value, f"files.{role}", problems):
            continue
        out[role] = (base / Path(value)).resolve()
    return out


def _string_list(raw: object, where: str, problems: list[str]) -> list[str]:
    if raw is None:
        return []
    if not isinstance(raw, list) or not all(isinstance(item, str) for item in raw):
        problems.append(f"{where} must be a list of strings")
        return []
    return list(raw)
