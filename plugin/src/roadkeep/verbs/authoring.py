"""The verbs whose subject is one line of the roadmap (RK494).

`add`, `status`, `amend`, `restate`, `renumber` and `next-id`, plus the two doors that are
not terminal — `defer` parks a line in the store with its id, its deps and its section, and
`resume` is the return direction the ledger has none of.

Each is a thin call into :mod:`roadkeep.authoring`, :mod:`roadkeep.renumbering` or
:mod:`roadkeep.deferring`. What lives here is the argument reading, the refusal and the
answer — never a rule, which would then be enforced on one surface and not on the other.

**And no longer the answer either** (RK1170): every write renders both registers off its own
record, so each door is the call, the save and a choice of reading. `next-id` renders three, the
id being stdout a shell captures and the promise a sentence that must not reach it.
"""

from __future__ import annotations

import argparse
import sys

from roadkeep.authoring import add, amend, filer, hand_over, move, restate, set_status
from roadkeep.capturing import stamp
from roadkeep.config import Config
from roadkeep.deferring import defer, resume
from roadkeep.dismissing import dismiss, reopen
from roadkeep.ids import derivation
from roadkeep.renumbering import renumber
from roadkeep.verbs.reading import _body_reader, _one_body, _piped
from roadkeep.serving import Prose
from roadkeep.verbs.declaring import (
    _BODY_FILE,
    _JSON_HELP,
    _PIPE,
    _marker_flag,
    _reason_flag,
    answers,
    withheld,
)
from roadkeep.rendering import Result, answered
from roadkeep.verbs.refusing import EXIT_USAGE, REFUSALS, _refused



def _next_id(config: Config, args: argparse.Namespace) -> Result | int:
    try:
        derived = derivation(config, args.family)
    except ValueError as error:
        return _refused(error)
    family = args.family or config.schema.prefix
    # Three streams and not two (RK1170): the id is stdout because this command exists to be
    # captured in a shell, and the promise is stderr because a second line in that capture is
    # a broken id — so the branch is which reading, never whether to add a sentence.
    return Result(
        derived.payload(config, family),
        derived.stated(),
        noted="\n".join(derived.notice()),
    )


def _add(config: Config, args: argparse.Namespace) -> Result | int:
    # The pipe clash is `dispatch`'s, asked over what this verb's parser declares (RK1176) —
    # this had the only copy of it, which is how `ship` sent two arguments to one stream with
    # the refusal sitting one module away. What is left here is the other question: a body given
    # twice, as a string and as a path, which no declaration can answer.
    clash = _one_body("--section-body", args.section_body, args.section_body_file)
    if clash is not None:
        print(f"roadkeep: {clash}", file=sys.stderr)
        return EXIT_USAGE
    try:
        # The reader is handed over unread (RK381), so the paragraph is fetched below every
        # refusal the *line* raises — an id already spent, a `why` three words over, a block
        # nothing declares — and a pipe does not rewind. Inside the try for the reason
        # `section add` reads there: prose that is not UTF-8 raises UnicodeDecodeError, which
        # is a ValueError, and is refused with the code every other bad input gets. Gated on
        # the title, because an `add` with no rationale must never block on a pipe.
        section = None
        if args.section is not None:
            section = (
                args.section,
                _body_reader(args.section_body, args.section_body_file),
            )
        insertion = add(
            config,
            block=args.block,
            symptom=_piped(args.symptom),
            why=_piped(args.why),
            status=args.status,
            deps=args.deps,
            requires=args.requires,
            ref=args.ref,
            task_id=args.task_id,
            family=args.family,
            section=section,
            filed=filer(config),
        )
    except REFUSALS as error:
        return _refused(error)  # a SchemaError arrives here as the ValueError it is

    # After the line is placed and the files are saved, and never a condition of either
    # (RK1141): the capture is evidence in an ignored directory, so a stamp that cannot be
    # written costs the link and not the task — `claiming.follow`'s rule for the same reason.
    # The third copy of the argument RK1396 was about, resolved the same way: this one is the
    # path the *capture offer* printed, so a project-relative address read from the process's
    # directory left the line filed and the row it was meant to clear still open — the one
    # failure this stamp is not allowed to have, being the half that costs nothing to get right.
    stamped = (
        stamp(config.locate(args.capture), insertion.entry.task.id) if args.capture else False
    )
    # `addition`/`added` and not `payload`/`stated`: this record spells its two registers with
    # its own names, which is a carry RK1614 lists and not a reason to keep the branch.
    return Result(
        insertion.addition(config, args.capture, stamped),
        insertion.added(config, args.capture, stamped),
    )


def _status(config: Config, args: argparse.Namespace) -> Result | int:
    """Write one task's marker, and say what that did to the claim on its line (RK7, RK158).

    Both registers come off the record (RK1170), the no-op reading included: a marker that did
    not move still followed its claim, so the branch belongs with the answer and not in a door.
    Returned rather than printed since RK1617 — which register the caller wanted was never this
    handler's question, and it was answering it in two lines ninety-five verbs spelled.

    `Result | int` and not `Result`, because a refusal is a code that has already written: it
    goes to stderr with its payload beside it (RK1584), which is a second stream this type does
    not carry and a change nothing here needs.
    """
    try:
        change = set_status(config, args.id, args.marker)
    except REFUSALS as error:
        return _refused(error)

    return answered(change, config=config)


def _amend(config: Config, args: argparse.Namespace) -> Result | int:
    """Correct one open line's why, deps or pointer, keeping its symptom and its id (RK65).

    Both registers come off the record (RK1170), exactly as `restate`'s do: this door composes
    neither, and since RK1617 it does not choose between them either.
    """
    # `--requires` counts (RK1311). The flag is in the parser, documented in the help two lines
    # above this message, and works — and the guard that decides whether anything was asked for
    # did not know it. So the only way to attach a requirement to a line that already exists
    # was to pass a field that is not changing: measured in pportal over five lines, where one
    # of them meant re-sending a `why` that then failed the line limit, because the annotation
    # had made the line longer. Two round trips for a field the verb has.
    if (
        args.why is None
        and args.deps is None
        and not args.add_deps
        and not args.drop_deps
        and args.ref is None
        and not args.requires
        and not args.drop_requires
        and not args.reviewed
    ):
        # Named only where the project declares a vocabulary (L6): a flag offered here and
        # refused by `requires.unknown` one call later is the detour RK16 keeps out of a
        # remedy, and a project that declared none has no requirement to attach.
        fields = "--why, --dep, --add-dep, --drop-dep or --ref"
        if config.schema.requirements:
            fields = "--why, --dep, --add-dep, --drop-dep, --requires, --drop-requires or --ref"
        print(f"roadkeep: nothing to amend: pass {fields}", file=sys.stderr)
        return EXIT_USAGE
    try:
        amended = amend(
            config,
            args.id,
            why=_piped(args.why),
            deps=args.deps,
            add_deps=args.add_deps,
            drop_deps=args.drop_deps,
            requires=args.requires,
            drop_requires=args.drop_requires,
            ref=args.ref,
            lines=args.lines,
            reviewed=args.reviewed,
        )
    except REFUSALS as error:
        return _refused(error)

    return answered(amended, config=config)


def _restate(config: Config, args: argparse.Namespace) -> Result | int:
    """Correct one open line's symptom, keeping its id, its deps and its section (RK178).

    Both registers come off the record (RK1170): a write verb's answer is what the transaction
    produced, and since RK1617 this door does not read one of them out.
    """
    try:
        restated = restate(
            config, args.id, args.symptom, lines=args.lines, typo=args.typo
        )
    except REFUSALS as error:
        return _refused(error)

    return answered(restated, config=config)


def _move(config: Config, args: argparse.Namespace) -> Result | int:
    """Re-file one open line under another block (RK1760), writing nothing where it is already
    there — an unchanged file with a moved mtime reads as an edit to every hook watching it."""
    if args.to is None and (args.reason is not None or args.check):
        print("roadkeep: --reason and --check go with --to: a move between blocks writes "
              "no ledger line and has nothing to rehearse", file=sys.stderr)
        return EXIT_USAGE
    if args.to is not None:
        # Into a sibling project (RK1751): added there, retired here against it.
        if args.reason is None:
            print("roadkeep: --to needs --reason: the line leaves this roadmap, and the "
                  "ledger line that records it carries your sentence", file=sys.stderr)
            return EXIT_USAGE
        try:
            handed, wrote = hand_over(
                config, args.id, to=args.to, reason=args.reason, block=args.block,
                check=args.check,
            )
        except REFUSALS as error:
            return _refused(error)
        return answered(handed, config=config, wrote=wrote)
    if args.block is None:
        print("roadkeep: move needs --block, or --to for another project", file=sys.stderr)
        return EXIT_USAGE
    try:
        moved = move(config, args.id, block=args.block)
        wrote = moved.save() if moved.moved else ()
    except REFUSALS as error:
        return _refused(error)

    return answered(moved, config=config, wrote=wrote)


def _renumber(config: Config, args: argparse.Namespace) -> Result | int:
    """Move one line to a free id, with its section, its subsections and its claim (RK74).

    Both registers come off the record (RK1170); `wrote` is passed because saving is this
    door's step, so the paths are a fact about the call and not about the transaction — which
    is the `written` shape RK1614 declared, and what picks the branch in `answered`.
    """
    try:
        moved = renumber(config, args.id, args.to, past=tuple(args.past or ()))
        wrote = moved.save()
    except REFUSALS as error:
        return _refused(error)

    return answered(moved, config=config, wrote=wrote)


def _defer(config: Config, args: argparse.Namespace) -> Result | int:
    """Set one open line aside in the store, keeping its design where it is (RK229, RK327).

    Both registers come off the record (RK1170); `wrote` is passed because saving is this
    door's step, so the paths are a fact about the call and not about the transaction.
    """
    try:
        pause = defer(config, args.id, reason=_piped(args.reason))
        wrote = pause.save()
    except REFUSALS as error:
        return _refused(error)

    return answered(pause, config=config, wrote=wrote)


def _resume(config: Config, args: argparse.Namespace) -> Result | int:
    try:
        resumption = resume(config, args.id, marker=args.marker)
        wrote = resumption.save()
    except REFUSALS as error:
        return _refused(error)

    return answered(resumption, config=config, wrote=wrote)


def _dismiss(config: Config, args: argparse.Namespace) -> Result | int:
    """File one finding that was traced and deliberately not filed (RK1618).

    The reason reads the pipe and the premise does not, which is `add`'s split: the reason is
    the sentence a shell rewrites, and the premise is a claim short enough to type — one pipe
    per command being the rule `dispatch` holds every verb to.
    """
    try:
        filed = dismiss(
            config,
            block=args.block,
            symptom=args.symptom,
            reason=_piped(args.reason),
            premise=args.premise,
            task_id=args.task_id,
            family=args.family,
        )
        wrote = filed.save()
    except REFUSALS as error:
        return _refused(error)

    return answered(filed, config=config, wrote=wrote)


def _reopen(config: Config, args: argparse.Namespace) -> Result | int:
    # `_add`'s clash and its reason (RK1655): two ways to hand over one paragraph is two
    # answers, and the refusal names the flags as the caller typed them.
    clash = _one_body("--section-body", args.section_body, args.section_body_file)
    if clash is not None:
        print(f"roadkeep: {clash}", file=sys.stderr)
        return EXIT_USAGE
    try:
        section = None
        if args.section is not None:
            section = (
                args.section,
                _body_reader(args.section_body, args.section_body_file),
            )
        filed = reopen(
            config, args.id, marker=args.marker, ref=args.ref, section=section
        )
        wrote = filed.save()
    except REFUSALS as error:
        return _refused(error)

    return answered(filed, config=config, wrote=wrote)


def declare_lines(subcommands: argparse._SubParsersAction) -> None:
    """This module's verbs, declared where their handlers are (RK1171).

    `build_parser` called forty-nine blocks like these in a row; what it calls now is an index
    over the modules that own them. The move is what RK1169 and RK1170 bought: the flags a verb
    declares, the reasons it withholds and the record it answers with are one file's, so a
    change to any of them is one file's too.

    The order inside is `build_parser`'s own, which is where these blocks sat.
    """
    next_id_parser = subcommands.add_parser(
        "next-id",
        help="the next unused task id, one past the highest anywhere",
        description=(
            "Print the next id. Never the first unused number: a retired id is never "
            "reused, so filling its hole would make two tasks share it in the history."
        ),
    )
    next_id_parser.add_argument(
        "--prefix",
        dest="family",
        help=(
            "count in this track (default: the first declared) — two tracks sharing a "
            "counter are two tracks that renumber each other"
        ),
    )
    next_id_parser.add_argument(
        "--json",
        action="store_true",
        help="include where the highest id was found, so the answer can be audited",
    )
    # `reads_only` is what keeps a command out of the write lock (RK117), declared here
    # beside `tolerates_config_error` because both are claims about the command rather than
    # about its arguments. Absent means locked, so a new command is serialised until someone
    # says it only reads — and `next-id` only reads: the race is not in the scan, it is in
    # the span between this answer and the `add` that spends it.
    next_id_parser.set_defaults(handler=_next_id, reads_only=True)

    add_parser = subcommands.add_parser(
        "add",
        help="insert a task line under its block, refusing the fields at input",
        description=(
            "Compose, validate and insert one task line. Nothing is written unless "
            "every field passes: a limit reported after the prose exists is a limit "
            "discovered too late to save the tokens it was meant to save. With "
            "--section the rationale the line points at is written in the same "
            "transaction; without it, the follow-up the pointer needs is named."
        ),
    )
    add_parser.add_argument("--block", required=True, help="the block label, e.g. B")
    add_parser.add_argument(
        "--symptom",
        required=True,
        help="what does not work — a phrase, never a fix" + _PIPE,
    )
    add_parser.add_argument(
        "--why", required=True, help="one sentence, ending in a stop" + _PIPE
    )
    add_parser.add_argument(
        "--dep",
        action="append",
        default=[],
        dest="deps",
        metavar="DEP",
        help="a dep, repeatable: an id, 'Block X', a range, or work outside the backlog",
    )
    add_parser.add_argument(
        "--requires",
        action="append",
        default=[],
        dest="requires",
        metavar="REQUIREMENT",
        help=(
            "what must be present to finish this, repeatable and declared in "
            "`[requirements]`: not a dep — `pick` offers it only to a caller that has one"
        ),
    )
    _marker_flag(
        add_parser,
        "the status marker (default: the first marker roadkeep.toml declares)",
    )
    add_parser.add_argument(
        "--id",
        dest="task_id",
        help="the id (default: derived, one past the highest anywhere)",
    )
    add_parser.add_argument(
        "--prefix",
        dest="family",
        help=(
            "which track the derived id counts in (default: the first declared); only "
            "a backlog that numbers by track has a second one to name"
        ),
    )
    add_parser.add_argument(
        "--ref",
        help=(
            "the rationale anchor, for ref_scheme = 'outline' only; otherwise derived — "
            "<prefix>:<x.y> for a prose file [refs] gives a namespace"
        ),
    )
    add_parser.add_argument(
        "--section",
        metavar="TITLE",
        help=(
            "write the rationale under this heading, in the same transaction: the "
            "pointer every line carries resolves to nothing until a section exists"
        ),
    )
    add_parser.add_argument(
        "--section-body",
        dest="section_body",
        help="the rationale prose; omitted or '-' reads stdin. Read only with --section",
    )
    add_parser.add_argument(
        "--section-body-file",
        dest="section_body_file",
        metavar="PATH",
        help=_BODY_FILE.format(what="rationale"),
    )
    add_parser.add_argument(
        "--capture",
        metavar="PATH",
        help=(
            "the kept capture this line files, stamped with the id this call mints (RK1141) "
            "— `report` prints this flag already filled in, so the row `stats` counts is "
            "cleared by the act that closes it and never by a second step somebody remembers"
        ),
    )
    add_parser.add_argument(
        "--json", action="store_true", help="the line, with the file and line it landed on"
    )
    # `reads_stdin` is declared here for the reason `reads_only` is (RK171): it is a claim about
    # this command that a surface serving it has to know, and the only statement of it used to be
    # the comment two lines above the read. Gated, because an `add` naming no section must never
    # block on a pipe — which is what that comment said and nothing enforced.
    withheld(
        add_parser,
        family="the id's prefix is `[ids]`' and `next-id` derives it; a caller choosing one is a caller numbering into another project's range",
        capture='a path to a local artefact this transport does not share, and the verb that writes one is not a tool here',
    )
    add_parser.set_defaults(
        handler=_add,
        # Two, and this is the command that has two (RK329): the body was the obvious
        # affordance because it is long, and the `why` is the one that actually needed it
        # because it is the field that reliably carries what a shell reads first. Ungated,
        # unlike the body: a `--why -` is the caller asking for the pipe outright.
        reads_stdin=(
            # The field every task line leads with, and the one prose argument that had no
            # pipe (RK1632). RK329 gave every other one a `-` so a sentence carrying a backtick
            # or an apostrophe never meets a shell, and RK1187 applied it to `restate --symptom`
            # — the sibling door on the same field. `add` kept the literal, so the same claim
            # reached one verb and landed as text in the other, and a `-` handed here was not
            # read as a pipe: it was measured and stored as a one-character claim.
            Prose(dest="symptom", omitted=False),
            Prose(dest="section_body", gated_by="section", unless="section_body_file"),
            Prose(dest="why", omitted=False),
        ),
    )

    status_parser = subcommands.add_parser(
        "status",
        help="set a task's marker in the roadmap, and nowhere else",
        description=(
            "Write one task's status marker. Refused if a sibling file already carries "
            "one for that id: two files that both express status will eventually "
            "express different status, and nothing says which is right."
        ),
    )
    status_parser.add_argument("id", help="the task, e.g. RK7")
    status_parser.add_argument(
        "marker", help="the new marker, from the open set this project declares"
    )
    status_parser.add_argument("--json", action="store_true", help=_JSON_HELP)
    status_parser.set_defaults(
        handler=_status,
        twin=(
            "status writes a marker onto one line and needs both: `status <id> <marker>`."
            " The backlog's numbers are `stats`, which needs neither — one character "
            "apart, and this is the one that writes"
        ),
    )

    amend_parser = subcommands.add_parser(
        "amend",
        help="correct one open line's why, deps or pointer",
        description=(
            # RK1436. The owner is named where the boundary is drawn, and the room for it was
            # taken out of this same description rather than out of the ceiling: a served
            # surface is what every session pays at connect, so a clause added here is a
            # clause somebody else's sentence loses. What went is the compression of the
            # rationale — the three fields still say what they are for.
            "Correct the three fields an adopting project has to be able to fix: a pointer it "
            "never had, a dep naming an id in neither file, and a `why` written before the "
            "limit existed. Validated at input exactly as `add` validates it, or nothing is "
            "written. The `symptom` is not amendable — it is the claim the line is — and "
            "`restate` is the door where that claim turned out false."
        ),
    )
    amend_parser.add_argument("id", help="the task, e.g. RK7")
    amend_parser.add_argument(
        "--why", help="the sentence, re-validated against the limit" + _PIPE
    )
    # RK1480. The narrow door `--dep` could not be: measured adding a blocker to a line with
    # six deps, where six of the seven arguments existed to say nothing changed and the call
    # then failed over the `why`, which had not moved. Two flags rather than a mode on this
    # one, so what the caller names is what changed and the tool derives the group.
    amend_parser.add_argument(
        "--add-dep",
        action="append",
        default=[],
        dest="add_deps",
        metavar="DEP",
        help="add one dep, repeatable; the rest of the group stays as it is",
    )
    amend_parser.add_argument(
        "--drop-dep",
        action="append",
        default=[],
        dest="drop_deps",
        metavar="DEP",
        help="remove one dep, repeatable; as the file spells it or the bare id",
    )
    amend_parser.add_argument(
        "--dep",
        action="append",
        dest="deps",
        metavar="DEP",
        help="a dep, repeatable: given at all, it replaces the whole group",
    )
    amend_parser.add_argument(
        "--requires",
        action="append",
        dest="requires",
        metavar="REQUIREMENT",
        help="a requirement, repeatable: given at all, it replaces the whole group",
    )
    # RK1706. `--requires` states the group and needs a word to state, so a line whose last
    # need was met had no call that emptied it.
    amend_parser.add_argument(
        "--drop-requires",
        action="append",
        default=[],
        dest="drop_requires",
        metavar="REQUIREMENT",
        help="remove one requirement, repeatable",
    )
    amend_parser.add_argument(
        "--ref", help="the rationale anchor, for ref_scheme = 'outline'"
    )
    # RK1723. A line another project filed carries `(from: …)` until this one has analysed it.
    amend_parser.add_argument(
        "--reviewed",
        action="store_true",
        help="drop the (from: …) clause: this project has analysed the line another one filed",
    )
    amend_parser.add_argument(
        "--lines",
        type=int,
        help=(
            "how many lines this correction replaces; required where the line wraps, which "
            "on a roadmap only an adopted backlog can be"
        ),
    )
    amend_parser.add_argument("--json", action="store_true", help=_JSON_HELP)
    withheld(
        amend_parser,
        reviewed="a review is this project's own judgement on another project's report, made once per foreign line, and this surface is charged at connect for every session that never meets one",
    )
    amend_parser.set_defaults(
        handler=_amend, reads_stdin=(Prose(dest="why", omitted=False),)
    )
    # Two ways to say what the group is, and only one of them per call (RK1480, RK489's rule):
    # `--dep` states the whole group and the narrow pair states what changed, so a call
    # carrying both is a caller who believes each took effect — and the derived group would
    # silently be the one the other flag never saw. The pair is **one** answer: adding and
    # dropping in the same call is one edit to the group, which is the shape `export`'s two
    # destinations already have.
    answers(
        amend_parser,
        ("deps", "the whole dep group"),
        (("add_deps", "drop_deps"), "the deps that changed"),
    )

    restate_parser = subcommands.add_parser(
        "restate",
        help="correct one open line's symptom, keeping its id",
        description=(
            "The one field `amend` does not reach, at a door of its own. A different symptom "
            "is normally a different task, which is why that verb excludes it — and a premise "
            "that turns out false is not a different task, it is this file asserting "
            "something untrue in the field a reader sees first. `retire` plus `add` is the "
            "exit that was designed for it, and it spends an id, deletes a section that was "
            "already right and records a departure that never happened. This keeps all three. "
            "A verb rather than a flag, so the act has a name a reviewer can see."
        ),
    )
    restate_parser.add_argument("id", help="the task, e.g. RK7")
    restate_parser.add_argument(
        "--symptom",
        required=True,
        help="what does not work — re-validated against the limit, exactly as `add` does"
        + _PIPE,
    )
    restate_parser.add_argument(
        "--lines",
        type=int,
        help="how many lines this restatement replaces; required where the line wraps",
    )
    restate_parser.add_argument(
        "--typo",
        action="store_true",
        help=(
            "a slip of the pen rather than a false premise: the claim is the one intended "
            "and a word in it was wrong, so the answer and the payload say so"
        ),
    )
    restate_parser.add_argument("--json", action="store_true", help=_JSON_HELP)
    restate_parser.set_defaults(
        handler=_restate,
        # The field the pipe convention skipped, and the verb whose only prose argument it is
        # (RK1187). A symptom carries the backtick and the apostrophe exactly as a `why` does,
        # and is the one a shell corrupts most quietly — a symptom that lost an apostrophe
        # still reads like prose somebody wrote, so nothing downstream calls it wrong. Ungated
        # and sentinel-only, like `amend --why`: `--symptom` is required, so the omitted read
        # is a shape argparse already refuses.
        reads_stdin=(Prose(dest="symptom", omitted=False),),
    )

    # The field no door onto an open line reached (RK1760): every one of them keeps the block,
    # and `record move` re-files a ledger entry, so a misfiled line's only exit spent its id.
    move_parser = subcommands.add_parser(
        "move",
        help="re-file one open line under another block heading, keeping its id",
        description=(
            "Removes the line and re-places it under the named heading, after that block's "
            "last line, keeping id, marker, deps, pause, claim and pointer. The section is "
            "addressed by id and does not move. Refused for a label no heading declares "
            "(`block add` writes one) and for an id that is not open (`record move` re-files "
            "a ledger entry). Reports both positions, because the line does not keep its "
            "number."
        ),
    )
    move_parser.add_argument("id", help="the open task, e.g. RK7")
    move_parser.add_argument(
        "--block",
        help="the block label to file it under, e.g. B; refused unless a heading declares it",
    )
    # RK1751. The same verb across a project boundary: added in the sibling `[projects]`
    # declares, with its section, deps and pause, and retired here against the new id.
    move_parser.add_argument(
        "--to",
        metavar="PROJECT",
        help="a sibling `[projects]` declares, as a checkout: the line is filed there and "
        "retired here against its new id",
    )
    move_parser.add_argument(
        "--reason",
        "--why",
        dest="reason",
        help="with --to: the sentence the retirement here records" + _PIPE,
    )
    move_parser.add_argument(
        "--check", action="store_true", help="with --to: print both writes, write nothing"
    )
    move_parser.add_argument("--json", action="store_true", help=_JSON_HELP)
    move_parser.set_defaults(
        handler=_move,
        # `--reason` is prose and takes the pipe like every other (RK1187); sentinel-only, as
        # `restate --symptom` is, since an omitted reason is refused before anything is read.
        reads_stdin=(Prose(dest="reason", omitted=False),),
    )

    renumber_parser = subcommands.add_parser(
        "renumber",
        help="move one open line to a free id, with its section and its dependents",
        description=(
            "Change one line's address, without a departure: the line, its section and every "
            "dep naming it move in one transaction, and the ledger, whose ids are decisions, "
            "is never opened. The repair for an id a merge spent twice; `--past` names the "
            "other branch."
        ),
    )
    renumber_parser.add_argument("id", help="the line to move, e.g. RK90")
    renumber_parser.add_argument(
        "--to",
        help="the new id (default: one past the highest in the line's family)",
    )
    renumber_parser.add_argument(
        "--past",
        action="append",
        metavar="REV",
        help="also derive past this branch's ids",
    )
    renumber_parser.add_argument("--json", action="store_true", help="every edit, as data")
    renumber_parser.set_defaults(handler=_renumber)

    defer_parser = subcommands.add_parser(
        "defer",
        help="set a line aside without retiring it: the store, not the ledger",
        description=(
            "A pause spelled as a retirement is terminal — the id cannot come back, the "
            "resolver reads the dep as never, and the rationale is deleted. This moves the "
            "line to the deferred store instead, keeping every slot and the section."
        ),
    )
    defer_parser.add_argument("id", help="the task being set aside, e.g. RK33")
    _reason_flag(
        defer_parser,
        "one sentence, the author's own: it wraps the why and a resume unwraps it" + _PIPE,
    )
    defer_parser.add_argument("--json", action="store_true", help="every edit, as data")
    defer_parser.set_defaults(
        handler=_defer, reads_stdin=(Prose(dest="reason", omitted=False),)
    )

    resume_parser = subcommands.add_parser(
        "resume",
        help="return a set-aside line to its block — the direction the ledger has none of",
        description=(
            "The store is revivable, which is what separates it from the two terminal "
            "doors: the same id, the same deps, the same section, back under the block "
            "the line left. The open marker is the one thing the store could not keep."
        ),
    )
    resume_parser.add_argument("id", help="the task coming back, e.g. RK33")
    _marker_flag(
        resume_parser,
        "the open marker it returns with; omitted, the first this project declares — "
        "the store holds one marker, so which one it was is not a fact any file kept",
        dest="marker",
    )
    resume_parser.add_argument("--json", action="store_true", help="every edit, as data")
    resume_parser.set_defaults(handler=_resume)

    dismiss_parser = subcommands.add_parser(
        "dismiss",
        help="record a finding that was traced and deliberately not filed",
        description=(
            "`delivered` says what a block shipped and `reversals` what it undid; neither "
            "answers whether a proposal was looked at already and left. This files that: "
            "the subject, the reason, and the premise it holds while — which is the claim a "
            "later commit breaks, and the only thing that makes the record durable."
        ),
    )
    dismiss_parser.add_argument("--block", required=True, help="the block label, e.g. B")
    dismiss_parser.add_argument(
        "--symptom",
        required=True,
        help="what was traced — the same phrase a task line would carry, never a fix",
    )
    _reason_flag(
        dismiss_parser,
        "why it was not filed, one sentence ending in a stop" + _PIPE,
    )
    dismiss_parser.add_argument(
        "--premise",
        required=True,
        help=(
            "what this holds while: the claim a later commit falsifies, without which "
            "'checked, fine' is unfalsifiable and gets traced again"
        ),
    )
    dismiss_parser.add_argument(
        "--id",
        dest="task_id",
        help="the id (default: derived, one past the highest anywhere)",
    )
    dismiss_parser.add_argument(
        "--prefix",
        dest="family",
        help=(
            "which track the derived id counts in (default: the first declared); only "
            "a backlog that numbers by track has a second one to name"
        ),
    )
    dismiss_parser.add_argument(
        "--json", action="store_true", help="the entry, with the file and line it landed on"
    )
    withheld(
        dismiss_parser,
        family="the id's prefix is `[ids]`' and `next-id` derives it; a caller choosing one is a caller numbering into another project's range",
    )
    dismiss_parser.set_defaults(
        handler=_dismiss, reads_stdin=(Prose(dest="reason", omitted=False),)
    )

    reopen_parser = subcommands.add_parser(
        "reopen",
        help="file a ruled-out finding as work: the premise it held while broke",
        description=(
            "The direction that makes a dismissal a record and not a deletion. The entry "
            "leaves the store and arrives in its block as an open line carrying the subject "
            "and the reason; the premise is reported once and is not part of what comes "
            "back, the line being a task and not the history of a decision."
        ),
    )
    reopen_parser.add_argument("id", help="the finding being filed, e.g. RK33")
    _marker_flag(
        reopen_parser,
        "the open marker it arrives at; omitted, the first this project declares — "
        "the store holds one marker, so what kind of work this is was never a fact it had",
        dest="marker",
    )
    reopen_parser.add_argument(
        "--ref",
        help=(
            "the rationale anchor, for ref_scheme = 'outline' only; otherwise derived — "
            "a dismissal carries no design, so nothing here can derive one for you"
        ),
    )
    # The design a reopen owes, in the same transaction (RK1655). `add`'s three flags, by the
    # same reader and under the same limits: a dismissal carries no design, so the line this
    # files points at an anchor **nothing** answers until one is written.
    reopen_parser.add_argument(
        "--section",
        metavar="TITLE",
        help=(
            "write the rationale under this heading, in the same transaction: a dismissal "
            "carries no design, so without it the pointer this line arrives with resolves to "
            "nothing until a `section add` closes it"
        ),
    )
    reopen_parser.add_argument(
        "--section-body",
        help="the rationale prose; omitted or '-' reads stdin. Read only with --section",
    )
    reopen_parser.add_argument(
        "--section-body-file",
        metavar="PATH",
        help=_BODY_FILE.format(what="rationale"),
    )
    reopen_parser.add_argument("--json", action="store_true", help="every edit, as data")
    # No `narrows` on the two body flags, which is `add`'s arrangement and not an omission:
    # `Prose(gated_by="section")` is what says the pipe is read only where a title was passed,
    # and a narrowing declared here would refuse the pair on a verb that declares no subjects
    # for it to be narrowing towards.
    reopen_parser.set_defaults(
        handler=_reopen,
        reads_stdin=(Prose(dest="section_body", gated_by="section", unless="section_body_file"),),
    )

