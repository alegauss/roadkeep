"""Resolving a dep against the backlog it names (RK28).

A dep is a claim about other work, and there are five different answers to "is it
done?" — shipped, still open, *set aside*, no such task, and *unanswerable*. Collapsing
the last one into "still open" is what makes a permanently blocked task read like the next
one to start, which is the whole reason this module exists rather than a boolean.

The fifth is the same honesty one state further in (RK92). A deferred dep is none of the
other four: not shipped, not open — the store is not the roadmap — not unknown, since it
is recorded and findable, and not unresolvable, which is `retire`'s "never" and a pause
can end. Read as open, a task is offered whose blocker nobody is working; read as
unresolvable, a task is buried that unblocks the moment the dep resumes. So it is
:attr:`DepStatus.DEFERRED`, and the task waiting on it is
:attr:`Readiness.PAUSED` — blocked for now, which is neither of the two blocked already
told apart.

The interesting case is the one the corpora already write. Shio has `(deps: Block P)`
and Turing has `(deps: real design partners)`: real work does wait on a whole block,
and on things that are not tracked work at all. So:

* a **task** dep resolves against the roadmap and the ledger;
* a **block** dep resolves against that block's :class:`Stage` and against nothing else
  (RK432). "Nothing open" was two states and only one of them means waiting is over: a
  heading `block add` wrote before its first line resolved as done, so a task waiting on
  work nobody had filed was offered as ready. What makes a block finished is the ledger
  filing something under the label, never the heading — which every organised file gets at
  declaration time. `empty` and `unknown` are one answer about the *dep* and two facts
  about the *label*, and :attr:`Standing.sentence` is what says which;
* an **external** dep is :attr:`DepStatus.UNRESOLVABLE` forever, and a task carrying
  one is never *ready*, it is blocked outside the backlog. Naming that is the
  difference between an answer and a guess.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from roadkeep.config import Config, Sibling, declares
from roadkeep.kernel.document import Document, Entry
from roadkeep.kernel.schema import Dep, DepKind, Schema, Task


class Where(StrEnum):
    """Which absence an id is (RK240) — the question three refusals ask after "not here".

    Not a readiness and not a dep status: those rank work, and this only says where to
    look. The three are told apart because only the last one is a typo — an id that
    shipped, one that was abandoned and one nobody ever wrote are three different next
    actions, and a refusal that says "no such task" for all three sends two of the three
    authors to search a file that is right.
    """

    #: The roadmap carries it as an open line.
    OPEN = "open"
    #: The deferred store holds it (RK1213). Here for the reason :attr:`Stage.PAUSED` is one
    #: level up (RK92, RK429): a pause is not an absence, and reading it as one loses the very
    #: fact a `resume` would change. It was the fourth state this enum did not have, so
    #: `amend`, `restate` and `status` refused a paused line in the words a typo gets, while
    #: `sentence` said *no file mentions it* about a line the store carries verbatim.
    PAUSED = "paused"
    #: The dismissed store holds it (RK1618) — a finding somebody traced and did not file.
    #: A fifth state for :attr:`PAUSED`'s reason exactly: an id in that store is not an
    #: absence, and reading it as one loses the very fact a `reopen` would change — and
    #: sends the reader to look for work that was deliberately never filed.
    DISMISSED = "dismissed"
    #: The ledger carries it, shipped or retired — :attr:`Whereabouts.marker` says which.
    RECORDED = "recorded"
    NOWHERE = "nowhere"


@dataclass(frozen=True, slots=True)
class Whereabouts:
    """Where an id actually is, in one type and one sentence (RK240).

    Two modules composed this independently and in the same words — `deferring` for
    `resume`'s :class:`~roadkeep.deferring.NotSetAside`, `sections` for `anchor.unknown` —
    which is a resolution copied rather than called: the copy is what goes stale when the
    other is corrected. It lives here because the fact is about an **id**, and this module
    is where an id's state is already read from every file that can hold one.

    A type rather than the string both callers printed, because one of them *acts* on the
    state: `sections._unknown` offers `record amend` only for an id the ledger holds, and
    deciding that from the truthiness of a sentence is a branch that reads prose. So the
    marker is carried, :attr:`sentence` is the one spelling, and the door is chosen from
    :attr:`Where`.
    """

    where: Where
    #: The ledger's marker where it holds the id — ✅ or 🗑 — and empty otherwise.
    marker: str = ""

    @classmethod
    def of(cls, config: Config, task_id: str) -> Whereabouts:
        """Read the files, roadmap first, and the ledger only where it can still answer.

        The order is the answer's own, and it is :meth:`Standing.of`'s (RK1213): open work,
        then paused work, then the ledger — so the reading for an id and the reading for the
        label it sits under cannot disagree about the same state. A project that declares no
        changelog or no store simply has fewer answers rather than a different order.
        """
        if config.document("roadmap").by_id().get(task_id) is not None:
            return cls(Where.OPEN)
        if config.on_disk("deferred"):
            if config.document("deferred").by_id().get(task_id) is not None:
                return cls(Where.PAUSED)
        if config.on_disk("dismissed") and (
            config.document("dismissed").by_id().get(task_id) is not None
        ):
            # Before the ledger and after the pause (RK1618), which is the order's own rule:
            # this reads down from *most alive* to *least*, and a finding ruled out is one
            # command from open while a recorded id is not.
            return cls(Where.DISMISSED)
        if config.on_disk("changelog"):
            recorded = config.document("changelog").by_id().get(task_id)
            if recorded is not None:
                return cls(Where.RECORDED, recorded.task.status)
        return cls(Where.NOWHERE)

    @property
    def recorded(self) -> bool:
        return self.where is Where.RECORDED

    @property
    def paused(self) -> bool:
        return self.where is Where.PAUSED

    @property
    def dismissed(self) -> bool:
        return self.where is Where.DISMISSED

    @property
    def sentence(self) -> str:
        """The clause a refusal appends after naming where the id is not.

        The paused one names its verb (RK1213), and it is the only one of the four that can:
        a shipped id has no way back and a typo has nothing to go back to, while a pause is
        one command from open — which is RK91's whole argument for the store existing.
        """
        if self.where is Where.OPEN:
            return "it is open in the roadmap"
        if self.where is Where.PAUSED:
            return "the deferred store holds it — `resume` brings it back"
        if self.where is Where.DISMISSED:
            # Names its verb for the pause's reason (RK1618): a finding ruled out is one
            # command from open, which is what makes it a state and not an absence.
            return "the dismissed store holds it — `reopen` files it as work"
        if self.where is Where.RECORDED:
            return f"the changelog records it as {self.marker}"
        return "no file mentions it"


class NotOpen(ValueError):
    """Only an open task can be written to, and the ways of not being one differ.

    Lives here rather than in the command that first needed it (RK6) because "is this
    id open?" is a question about every file that can hold one, and reporting
    "no such task" for one that shipped yesterday sends the reader to the wrong file.

    **Below :class:`Whereabouts` and composed from it** (RK1213). It carried a bare
    `shipped: bool`, so the three states it could not spell collapsed into one: a paused id
    was refused in the words a typo gets, and the door back — `resume` — was named by
    nothing, on the one absence that has a door. A second bool would have been the same
    question asked twice, so the answer is the type RK240 already built to answer it, and the
    sentence has one spelling for every caller that asks.
    """

    def __init__(self, task_id: str, where: str, found: Whereabouts) -> None:
        self.task_id = task_id
        self.found = found
        detail = (
            "it is already in the changelog"
            if found.recorded
            else found.sentence
            if found.paused
            else "nothing there carries that id"
        )
        super().__init__(f"no open task {task_id} in {where}: {detail}")

    @property
    def shipped(self) -> bool:
        """Kept as the reading it always was, now derived rather than passed."""
        return self.found.recorded


class Stage(StrEnum):
    """Which state a **block** is in (RK429) — :class:`Where` for a label.

    A block is discovered and never registered, so "nothing open in Block C" was the one
    answer four different facts produced: the work is done, its lines were all set aside,
    the heading was opened before any line, or the letter is a typo. One sentence for four
    states, and only the last is a mistake — which is why a query that collapses them sends
    three of the four readers to grep the ledger this tool exists to replace.

    The discriminator between `finished` and `empty` is **entries under the label** and
    never the heading: `block add` writes the heading into every organised file at
    declaration time, so a heading proves the label was declared and nothing more. The
    gate made that choice first, for a queue token (`priority.block-empty` against
    `priority.block-unstarted`), and reads it from here since RK434 —
    :func:`~roadkeep.linting._dead_block` maps a stage to a code and a tier, and decides no
    state of its own.

    :attr:`PAUSED` is here for the reason :attr:`Readiness.PAUSED` is (RK92): a block
    whose every line was deferred is not finished and not empty, and reading it as either
    loses the one fact about it that a `resume` would change.
    """

    #: Nothing open and the ledger records work, on a label `[blocks] standing` declares
    #: (RK1180): the block is **caught up** rather than finished. A category that receives work
    #: forever — realignment of what already shipped, a triage lane — is empty only in the sense
    #: that nobody has filed the next one yet, and reading that as completion made one such block
    #: declared, emptied and dropped three times in a session, each drop followed within the hour
    #: by a finding that re-declared it. The churn in the file was not the cost: a host project
    #: hangs a block-completion sweep off the signal, designed to run once per capability.
    CURRENT = "caught up"
    #: The roadmap carries open lines under it. Nothing here is about them.
    LIVE = "live"
    #: Nothing open, and the ledger records entries filed under the label. Not "shipped":
    #: a retirement is filed there too, and the ledger having the last word is the claim.
    FINISHED = "finished"
    #: Nothing open, and the deferred store holds lines under it. Checked before the
    #: ledger, because a block that shipped half its work and set the rest aside has work.
    PAUSED = "paused"
    #: Declared, and no file files a task line under it — a heading before its lines.
    EMPTY = "empty"
    #: No heading in the roadmap or the ledger. The only one that is a typo, and the same
    #: oracle every other refusal about a label uses, so the four answers cannot disagree.
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class Standing:
    """What became of a block, in one type and one sentence (RK429).

    The block analogue of :class:`Whereabouts`, and here for its reason: the fact is about
    a label, and this module is already where a label is read from every file that can
    declare one. Not :class:`~roadkeep.blocking.Standing`, which is what one heading stands
    over inside one file.

    :attr:`sentence` is the one spelling, so `brief`, `pick` and `list` answer a finished
    block in the same words; callers that *act* on the state branch on :attr:`stage`, never
    on the prose — a `list` that read the sentence to decide its exit code would be the
    second reader of a rule this states once.

    **Every count is taken whatever the state is.** An early return would make `recorded`
    read 0 for a live block the ledger files thirty entries under, and a payload whose
    fields are only true in the branch that needed them is one a caller reads wrongly
    exactly once.
    """

    #: The label as the caller typed it, for a payload that has to name what was asked.
    label: str
    stage: Stage
    #: The label as this project spells one — `Block C`, or whatever `heading_word` says.
    named: str
    #: Open lines the roadmap files under it.
    open: int = 0
    #: Entries the ledger files under it — shipped **and** retired, which is what a ledger
    #: records. The count is the evidence for `finished`, so it is carried and not recomputed.
    recorded: int = 0
    #: Lines the deferred store holds under it (RK92) — the work a `resume` brings back.
    paused: int = 0

    @classmethod
    def of(cls, backlog: Backlog, label: str) -> Standing:
        """Read every file that can file a line under a label, and rank what they say.

        The order is the answer's own: open work outranks paused work, which outranks a
        ledger, because each of those is a reason the one below it is not the whole story.
        A block that shipped nine lines and deferred the tenth is not finished.
        """
        named = backlog.config.schema.block_named(label)
        if label not in backlog.declared_blocks():
            return cls(label, Stage.UNKNOWN, named)
        counts = {
            "open": len(backlog.open_in_block(label)),
            "recorded": 0 if backlog.ledger is None else len(backlog.ledger.block(label)),
            "paused": 0 if backlog.store is None else len(backlog.store.block(label)),
        }
        if counts["open"]:
            stage = Stage.LIVE
        elif counts["paused"]:
            stage = Stage.PAUSED
        elif counts["recorded"]:
            # Which kind of block this is, asked of the project and not guessed from the counts
            # (RK1180, L6): the numbers are identical for a project that finished and a standing
            # category that is caught up, and only the plan knows which it is looking at.
            stage = (
                Stage.CURRENT if label in backlog.config.standing else Stage.FINISHED
            )
        else:
            stage = Stage.EMPTY
        return cls(label, stage, named, **counts)

    @property
    def settled(self) -> bool:
        """Whether this is one of the states an empty answer needs explaining by.

        `live` is not: a listing that came back empty under a live block was emptied by
        the filter, and a sentence about the block would answer a question nobody asked.
        Neither is `unknown`, which every surface already refuses in its own words.
        """
        return self.stage in (Stage.FINISHED, Stage.CURRENT, Stage.PAUSED, Stage.EMPTY)

    @property
    def sentence(self) -> str:
        """What to print where "nothing is open in Block C" used to be the whole answer."""
        if self.stage is Stage.LIVE:
            return f"{self.named} has {self.open} open"
        if self.stage is Stage.FINISHED:
            return (
                f"{self.named} is finished: nothing open, and the ledger records "
                f"{self.recorded} filed under it"
            )
        if self.stage is Stage.CURRENT:
            # "Caught up" and never "finished" (RK1180): the same two numbers, and the word is
            # the one a reader acts on — a sweep meant to run once per capability runs off it.
            return (
                f"{self.named} is caught up: nothing open, and the ledger records "
                f"{self.recorded} filed under it — a standing category, which fills again"
            )
        if self.stage is Stage.PAUSED:
            return (
                f"{self.named} has nothing open: {self.paused} set aside, which a "
                f"resume brings back"
            )
        if self.stage is Stage.EMPTY:
            # "No task line" and not "nothing has ever been filed": a marker-bearing line
            # the parser rejected sits under the heading and is reported by `audit`, and an
            # absolute claim here would contradict the note printed on the next line.
            return f"{self.named} is empty: the heading is declared and no task line is filed under it"
        return f"no heading declares {self.named}"

    def payload(self) -> dict[str, object]:
        """What became of the block a query was scoped to (RK429).

        The counts ride with the state because they are its evidence: `finished` is a claim about
        the ledger, and a payload asserting it without saying how many entries it read is one a
        caller has to verify with a second command.

        Here since RK1170, with `delivered`: four payloads publish this record, and a builder in
        `rendering.py` was the fifth place the fact was spelled — where one of its keys had
        quietly been written twice.
        """
        return {
            "block": self.label,
            "state": str(self.stage),
            "sentence": self.sentence,
            "open": self.open,
            "recorded": self.recorded,
            "paused": self.paused,
        }


class DepStatus(StrEnum):
    """How a single dep resolved."""

    SHIPPED = "shipped"
    OPEN = "open"
    #: Held in the deferred store (RK92). Recorded, so not unknown; revivable, so not
    #: unresolvable; and not in the roadmap, so not open — the state `retire` has no
    #: door for and `resume` is the way out of.
    DEFERRED = "deferred"
    #: An id of this project that exists in neither file. A lint error (RK8), not a
    #: rendering choice: nothing downstream can tell whether it is done.
    UNKNOWN = "unknown"
    #: Nothing the roadmap now holds open will satisfy it (RK432). **Four** things are that:
    #: an external dep, by construction; a retired task, by decision; a label with nothing
    #: filed under it, because there is no line to ship; and a **dismissed** finding (RK1656),
    #: which is a decision not to file rather than a departure. Widened from "outside the
    #: backlog" when the third joined — a heading with no lines is declared *inside* the
    #: backlog, and what lifts the dependent is a first `add` under the label rather than
    #: a `ship` of anything now open. The fourth is what makes the count worth stating: a
    #: dismissal is recorded, so it is not unknown, and it is not revivable the way a pause
    #: is — what would lift it is the premise breaking, which is a `reopen` and a judgement.
    UNRESOLVABLE = "unresolvable"


class Readiness(StrEnum):
    """Whether a task can be started, and if not, in which of four senses."""

    READY = "ready"
    BLOCKED = "blocked"
    #: Blocked by something that is not an open line, so no `ship` of anything the roadmap
    #: now holds lifts it — what does is a `retire`, an `amend --dep`, a first `add` under a
    #: label declared before its lines (RK432), or a `reopen` where the blocker is a finding
    #: this project ruled out (RK1656). `pick` (RK11) must not offer these as next work.
    OUTSIDE = "blocked-outside"
    #: Blocked on work somebody set aside (RK92). Not offered either — nobody is working
    #: the blocker — but unlike :attr:`OUTSIDE` the block lifts on a `resume`, so what has
    #: to change is a decision and not this line.
    PAUSED = "blocked-paused"
    #: Not startable because it is **done** (RK324) — the ledger's answer, never
    #: :meth:`Backlog.readiness`'s, which is asked only about lines the roadmap still holds.
    #: A fifth state rather than a reading of `ready`: every other value here says work
    #: remains, so a shipped id described with one of them is an invitation to redo it.
    SHIPPED = "shipped"


#: Which :class:`DepStatus` each *settled* :class:`Stage` is (RK432) — the whole of what a
#: block dep resolves to. A table and not four branches, because the resolver had grown its
#: own copy of the walk :meth:`Standing.of` already makes, and a mapping is what a test can
#: check for totality. :attr:`Stage.LIVE` is absent on purpose: it is the one stage whose
#: detail is not the standing's sentence, so :meth:`Backlog._resolve_block` answers it.
#:
#: `empty` and `unknown` share an answer because the question a status settles is whether
#: waiting is over, and under neither label is there work to wait for. Which of the two it
#: is stays on the printed line, :attr:`Standing.sentence` being the detail.
_SATISFIES = {
    Stage.FINISHED: DepStatus.SHIPPED,
    # A dep that shipped is shipped whichever kind of block it sat under (RK1180): the label's
    # kind decides what an *empty* block means and never what a recorded line means.
    Stage.CURRENT: DepStatus.SHIPPED,
    Stage.PAUSED: DepStatus.DEFERRED,
    Stage.EMPTY: DepStatus.UNRESOLVABLE,
    Stage.UNKNOWN: DepStatus.UNRESOLVABLE,
}


@dataclass(frozen=True, slots=True)
class Resolution:
    """One dep, what it names, how it resolved, and a sentence a human can read."""

    dep: Dep
    kind: DepKind
    status: DepStatus
    detail: str

    @property
    def satisfied(self) -> bool:
        return self.status is DepStatus.SHIPPED


@dataclass(frozen=True, slots=True)
class Backlog:
    """The roadmap and the ledger, read once, resolved together.

    Both files are needed for any question about status: the roadmap knows what is
    open and only the ledger knows what shipped. Loading them separately at each
    call site is how two commands come to disagree.
    """

    config: Config
    roadmap: Document
    ledger: Document | None = None
    #: The deferred store (RK96), read for the same reason the ledger is (RK92): a dep
    #: whose target is paused resolves against a file neither of the other two is, and
    #: loading it only where somebody remembered to is how a fifth status comes to mean
    #: "unknown" in every command that forgot.
    store: Document | None = None
    #: The dismissed store (RK1618), read for the store's own reason: it is a file that can
    #: hold a line for an id, so the gate that reports two files claiming one has to be able
    #: to open it — and a carrier loaded only where somebody remembered to is how a
    #: contradiction comes to be reported in three of the four pairs.
    dismissals: Document | None = None

    @classmethod
    def load(cls, config: Config) -> Backlog:
        return cls(
            config=config,
            roadmap=config.document("roadmap"),
            ledger=_present(config, "changelog"),
            store=_present(config, "deferred"),
            dismissals=_present(config, "dismissed"),
        )

    @classmethod
    def during(
        cls,
        config: Config,
        *,
        roadmap: Document,
        ledger: Document | None = None,
        store: Document | None = None,
        dismissals: Document | None = None,
    ) -> Backlog:
        """A backlog mid-write: the documents this transaction creates, the rest from disk.

        A door and not a convenience (RK92). Every caller that resolves against a state not
        yet on disk used to build the dataclass by hand, which meant naming each file it
        cared about — so a file added later was absent in exactly the commands that never
        heard of it, and a deferred dep read as a missing id inside `ship` while reading
        correctly outside it. Named files override; the others are read.
        """
        return cls(
            config=config,
            roadmap=roadmap,
            ledger=ledger if ledger is not None else _present(config, "changelog"),
            store=store if store is not None else _present(config, "deferred"),
            dismissals=(
                dismissals if dismissals is not None else _present(config, "dismissed")
            ),
        )

    # -- lookups -----------------------------------------------------------

    def entry(self, task_id: str) -> Entry | None:
        return self.roadmap.by_id().get(task_id)

    def shipped(self) -> frozenset[str]:
        """Ids the ledger marks ✅ — never merely *present* in it.

        A retired line lives in the same file (RK32), so reading the ledger as a set of
        ids would make "this was abandoned" resolve as "this is done" — a dep satisfied
        by the record of its own cancellation.
        """
        if self.ledger is None:
            return frozenset()
        marker = self.config.schema.shipped_marker
        return frozenset(
            task_id
            for task_id, entry in self.ledger.by_id().items()
            if entry.task.status == marker
        )

    def partial(self, task_id: str) -> str:
        """Which half the ledger says landed, where this id shipped in halves (RK121, RK396).

        Empty for every other id, which is what makes it a *detail* and not a status: a
        partial is an open line whose ledger entry names the delivered part, so the answer
        about whether to start work stays the line's and this only says what already exists.
        """
        if self.ledger is None:
            return ""
        entry = self.ledger.by_id().get(task_id)
        if entry is None or entry.task.status != self.config.schema.shipped_marker:
            return ""
        return entry.task.part or ""

    def deferred(self) -> dict[str, Entry]:
        """Ids the store holds, with the line that says why they were set aside.

        Every line in it, and not the ones carrying ⏸: the store's own status *is* ⏸ and
        the schema refuses any other there (RK96), so filtering by marker would be this
        module re-deciding what the file already guarantees.
        """
        return {} if self.store is None else dict(self.store.by_id())

    def dismissed(self) -> dict[str, Entry]:
        """Ids the dismissed store holds, with the entry that says what was ruled out.

        :meth:`deferred`'s reader one store over and for its reason (RK1656): every line in
        it, because the store's own status *is* 🚫 and the schema refuses any other there — so
        filtering by marker would be this module re-deciding what the file guarantees.
        """
        return {} if self.dismissals is None else dict(self.dismissals.by_id())

    def retired(self) -> dict[str, Entry]:
        """Ids the ledger marks 🗑, with the line that says why they left."""
        if self.ledger is None:
            return {}
        marker = self.config.schema.retired_marker
        return {
            task_id: entry
            for task_id, entry in self.ledger.by_id().items()
            if entry.task.status == marker
        }

    def open_in_block(self, label: str) -> tuple[str, ...]:
        return tuple(e.task.id for e in self.roadmap.block(label))

    def declared_blocks(self) -> frozenset[str]:
        """Every block label a heading declares, across both files.

        The ledger counts: a block whose last task shipped keeps its heading there
        and may have lost the one in the roadmap. This is the only record that a
        block exists at all — nothing registers one — which is why an undeclared
        block and a finished one are otherwise indistinguishable.
        """
        return frozenset(
            heading.label
            for document in (self.roadmap, self.ledger)
            if document is not None
            for heading in document.headings
            if heading.label
        )

    def standing(self, label: str) -> Standing:
        """Which of :class:`Stage`'s four states this label is in (RK429).

        The read every query makes after its own count comes back empty — and the gate's,
        resolving a queue entry that names a block (RK434), which is where the second copy
        of this walk had already drifted: it never opened the store, so a paused block was
        reported as an unstarted one. A method here rather than the same four lines at each
        call site: the files it joins are the three this class holds open.
        """
        return Standing.of(self, label)

    def against(self, task_id: str) -> tuple[str, ...]:
        """Which shipped entries name this id in their own sentences, in ledger order (RK1439).

        Work done **against** a line rather than on it. Observed in a port: one task was the
        answer to `pick` for many sessions running and no session worked it — seven ledger
        entries name that id in their own sentences, all shipped, and the parent still open.
        Every tier is a function of the file, so each session was offered the same line and
        answered it the same way, by filing another child; what the previous ones learned was
        spread over seven sentences nobody reads in order.

        The evidence was already in the files and no verb asked for it, which is why this is a
        **query** and not a field on the model: nothing is written, and a project that never
        files a child never sees a row.

        Here rather than in either reader (RK92's argument): `brief` and `pick` both want it,
        the files it joins are the two this class already holds open, and the same walk at two
        call sites is a walk two commands can come to disagree about.

        Over the **whole entry** and not its first line, because an adopted ledger wraps and a
        citation below the bullet is the same citation. An entry carrying the id as its own is
        `id.two-files` — the gate's to report, and not this read's to hide.
        """
        from roadkeep.ids import id_scanner  # noqa: PLC0415 - RK260, one direction only

        if self.ledger is None:
            return ()
        pattern = id_scanner(self.config.schema)
        return tuple(
            entry.task.id
            for entry in self.ledger.entries
            if any(
                found.group(0) == task_id
                for found in pattern.finditer(
                    "\n".join(self.ledger.lines[entry.index : entry.stop])
                )
            )
        )

    # -- resolving ---------------------------------------------------------

    def resolve_dep(self, dep: Dep) -> Resolution:
        """One dep, resolved by what it names. Four kinds, four resolvers."""
        kind = self.config.schema.classify_dep(dep)
        resolver = {
            DepKind.EXTERNAL: self._resolve_external,
            DepKind.RANGE: self._resolve_range,
            DepKind.BLOCK: self._resolve_block,
            DepKind.TASK: self._resolve_task,
        }[kind]
        return resolver(dep, kind)

    def _resolve_external(self, dep: Dep, kind: DepKind) -> Resolution:
        sibling = self._resolve_sibling(dep, kind)
        if sibling is not None:
            return sibling
        return Resolution(
            dep,
            kind,
            DepStatus.UNRESOLVABLE,
            "outside the backlog: nothing here will ever mark this done",
        )

    def _resolve_sibling(self, dep: Dep, kind: DepKind) -> Resolution | None:
        """A `<name>: <id>` dep on a project `[projects]` declares, answered by its ledger (RK1716).

        `turing: T456` was free text, so `deps`, `pick` and `blocked` called it outside the
        backlog forever, and a person relayed every Turing ship to Dumont's agent by hand —
        while Turing's own changelog held the answer. The sibling is read with this module's
        own resolver, so a shipped, open, deferred or retired id there means here what it
        means there; read-only, and never written.

        **Unknown there is unresolvable here**, never unknown: `deps.unknown` is this project's
        gap to fix, and an id missing from another repository is not a line anybody here can
        add. A sibling that is absent, unconfigured or unreadable is unresolvable with that
        reason, so the dependent is held and says why — never shipped by default.

        None for every external dep that does not name a declared sibling, which keeps the
        free text it always was — **except** one spelled exactly as a sibling dep whose name
        nothing declares (RK1761): that one is still unresolvable, and says which table
        would make it answer instead of reading as a sentence about a vendor.
        """
        found = _SIBLING.match(dep.id)
        if found is None:
            return None
        name = found["name"]
        declared = next((one for one in self.config.projects if one.name == name), None)
        if declared is None:
            undeclared = undeclared_sibling(self.config, dep)
            if undeclared is None:
                return None
            return Resolution(dep, kind, DepStatus.UNRESOLVABLE, undeclared_detail(undeclared))
        other = _sibling(declared)
        if isinstance(other, str):
            return Resolution(dep, kind, DepStatus.UNRESOLVABLE, f"{name}: {other}")
        what = Dep(found["what"].strip())
        if other.config.schema.classify_dep(what) not in (DepKind.TASK, DepKind.RANGE):
            return Resolution(
                dep,
                kind,
                DepStatus.UNRESOLVABLE,
                f"{name}: {what.id!r} is neither an id nor a range of that project",
            )
        answer = other.resolve_dep(what)
        status = (
            DepStatus.UNRESOLVABLE if answer.status is DepStatus.UNKNOWN else answer.status
        )
        return Resolution(dep, kind, status, f"{name}: {answer.detail}")

    def _resolve_range(self, dep: Dep, kind: DepKind) -> Resolution:
        still_open = self._open_in_range(dep)
        if still_open:
            return Resolution(dep, kind, DepStatus.OPEN, _open_detail(still_open))
        # A range with no open members is satisfied, not unknown: ids are
        # non-contiguous by design, so "nothing open in T451–T457" is the answer.
        return Resolution(dep, kind, DepStatus.SHIPPED, "nothing open in the range")

    def _resolve_block(self, dep: Dep, kind: DepKind) -> Resolution:
        """What the label's own :class:`Stage` says, in this module's other vocabulary.

        This asked two questions of its own — is there a heading, is anything open — which
        is :meth:`Standing.of`'s walk with two of its settled answers missing, and the
        missing pair were the interesting ones (RK432). A heading `block add` wrote before
        a single line was filed under it resolved as `shipped`, so `pick` offered the
        dependent, `brief` printed a checkmark beside a blocker that did not exist yet, and
        the annotation cached that checkmark into the file — RK28's failure one level up
        from the id it was written about.

        `paused` is :attr:`DepStatus.DEFERRED` for RK92's three clauses, each of which
        holds of a label with nothing open and a line in the store: recorded, so not
        unknown; revivable, so not unresolvable; not in the roadmap, so not open. It
        outranks the ledger in :meth:`Standing.of`, so a block that shipped nine lines and
        set the tenth aside resolves deferred and not shipped — the pause is the fact a
        dependent's own line cannot show.

        `live` is the one stage :data:`_SATISFIES` does not carry, because its detail is
        not the standing's: the sentence is a header and names no ids, and the ids are the
        actionable half of an open dep. That is the one deliberate second read of the block
        — :class:`Standing` counted those lines and kept only the count.
        """
        label = self.config.schema.block_of_dep(dep)
        standing = self.standing(label)
        if standing.stage is Stage.LIVE:
            return Resolution(
                dep,
                kind,
                DepStatus.OPEN,
                f"{standing.named}: {_open_detail(self.open_in_block(label))}",
            )
        return Resolution(dep, kind, _SATISFIES[standing.stage], standing.sentence)

    def _resolve_task(self, dep: Dep, kind: DepKind) -> Resolution:
        # A **partial** is read before the ledger (RK396). `ship --part` writes an entry and
        # deliberately leaves the line open at ⏳, so membership stopped meaning the work is
        # finished — and the dependent was annotated ✅ by the half that landed rather than by
        # the half it waits on, which is the one thing this annotation exists to prevent.
        #
        # Narrowed to the qualifier the entry carries, and not to "open line wins", because
        # an id in both files with *no* qualifier is a ship that crashed between its writes:
        # there the intended end state is shipped, `deps.stale` on the dependents is part of
        # what makes that middle state loud (RK118), and reading it as open would quietly
        # complete the transaction's story in the one file that had not been written yet.
        landed = self.partial(dep.id)
        open_line = self.entry(dep.id)
        if landed and open_line is not None:
            where = f" in Block {open_line.task.block}" if open_line.task.block else ""
            return Resolution(
                dep, kind, DepStatus.OPEN, f"open{where}, the {landed} in the changelog"
            )
        if dep.id in self.shipped():
            return Resolution(dep, kind, DepStatus.SHIPPED, "in the changelog")
        gone = self.retired().get(dep.id)
        if gone is not None:
            # Unresolvable and not unknown: the record exists and says the work will not
            # happen, so waiting is over in the one direction that never satisfies. What
            # has to change is this line, and the retired line's own sentence says how.
            return Resolution(
                dep, kind, DepStatus.UNRESOLVABLE, f"retired — {_clip(gone.task.why)}"
            )
        found = self.entry(dep.id)
        if found is not None:
            detail = f"open in Block {found.task.block}" if found.task.block else "open"
            return Resolution(dep, kind, DepStatus.OPEN, detail)
        paused = self.deferred().get(dep.id)
        if paused is not None:
            # Checked after the roadmap and before "unknown" (RK92): the store is the one
            # place a recorded id can be that is neither open nor terminal, and reporting
            # it as a gap in the files would send the reader looking for a typo.
            return Resolution(
                dep, kind, DepStatus.DEFERRED, f"set aside — {_clip(paused.task.why)}"
            )
        ruled_out = self.dismissed().get(dep.id)
        if ruled_out is not None:
            # **Unresolvable and not deferred** (RK1656), which is the seventh role arriving
            # where RK92's fifth status did not fit. A pause is revivable — `resume` is the
            # door and the line comes back with its own design — and a dismissal is a finding
            # this project decided not to file, so nothing on the roadmap's own path satisfies
            # a dep on one. That is `retired`'s answer two lines up, and the sentence carries
            # what a retirement's cannot: the **premise**, which is the claim whose breaking
            # is what a `reopen` needs, so the dependent's reader is told what would change.
            return Resolution(
                dep,
                kind,
                DepStatus.UNRESOLVABLE,
                f"ruled out — {_clip(ruled_out.task.why)}",
            )
        return Resolution(
            dep, kind, DepStatus.UNKNOWN, "in neither the roadmap nor the changelog"
        )

    def expand(self, dep: Dep) -> tuple[str, ...]:
        """The open tasks a collective dep names, in file order; empty for the other kinds.

        `Block P` is one token and resolved to forty-eight open tasks in Shio; `T451–T457`
        is one token and names seven. Public and here rather than inside the graph because
        two callers need the same answer: the traversal, which would otherwise walk into a
        dep it treats as opaque, and the gate, which says out loud what the abbreviation
        costs whoever counts deps to judge how blocked a line is (RK35).
        """
        schema = self.config.schema
        kind = schema.classify_dep(dep)
        if kind is DepKind.BLOCK:
            label = schema.block_of_dep(dep)
            return self.open_in_block(label) if label else ()
        return self._open_in_range(dep) if kind is DepKind.RANGE else ()

    def _open_in_range(self, dep: Dep) -> tuple[str, ...]:
        """The still-open ids a range dep names — bounded by its numbers *and* its track.

        One implementation, because `resolve_dep` and `open_for` used to hold two and a
        range that counted one family in one of them would have been a dep whose detail
        line disagreed with its status.
        """
        schema = self.config.schema
        bounds = schema.range_of_dep(dep)
        family = schema.family_of_dep(dep)
        if bounds is None or family is None:
            return ()
        first, last = bounds
        return tuple(
            entry.task.id
            for entry in self.roadmap.entries
            # `number_of` against the *one* family, not all of them: `C14–C20` counts in
            # cursarei's product track and must not be satisfied by `V15` shipping.
            if (number := number_of(entry.task.id, schema, family)) is not None
            and first <= number <= last
        )

    def resolve(self, task: Task) -> tuple[Resolution, ...]:
        return tuple(self.resolve_dep(dep) for dep in task.deps)

    def readiness(self, task: Task) -> Readiness:
        """Ready, or blocked in one of the three senses that differ (RK28, RK92).

        Ordered by how permanent the answer is, so a line with two kinds of blocker
        reports the one nothing on this backlog's own path resolves: unresolvable outranks
        paused, because no line the roadmap now holds satisfies it while a paused one
        resumes; and paused outranks blocked, because an open blocker is somebody's next
        task while a deferred one is a decision nobody has revisited.
        """
        resolutions = self.resolve(task)
        if any(r.status is DepStatus.UNRESOLVABLE for r in resolutions):
            return Readiness.OUTSIDE
        if all(r.satisfied for r in resolutions):
            return Readiness.READY
        if any(r.status is DepStatus.DEFERRED for r in resolutions):
            return Readiness.PAUSED
        return Readiness.BLOCKED


def number_of(task_id: str, schema: Schema, family: str | None = None) -> int | None:
    """The numeric part of an id of this project, or None if it is not one.

    Public because a range dep is bounded by numbers: `C14–C20` asks which open lines fall
    between two of them, and that is a question about the number alone.

    Takes the :class:`~roadkeep.kernel.schema.Schema` and not `prefixes` plus a flag (RK109). The
    shape is one declaration — the families (RK74), the width and the sub-letter (RK106) —
    and a signature that let a caller pass two thirds of it is how the ordering came to
    read a `D1` its own gate refuses. ``family`` narrows the answer to one track, because
    `C14–C20` counts in cursarei's product track and must not be satisfied by `V15`.
    """
    parsed = schema.parse_id(task_id)
    if parsed is None or (family is not None and parsed.family != family):
        return None
    return parsed.number


def id_order(task_id: str, schema: Schema) -> tuple[int, int, str, str]:
    """How ids sort — the one answer `pick`, `lint` and `--fix` all order by (RK109).

    "Lowest id" is a numeric comparison, and three call sites each wrote it as
    ``number_of(...) or 0``, which put anything unreadable *first*: the split task a
    project deliberately numbered after `T24` would have been offered ahead of `T1`. Here
    an id this project cannot read sorts **last**, by its own text, because a string the
    gate refuses is not a claim on the front of the queue — and `T24b` sorts directly after
    `T24`, the sub-letter being the tie-break it was written to be.
    """
    parsed = schema.parse_id(task_id)
    if parsed is None:
        return (1, 0, "", task_id)
    return (0, parsed.number, parsed.sub, task_id)


def _present(config: Config, role: str) -> Document | None:
    """One optional governed file, or None where it is undeclared or not written yet.

    A declared file that is not on disk yet is absent, not empty — `init` (RK18) creates
    it, and refusing every question until then would be an obstacle.
    """
    if not config.on_disk(role):
        return None
    return config.document(role)


#: `<name>: <what>` — a dep naming a sibling project's work (RK1716). The name is the shape
#: `[projects]` accepts, so a free-text dep whose words happen to end in a colon matches only
#: where that word is a sibling somebody declared.
_SIBLING = re.compile(r"^(?P<name>[A-Za-z0-9][A-Za-z0-9_.\-]*):\s*(?P<what>\S.*)$")

#: What follows the colon where `<name>: <what>` is a sibling dep and not a sentence (RK1761):
#: one id, or a range of them, in the uppercase family every prefix is (`_PREFIX_RE`). Narrower
#: than :data:`_SIBLING`, which matches any `word: text` — so `vendor: waits on the API` and
#: `node: v20` stay the free text they were, and only `turing: T1479` is asked about a table.
_SIBLING_ID = re.compile(
    r"^[A-Z][A-Z0-9]{0,7}?[0-9]+[a-z]?(?:\s*[-–—]\s*[A-Z]{0,8}[0-9]+[a-z]?)?$"
)


def undeclared_sibling(config: Config, dep: Dep) -> str | None:
    """The sibling name a dep spells and `[projects]` does not declare, else None (RK1761).

    Measured in an adopting site: `turing: T1479` with no `[projects]` answered *outside the
    backlog* for as long as the session ran, `lint` was clean, and the dep was dropped by hand
    in the belief that the product had not shipped it — which it had. The spelling was right
    and the table was missing, and nothing said which.
    """
    found = _SIBLING.match(dep.id)
    if found is None or not _SIBLING_ID.match(found["what"].strip()):
        return None
    name = found["name"]
    if any(one.name == name for one in config.projects):
        return None
    return name


def undeclared_detail(name: str) -> str:
    """The one sentence every reader prints for an undeclared sibling (RK1761)."""
    return (
        f"{name} is not a project [projects] declares — "
        f'[projects.{name}] path = "…" or git = "…" makes this dep answer'
    )

#: Each sibling's backlog, keyed by the directory it was read from and held while none of the
#: files it was read from changed: a `pick` resolving fifty lines that wait on one sibling
#: reads it once.
_SIBLINGS: dict[Path, tuple[tuple[tuple[str, int], ...], Backlog]] = {}

#: Each remote fetched in this process, and what the fetch answered: the directory its files
#: were written to, or why there is none. Once per process (RK1716), so a remote that times
#: out costs one timeout and not one per dependent.
_FETCHED: dict[tuple[str, str], Path | str] = {}

#: How long one git call may take before the remote is answered as unreachable (RK1716).
FETCH_TIMEOUT = 20.0

#: Whether this process may reach a remote. `lint` turns it off (RK1716): a gate must not
#: depend on the network, and no finding is about an external dep's answer anyway.
_OFFLINE: list[bool] = [False]


class offline:  # noqa: N801 - read as a phrase: `with offline():`
    """No sibling is fetched inside this block; one known only by its remote is unresolvable."""

    def __enter__(self) -> None:
        self._was = _OFFLINE[0]
        _OFFLINE[0] = True

    def __exit__(self, *_: object) -> None:
        _OFFLINE[0] = self._was


def _sibling(declared: Sibling) -> Backlog | str:
    """The sibling's backlog, or the reason there is none — read-only (RK1716).

    A ``path`` that is a directory wins, being fast and offline. Otherwise ``git`` is fetched
    shallow into the cache, which is the one place this ever writes outside the repository.
    """
    if declared.path is not None and declared.path.is_dir():
        return _read(declared.path)
    # This machine's checkout of a name the project declares (RK1762), from the user-level
    # file — after the committed path, which is the project's own statement, and before the
    # remote, which is the network.
    local = located()[0].get(declared.name)
    if local is not None and local.is_dir():
        return _read(local)
    if declared.git is None:
        return f"no checkout at {declared.path}"
    if _OFFLINE[0]:
        # What an earlier fetch left is still an answer, and reading it costs no network
        # (RK1724): a session start reads it, and a fresh machine says why it cannot.
        cached = _cache_dir(declared.git, declared.ref or "") / "tree"
        if (cached / "roadkeep.toml").is_file():
            return _read(cached)
        return f"not fetched from {declared.git}: this read never reaches the network"
    fetched = _fetch(declared.git, declared.ref or "")
    return _read(fetched) if isinstance(fetched, Path) else fetched


def user_projects() -> Path:
    """The user-level file that locates siblings on this machine (RK1762)."""
    return Path.home() / ".roadkeep" / "projects.toml"


def located() -> tuple[dict[str, Path], str]:
    """Each name the user-level file gives a checkout for, and why it gave none if unreadable.

    **It only locates** (RK1762). A committed `roadkeep.toml` declares which siblings exist —
    so `lint` and every dep answer the same in CI as on the author's machine — and this file
    says where one of them is checked out here, which is the one fact that is the machine's
    and not the project's. A name the project does not declare is never read from here.

    Same keys as `[projects]`, and only `path` is taken; relative paths are the home
    directory's. Read per call: a file that changes mid-session is a checkout moved.
    """
    import tomllib  # noqa: PLC0415 - one caller

    try:
        # `Path.home()` raises where no home is set — a CI step run under `env -i` — and that
        # machine has no user file either (provenance's own reading of the same call).
        found = user_projects()
    except RuntimeError:
        return {}, ""
    try:
        if not found.is_file():
            return {}, ""
        table = tomllib.loads(found.read_text(encoding="utf-8")).get("projects", {})
    except (OSError, ValueError) as broken:
        return {}, f"{found} could not be read ({str(broken).splitlines()[0]})"
    return _checkouts(table), ""


def _checkouts(table: object) -> dict[str, Path]:
    """The `path` each name in a `[projects]`-shaped table gives, home-relative where relative."""
    out: dict[str, Path] = {}
    if not isinstance(table, dict):
        return out
    for name, value in table.items():
        raw = value.get("path") if isinstance(value, dict) else value
        if isinstance(raw, str) and raw.strip():
            path = Path(raw).expanduser()
            out[name] = path if path.is_absolute() else Path.home() / path
    return out


def _read(root: Path) -> Backlog | str:
    """The backlog that directory itself declares, never one found by walking up: a sibling
    checked out inside this repository would otherwise be answered by this project's ledger."""
    found = declares(root)
    if found is None:
        return f"{root} holds no roadkeep.toml"
    try:
        config = Config.load(found)
        sources = [found] + [config.path(role) for role in _READ_ROLES if config.on_disk(role)]
        signature = tuple((str(path), path.stat().st_mtime_ns) for path in sources)
        cached = _SIBLINGS.get(root)
        if cached is not None and cached[0] == signature:
            return cached[1]
        backlog = Backlog.load(config)
    except (OSError, ValueError) as refused:
        # A refused config, an unreadable file, a ledger that does not round-trip: the dep
        # cannot be answered, and saying why is the whole of what this can do about it.
        return f"its backlog could not be read ({str(refused).splitlines()[0]})"
    _SIBLINGS[root] = (signature, backlog)
    return backlog


def unblocked_elsewhere(config: Config, shipped: str) -> tuple[str, ...]:
    """Each sibling's open line that this ship just satisfied, as `<sibling>: <id>` (RK1724).

    Read and never written: each project stays the only writer of its own files, so what a ship
    here can do for Dumont is say so — Dumont's own `pick` finds the unblock either way. From
    checkouts only, never a fetch: this runs at the end of a write, and a network call there is
    a wait every other writer would pay. A sibling names this project by declaring it in its own
    `[projects]` at this checkout's path, which is the only name its deps can spell.
    """
    found: list[str] = []
    with offline():
        for declared in config.projects:
            other = _sibling(declared)
            if isinstance(other, str):
                continue
            names = {
                one.name
                for one in other.config.projects
                if one.path is not None and one.path == config.root
            }
            if not names:
                continue
            for entry in other.roadmap.entries:
                for dep in entry.task.deps:
                    spelled = _SIBLING.match(dep.id)
                    if spelled is None or spelled["name"] not in names:
                        continue
                    if not _covers(config, spelled["what"].strip(), shipped):
                        continue
                    if other.resolve_dep(dep).status is DepStatus.SHIPPED:
                        found.append(f"{declared.name}: {entry.task.id}")
                        break
    return tuple(found)


def _covers(config: Config, what: str, shipped: str) -> bool:
    """Whether a sibling's dep text names this id: the id itself, or a range holding it."""
    if what == shipped:
        return True
    schema = config.schema
    named = Dep(what)
    bounds = schema.range_of_dep(named)
    family = schema.family_of_dep(named)
    if bounds is None or family is None:
        return False
    number = number_of(shipped, schema, family)
    return number is not None and bounds[0] <= number <= bounds[1]


#: The roles a dep's answer is read from: open, shipped, set aside, ruled out.
_READ_ROLES = ("roadmap", "changelog", "deferred", "dismissed")


def cache_root() -> Path:
    """Where fetched siblings are kept: `$XDG_CACHE_HOME`, else the platform's user cache."""
    import os  # noqa: PLC0415 - only a fetch needs the environment

    base = os.environ.get("XDG_CACHE_HOME") or os.environ.get("LOCALAPPDATA")
    return (Path(base) if base else Path.home() / ".cache") / "roadkeep" / "siblings"


def _cache_dir(remote: str, ref: str) -> Path:
    """The one directory a remote at a ref is cached under, for the fetch and the offline read."""
    import hashlib  # noqa: PLC0415 - only a sibling known by its remote needs it

    return cache_root() / hashlib.sha256(f"{remote}\n{ref}".encode()).hexdigest()[:16]


def ready_next_door(config: Config) -> tuple[str, ...]:
    """Each ready line here that waited on a sibling's work which has now shipped (RK1724).

    For the session start, so an agent that begins on something else still hears it: offline,
    from a checkout or what a fetch already cached, because this runs on every start and a
    network call there is a wait before the session can begin.
    """
    if not config.projects:
        return ()
    found: list[str] = []
    with offline():
        backlog = Backlog.load(config)
        for entry in backlog.roadmap.entries:
            if backlog.readiness(entry.task) is not Readiness.READY:
                continue
            for dep in entry.task.deps:
                resolution = backlog.resolve_dep(dep)
                if (
                    resolution.kind is DepKind.EXTERNAL
                    and resolution.status is DepStatus.SHIPPED
                ):
                    found.append(f"{entry.task.id} ({dep.id})")
                    break
    return tuple(found)


def _fetch(remote: str, ref: str) -> Path | str:
    """The sibling's config and governed files at ``ref``, written into the cache (RK1716).

    Git is the transport and not a host API, so any git host answers, a private one through
    git's own credentials. A shallow, blob-less fetch of one revision, then only the files a
    dep is answered from are read out of it — the config first, which names the rest. What a
    remote answers for is what was pushed, never a ship sitting uncommitted on somebody's disk.
    """
    key = (remote, ref)
    if key in _FETCHED:
        return _FETCHED[key]
    import subprocess  # noqa: PLC0415 - a fetch's own

    where = _cache_dir(remote, ref)
    store = where / "git"

    def git(*argv: str) -> bytes:
        return subprocess.run(
            ["git", "-C", str(store), *argv],
            check=True,
            capture_output=True,
            timeout=FETCH_TIMEOUT,
            stdin=subprocess.DEVNULL,
            env={**_environ(), "GIT_TERMINAL_PROMPT": "0"},
        ).stdout

    try:
        store.mkdir(parents=True, exist_ok=True)
        if not (store / "HEAD").exists():
            git("init", "--bare", "--quiet")
        git("fetch", "--quiet", "--depth", "1", "--filter=blob:none", remote, ref or "HEAD")
        tree = where / "tree"
        files = {"roadkeep.toml": git("show", "FETCH_HEAD:roadkeep.toml")}
        (tree).mkdir(parents=True, exist_ok=True)
        (tree / "roadkeep.toml").write_bytes(files["roadkeep.toml"])
        config = Config.load(tree / "roadkeep.toml")
        for role in _READ_ROLES:
            if not config.has(role):
                continue
            relative = config.relative(config.path(role))
            try:
                body = git("show", f"FETCH_HEAD:{relative}")
            except subprocess.CalledProcessError:
                continue  # declared and not committed there: absent, which is not empty
            target = tree / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(body)
        answer: Path | str = tree
    except subprocess.TimeoutExpired:
        answer = f"{remote} did not answer within {FETCH_TIMEOUT:g}s"
    except subprocess.CalledProcessError as failed:
        said = (failed.stderr or b"").decode("utf-8", "replace").strip().splitlines()
        answer = f"fetching {remote} failed ({said[-1] if said else 'git exited ' + str(failed.returncode)})"
    except (OSError, ValueError) as refused:
        answer = f"fetching {remote} failed ({str(refused).splitlines()[0]})"
    _FETCHED[key] = answer
    return answer


def _environ() -> dict[str, str]:
    import os  # noqa: PLC0415

    return dict(os.environ)


def _clip(sentence: str, limit: int = 90) -> str:
    """One line of detail. The whole sentence is one `show <id>` away."""
    return sentence if len(sentence) <= limit else sentence[: limit - 1].rstrip() + "…"


def _open_detail(still_open: tuple[str, ...]) -> str:
    """`n open: a, b, c …` — bounded, because a detail line nobody reads is noise."""
    shown = ", ".join(still_open[:4])
    return f"{len(still_open)} open: {shown}" + (" …" if len(still_open) > 4 else "")
