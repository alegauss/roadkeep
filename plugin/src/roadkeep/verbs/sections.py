"""The verbs whose subject is a heading or a list, and never a task line (RK494).

The rationale sections a pointer resolves to, the block headings every governed file is
organised by, and the roadmap's two other lists — the non-goals a proposal is checked
against before it is written, and the queue that reorders what `pick` offers.

One module because they share a shape none of the task-line verbs has: each addresses a
place rather than a task, and each writes the same heading into every file that declares one.

**Every write here renders both registers off its own record** (RK1170), and since RK1615 no
door chooses between them: each returns the `Result` carrying both, so `rendering` is imported
for the type this module answers in rather than for the printing it used to do. The three reads
— `section show`, `non-goal list` and `priority list` — still compose their answers here.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import replace

from roadkeep.blocking import (
    amend_block,
    catalogue,
    drop_block,
    merge_block,
    open_block,
)
from roadkeep.briefing import NON_GOALS, non_goals
from roadkeep.config import PROSE_ROLES, Config
from roadkeep.queueing import (
    add as add_priority,
    declared as declared_queue,
    drop as drop_priority,
    migrate as migrate_priority,
)
from roadkeep import scoping
from roadkeep.scoping import (
    add as add_non_goal,
    amend as amend_non_goal,
    drop as drop_non_goal,
)
from roadkeep.criteria import (
    add as add_criterion,
    addresses_task as criteria_addresses_task,
    amend as amend_criterion,
    blocks as criteria_blocks,
    drop as drop_criterion,
    named as criteria_named,
    read as criteria_read,
)
from roadkeep.sections import (
    namespaced,
    AmbiguousTitle,
    NoSuchSection,
    NotOneOccurrence,
    Shown,
    Substitution,
    add as add_section,
    amend as amend_section,
    amend_untitled,
    carrying,
    drop as drop_section,
    find as find_section,
    move as move_section,
    outline,
    pointers,
    titled,
)
from roadkeep.remedying import BLANK, Door
from roadkeep.rendering import Result, _served, answered
from roadkeep.serving import Prose
from roadkeep.verbs.declaring import (
    _BODY_FILE,
    _JSON_HELP,
    _PIPE,
    answers,
    withheld,
)
from roadkeep.verbs.reading import _body_reader, _one_body, _piped
from roadkeep.verbs.refusing import EXIT_USAGE, REFUSALS, _refused


def _block_add(config: Config, args: argparse.Namespace) -> Result | int:
    try:
        opened = open_block(
            config, args.label, args.title, after=args.after, organise=args.organise
        )
        wrote = opened.save()
    except REFUSALS as error:
        return _refused(error)

    return answered(opened, config=config, wrote=wrote)


def _block_drop(config: Config, args: argparse.Namespace) -> Result | int:
    try:
        closed = drop_block(config, args.label, prose=args.prose)
        wrote = closed.save()
    except REFUSALS as error:
        return _refused(error)

    return answered(closed, config=config, wrote=wrote)


def _block_amend(config: Config, args: argparse.Namespace) -> Result | int:
    try:
        retitled = amend_block(config, args.label, args.title)
        wrote = retitled.save()
    except REFUSALS as error:
        return _refused(error)

    return answered(retitled, config=config, wrote=wrote)


def _block_merge(config: Config, args: argparse.Namespace) -> Result | int:
    try:
        merged = merge_block(config, args.label, prose=args.prose)
        wrote = merged.save()
    except REFUSALS as error:
        return _refused(error)

    return answered(merged, config=config, wrote=wrote)


def _block_list(config: Config, args: argparse.Namespace) -> Result | int:
    """Print where a task may go, at the moment one is placed (RK1188).

    `non-goal list`'s sibling, and answered the same way: no argument, never refused, and
    the counts are the reader every other query about a block already uses.
    """
    try:
        declared = catalogue(config)
    except (KeyError, OSError) as error:
        return _refused(error)

    return answered(declared, config=config)


def _section_add(config: Config, args: argparse.Namespace) -> Result | int:
    # stdin by default: a paragraph does not fit comfortably in a shell argument, and a
    # heredoc is how the caller of this tool already passes prose. `--body-file` is the third
    # source (RK381), and the one whose retry costs the corrected field alone.
    clash = _one_body("--body", args.body, args.body_file)
    if clash is not None:
        print(f"roadkeep: {clash}", file=sys.stderr)
        return EXIT_USAGE
    try:
        # Inside the try: a paragraph that is not UTF-8 raises UnicodeDecodeError, which
        # is a ValueError, so it is refused with the exit code every other bad input gets.
        body = _body_reader(args.body, args.body_file)()
        written = add_section(
            config, args.role, args.anchor, args.title, body, level=args.level
        )
        wrote = written.document.save()
    except REFUSALS as error:
        return _refused(error)

    return answered(written, config=config, wrote=wrote)


def _refs(config: Config, args: argparse.Namespace) -> Result | int:
    """Declare a prose file's namespace and carry its own citations into it (RK1168).

    The transaction the first half of this task made visible: `[refs]` re-addresses every heading
    in a file at once and carried none of the prose citing them, so declaring it created seven
    dangling citations and twenty-one that resolved into the other file — the second population
    being the one nothing reported until `ref.crossed`.

    **Both files are the record's save** (RK1633). This handler wrote `roadkeep.toml` itself
    until then — the one write in `verbs/` that was not a `.save()` on a record a domain module
    had composed, and for exactly that reason the config writer every enumeration of them
    missed. The ordering it kept and the read-back RK1576 added are now properties of
    :meth:`~roadkeep.sections.Namespaced.save`, which is where a test can hold them and where
    the thirty other writes here already put theirs.
    """
    try:
        found = namespaced(config, args.role, args.namespace)
        wrote = found.save()
    except REFUSALS as error:
        return _refused(error)

    return answered(found, config=config, wrote=wrote)


def _substitution(args: argparse.Namespace) -> Substitution | str | None:
    """The narrow edit this argv asked for, `None` for none, or why it is refused (RK1263).

    A string return and not an exception, for the reason every other usage refusal on this
    surface is one: the pair being incomplete is an argv this process cannot honour and never a
    rule about a file, so it is answered before anything is opened.

    Both halves or neither. `--replace` alone is a caller who has not said what to put there,
    and `--with` alone is one who has not said what it replaces — and the second is the one
    worth refusing loudly, an empty `--replace` otherwise matching at position zero on every
    prose there is.
    """
    old, new = args.replace, args.replacement
    if old is None and new is None:
        return None
    if old is None or new is None:
        missing, given = ("--replace", "--with") if old is None else ("--with", "--replace")
        return (
            f"{given} needs {missing}: a substitution is the string to find and the string to "
            f"put there, and one of the two names no edit"
        )
    if not old:
        return (
            "--replace takes the text to find, and the empty string is in every prose there "
            "is: pass the clause being corrected"
        )
    return Substitution(old=old, new=new)


def _section_amend(config: Config, args: argparse.Namespace) -> Result | int:
    substitute = _substitution(args)
    if isinstance(substitute, str):
        print(f"roadkeep: {substitute}", file=sys.stderr)
        return EXIT_USAGE
    if (
        args.title is None
        and args.body is None
        and args.body_file is None
        and substitute is None
    ):
        # Refused rather than defaulted to stdin: an `amend` with neither field is a
        # command that would block on a pipe nobody meant to open.
        print(
            "roadkeep: nothing to amend: pass --body (or '-' for stdin), --body-file, "
            "--replace with --with, or --title",
            file=sys.stderr,
        )
        return EXIT_USAGE
    clash = _one_body("--body", args.body, args.body_file)
    if clash is None and substitute is not None and (args.body or args.body_file):
        # A third answer to the question `_one_body` asks about two (RK1263): the whole prose
        # and one clause of it are two edits, and applying a substitution to a body that just
        # arrived would name a string in prose the file does not hold yet.
        clash = (
            "--replace edits the prose already in the file, so it is not passed beside "
            "--body or --body-file: pass the whole prose or the clause to change, not both"
        )
    if clash is not None:
        print(f"roadkeep: {clash}", file=sys.stderr)
        return EXIT_USAGE
    try:
        # Inside the try for `section add`'s reason: prose that is not UTF-8 raises
        # UnicodeDecodeError, which is a ValueError, and is refused with the same code.
        # `None` stays None here and does not become the pipe: a title-only amend leaves
        # the prose alone, which is what `omitted=False` says one file over.
        body = (
            None
            if args.body is None and args.body_file is None
            else _body_reader(args.body, args.body_file)()
        )
        # An anchor first and the heading text second, the order `show` reads in (RK1107): an
        # address the project chose wins, and a `## Table of contents` is reachable by the one
        # name it has. The branch is here rather than inside `amend` because the two writes
        # differ in what they may do — an unanchored section has no owner to bind into its
        # heading, no pointer to move and no word budget measured against it.
        if find_section(config.document(args.role), args.anchor) is None and (
            titled(config.document(args.role), args.anchor) is not None
        ):
            rewritten = amend_untitled(
                config,
                args.role,
                args.anchor,
                body=body,
                retitle=args.title,
                substitute=substitute,
            )
        else:
            rewritten = amend_section(
                config,
                args.role,
                args.anchor,
                title=args.title,
                body=body,
                substitute=substitute,
            )
        # Every refusal above has run by here, the word limit's included, so `--check` is the
        # whole answer short of the save (RK1713): a probe that matches is never applied.
        wrote = () if args.check else rewritten.document.save()
    except NotOneOccurrence as error:
        # The lookup one step earlier, which turns a refusal into an instruction (RK1310):
        # this call has already counted the string in the section it was addressed to, and the
        # question the caller has next is *which anchor does carry it*. Observed in pportal:
        # the sentence sized one C file and lived under the id covering three of them, so the
        # loop was show, read, guess again — a file printed into a context window per turn.
        return _refused_elsewhere(config, error)
    except REFUSALS as error:
        return _refused(error)

    if args.check:
        return Result(
            {
                **rewritten.payload(config, wrote, body is not None),
                "checked": True,
                # The prose as it would read, which is what the probe was for.
                "body": rewritten.section.prose.strip(),
            },
            rewritten.checked(config),
        )
    # `Result` and not `answered`, this record taking a third argument (RK1614's carry list):
    # both registers still come off one result, and only the shape is outside the three.
    return Result(
        rewritten.payload(config, wrote, body is not None),
        rewritten.stated(config, wrote, body is not None),
    )


def _refused_elsewhere(config: Config, error: NotOneOccurrence) -> int:
    """A `--replace` refusal, with the anchors that *do* carry the string (RK1310).

    Beside the refusal and never instead of it: the call was still wrong and the exit code is
    still a refusal — what is added is the answer the same read had already computed. Silent
    where nothing else carries it either, which is the state the existing sentence describes
    correctly: the string was mistyped or already corrected.
    """
    print(f"roadkeep: {error}", file=sys.stderr)
    found = carrying(config, error.old)
    if found.carriers:
        named = ", ".join(
            f"§{one.anchor} ({one.count}x)" for one in found.carriers[:_CARRIERS]
        )
        more = " …" if len(found.carriers) > _CARRIERS else ""
        print(
            f"  carried  {named}{more} — `section find {error.old!r}` lists them "
            f"with their files",
            file=sys.stderr,
        )
    return EXIT_USAGE


#: How many carriers a refusal names before it defers to the read (RK1301's rule): the count
#: is what a caller acts on and the roster past a handful is the listing this verb has a verb
#: for. Four, which is `brief`'s own number for the same question about a different roster.
_CARRIERS = 4


def _section_move(config: Config, args: argparse.Namespace) -> Result | int:
    try:
        moved = move_section(config, args.role, args.anchor, args.to)
        wrote = moved.save()
    except REFUSALS as error:
        return _refused(error)

    return answered(moved, config=config, wrote=wrote)


def _section_show(config: Config, args: argparse.Namespace) -> Result | int:
    """One section, at the extent the caller asked for (RK1107, RK1112, RK1118).

    Both registers come off the record (RK1170), and the third stream with them: the prose is
    stdout because an `amend --body-file` is composed from it, so the note saying *why* a body
    came back empty goes to stderr or it ends up in the file.
    """
    try:
        shown = Shown.of(config, args.role, args.anchor, args.own)
    except (KeyError, OSError, AmbiguousTitle) as error:
        return _refused(error)
    except NoSuchSection as error:
        print(f"roadkeep: {error}", file=sys.stderr)
        return EXIT_USAGE

    return Result(
        shown.payload(),
        shown.stated(config.schema),
        noted="\n".join(shown.silence()),
    )


def _section_find(config: Config, args: argparse.Namespace) -> Result | int:
    """Which anchors carry a sentence (RK1310) — the lookup a pointer does not do.

    Exit 0 on an empty answer, which is what makes it a read rather than a check: *nothing
    carries this* is a fact about the files and the caller's next move is theirs, exactly as
    an empty `list` is not a failure. What the sentence says is which files were looked in, so
    an empty answer is never read as a filter somebody forgot they passed.
    """
    try:
        found = carrying(config, args.text, args.role)
    except (KeyError, OSError, ValueError) as error:
        return _refused(error)

    return Result(found.payload(_served(config)), found.stated())


def _section_list(config: Config, args: argparse.Namespace) -> Result | int:
    """Which sections the prose files hold (RK1758) — an empty answer is a read, exit 0."""
    try:
        listed = outline(config, args.role, args.block)
    except (KeyError, OSError, ValueError) as error:
        return _refused(error)

    return Result(listed.payload(), listed.stated())


def _section_drop(config: Config, args: argparse.Namespace) -> Result | int:
    try:
        deleted = drop_section(
            config.document(args.role),
            args.anchor,
            claimed=pointers(config),
            where=config.relative(config.path(args.role)),
            # The one file whose records claim their own bodies (RK1361), so the refusal
            # names `section amend` rather than a pointer this role never carries.
            recorded=args.role == "decisions",
            # The roadmap this verb holds and the deletion does not (RK1516): the leads live
            # under its `## Non-goals`, and this write is the last reader that has both.
            constraints=config.document("roadmap"),
        )
        wrote = deleted.document.save()
    except REFUSALS as error:
        return _refused(error)

    return answered(deleted, config=config, wrote=wrote)


def _non_goal_add(config: Config, args: argparse.Namespace) -> Result | int:
    try:
        written = add_non_goal(config, lead=args.lead, why=_piped(args.why))
        wrote = written.save()
    except REFUSALS as error:
        return _refused(error)

    return answered(written, config=config, wrote=wrote)


def _non_goal_amend(config: Config, args: argparse.Namespace) -> Result | int:
    try:
        amended = amend_non_goal(config, args.lead, _piped(args.why))
        wrote = amended.save()
    except REFUSALS as error:
        return _refused(error)

    return answered(amended, config=config, wrote=wrote)


def _non_goal_list(config: Config, args: argparse.Namespace) -> Result | int:
    """Print the list at the moment a task is proposed (RK69).

    The same leads `brief` carries, from the same reader and under the same bound (RK68): a
    second projection of the list is a second answer about scope, and the whole point is that
    the constraint an `add` is checked against is the constraint the file states.
    """
    try:
        roadmap = config.document("roadmap")
        # The designs naming a lead, read from the rule's side (RK1478): `brief` gets this
        # record with the mapping empty, being about one line and already printing its design.
        # Every bullet under `--all` and under `--json` (RK1710): the bound is the terminal's,
        # and a payload cut to twelve left the rest to a grep of the governed file.
        bound = None if args.all or args.json else NON_GOALS
        gathered = replace(
            non_goals(config, roadmap, bound), quoted=scoping.settling(config, roadmap)
        )
    except (KeyError, OSError) as error:
        return _refused(error)

    return answered(gathered, config=config)


def _non_goal_drop(config: Config, args: argparse.Namespace) -> Result | int:
    try:
        dropped = drop_non_goal(config, args.lead)
        wrote = dropped.save()
    except REFUSALS as error:
        return _refused(error)

    return answered(dropped, config=config, wrote=wrote)


def _one_list(parser: argparse.ArgumentParser, *, required: str = "") -> None:
    """Declare `--block` and `--task` as this verb's two answers (RK1607).

    A criterion belongs to a body of work or to a line, so a call naming both says which one
    twice. That was raised in :func:`_addressed` — inside the handler, where `_one_answer` has
    already let the pair through, the pair sweep reads a correct exit as something it cannot
    account for, and over MCP the rule is discoverable only by making the call.

    On all four verbs and not the three that write: `criterion list` takes the same two flags
    and had the same refusal, reached through the same resolver.

    ``required`` is the other half of the same argument, one verb further (RK1649): three of
    these four resolve an omitted address off the lead already on file and `add` has no file to
    read, so the choice it cannot do without is declared here rather than raised in the handler
    that discovered it.
    """
    answers(
        parser,
        ("block", "addresses a block's list"),
        ("task", "addresses one line's own"),
        required=required,
    )


def _addressed(args: argparse.Namespace) -> str:
    """Which list this call is about: `--block <x>`, `--task <id>`, or neither (RK1268).

    One resolver for all four criterion verbs, so the empty answer — meaning *look the lead
    up* — reaches `criteria._resolved` unchanged from every one of them.

    Naming **both** is refused by the parser since RK1607, where :func:`_one_list` declares
    them as two answers, and naming **neither** since RK1649, on the one verb that cannot look
    a lead up: what is left here is the resolution, which was always the job.
    """
    block = getattr(args, "block", None) or ""
    task = getattr(args, "task", None) or ""
    return task or block


def _criterion_add(config: Config, args: argparse.Namespace) -> Result | int:
    # Naming **neither** is refused by the parser since RK1649, where :func:`_one_list` declares
    # the choice as required: `_required_address` raised it here, where the dispatcher enforcing
    # every other rule about these two flags could not see it.
    try:
        written = add_criterion(
            config, _addressed(args), lead=args.lead, why=_piped(args.why)
        )
        wrote = written.save()
    except REFUSALS as error:
        return _refused(error)

    return answered(written, config=config, wrote=wrote)


def _criterion_amend(config: Config, args: argparse.Namespace) -> Result | int:
    try:
        amended = amend_criterion(config, _addressed(args), args.lead, _piped(args.why))
        wrote = amended.save()
    except REFUSALS as error:
        return _refused(error)

    return answered(amended, config=config, wrote=wrote)


def _criterion_drop(config: Config, args: argparse.Namespace) -> Result | int:
    try:
        dropped = drop_criterion(config, _addressed(args), args.lead)
        wrote = dropped.save()
    except REFUSALS as error:
        return _refused(error)

    return answered(dropped, config=config, wrote=wrote)


def _criterion_list(config: Config, args: argparse.Namespace) -> Result | int:
    """What would finish a block — one block's list, or every one this file declares.

    An empty answer and never a refusal, exactly as `non-goal list` is not refused: a project
    that has not opted in prints an empty answer and says so, because a read that refused would
    leave the caller unable to discover that the list is the thing they have not declared. Which
    is the sentence :mod:`roadkeep.verbs.refusing` now states for all forty reads (RK1650) —
    this docstring was one of the four places it was written, each about one verb.
    """
    try:
        about = _addressed(args)
        document = config.document("roadmap")
        wanted = tuple(criteria_read(document, about))
        declared = criteria_blocks(document)
    except (KeyError, OSError, ValueError) as error:
        return _refused(error)

    where = config.relative(config.path("roadmap"))
    # Which empty, and the door that fills it (RK1307). The rows below have said both since
    # RK1265 and this published neither, so the caller reading the served payload — every
    # agent — got strictly less than the person at the terminal, and lost exactly the two
    # things this verb is documented for. Measured on quickshell after QS12 shipped and took
    # its own criteria with it: `blocks` mixes block letters with the ids of tasks carrying
    # criteria, so learning that QS12's list is *gone* rather than never opened meant noticing
    # QS12 is absent from a list of something else.
    #
    # Both registers built unconditionally since RK1615: this composed one or the other and
    # then printed it, which is the branch the type removes — and the two are what the verb
    # answers, not what the caller's flag selected.
    empty, door = _criterion_empty(config, wanted, declared, about)
    return Result(
        {
            "file": where,
            "governed": config.criteria is not None,
            "blocks": list(declared),
            # `null` where the listing is not empty, which is an answer and not an absence: a
            # consumer branching on it never has to count the array.
            "empty": empty,
            # `doors` and always a list (RK1324): the same key name carried a bare `Door` here
            # and a `Remedy` — kind, decision, doors — on a lint finding, so a consumer reading
            # it could not know which shape it had. One name, one shape, wherever a payload
            # publishes a runnable command.
            **({} if door is None else {"doors": [door.payload(_served(config))]}),
            "criteria": [
                {
                    "about": one.about,
                    "lead": one.lead,
                    "why": one.why,
                    "line": one.first,
                    "shaped": one.shaped,
                }
                for one in wanted
            ],
        },
        "\n".join(_criterion_rows(config, where, wanted, declared, about)),
    )


def _criterion_empty(
    config: Config, wanted: tuple, declared: tuple[str, ...], about: str | None
) -> tuple[str | None, Door | None]:
    """Which empty this listing is, and the door that fills it (RK1265, RK1307).

    One reader for both registers, which is the whole of RK1307's shape: the rows below said
    *which empty* and named a command, the payload published neither, and the surface every
    agent reads is the payload. Composed here rather than in each printer, so the sentence and
    the key cannot come to disagree about which of the four states this is.

    `(None, None)` where the listing is not empty. A door only where the rows name one, which
    is the rule this task is about read the other way: a payload richer than the text is the
    same asymmetry pointed the other direction, and the two states that name no command name
    none because no command of this tool closes them — declaring the table is a hand edit
    (RK1313), and a list somebody emptied on purpose is not a defect.
    """
    if wanted:
        return None, None
    if config.criteria is None:
        return "ungoverned", None
    if about and about in declared:
        return "declared", None
    if about:
        # The flag the caller typed, so the remedy is the call they can run (RK420): an
        # address that is an id is reached by `--task` and never by `--block`.
        flag = "--task" if criteria_addresses_task(config.schema, about) else "--block"
        return "unasked", Door(
            ("criterion", "add", flag, about, "--lead", BLANK, "--why", BLANK),
            "the address has no list, and this opens one",
        )
    return "unwritten", None


def _criterion_rows(
    config: Config,
    where: str,
    wanted: tuple,
    declared: tuple[str, ...],
    about: str | None,
) -> list[str]:
    """The listing, and the sentence an empty one is (RK1265).

    Three empties and they are not one answer: the project has not opted in, the address was
    never asked the question, or it was asked and every criterion has since been dropped. A
    reader who cannot tell them apart learns nothing from a blank list.

    Which empty is :func:`_criterion_empty`'s answer since RK1307, so this composes the
    sentence and decides nothing — the payload beside it says the same word.
    """
    empty, door = _criterion_empty(config, wanted, declared, about)
    if empty == "ungoverned":
        return [
            f"{where}: no [criteria] in this project's roadkeep.toml, so what finishes a "
            f"block is ungoverned — declare the table to open the list"
        ]
    if empty == "declared":
        return [f"{where}: {criteria_named(config.schema, about)} declares a list and it "
                f"is empty"]
    if empty == "unasked":
        assert door is not None  # `_criterion_empty` pairs this word with that door
        # The argv the door carries, spelled as this sentence always spelled it: `named`
        # renders an MCP tool name where a plugin is wired (RK488), which is the right answer
        # for a served caller and the wrong one for the register that is a shell line.
        return [
            f"{where}: no criteria for {criteria_named(config.schema, about)} — "
            f"`{' '.join(door.argv)}` opens the list"
        ]
    if empty == "unwritten":
        return [f"{where}: nothing declares what would finish it"]
    rows = [f"{len(wanted)} criterion(s) in {where}, in file order"]
    for one in wanted:
        rows.append(f"  {criteria_named(config.schema, one.about)}  {one.lead}")
        rows.append(f"    {one.why}")
        if not one.shaped:
            rows.append("    unshaped: the lead is this bullet's first sentence, not a bold head")
    return rows


def _priority_add(config: Config, args: argparse.Namespace) -> Result | int:
    try:
        written = add_priority(config, args.token, after=args.after, first=args.first)
        wrote = written.save()
    except REFUSALS as error:
        return _refused(error)

    return answered(written, config=config, wrote=wrote)


def _priority_list(config: Config, args: argparse.Namespace) -> Result | int:
    """The order, and which file declared it (RK325).

    Both, always. A project that wrote a section and is still being ordered by its config is
    the state this move exists to make visible, and it is invisible from the tokens alone.
    """
    try:
        queue = declared_queue(config)
    except (KeyError, OSError) as error:
        return _refused(error)

    return answered(queue, config=config)


def _priority_drop(config: Config, args: argparse.Namespace) -> Result | int:
    try:
        dropped = drop_priority(config, args.token)
        wrote = dropped.save()
    except REFUSALS as error:
        return _refused(error)

    return answered(dropped, config=config, wrote=wrote)


def _priority_migrate(config: Config, args: argparse.Namespace) -> Result | int:
    """Move the config's queue into the roadmap, which is the only door between them (RK427).

    Prints what `lint` will now say, because that is the half a caller would otherwise learn
    from a red run: the section wins from here, so the `priority` line left in `roadkeep.toml`
    becomes `priority.config` — a finding whose remedy is a one-line edit the guard does not
    deny, that file being one this tool does not govern and deliberately does not write.
    """
    try:
        migrated = migrate_priority(config)
        wrote = migrated.save()
    except REFUSALS as error:
        return _refused(error)

    return answered(migrated, config=config, wrote=wrote)


def declare_places(subcommands: argparse._SubParsersAction) -> None:
    """This module's verbs, declared where their handlers are (RK1171).

    `build_parser` called forty-nine blocks like these in a row; what it calls now is an index
    over the modules that own them. The move is what RK1169 and RK1170 bought: the flags a verb
    declares, the reasons it withholds and the record it answers with are one file's, so a
    change to any of them is one file's too.

    The order inside is `build_parser`'s own, which is where these blocks sat.
    """
    section_parser = subcommands.add_parser(
        "section",
        help="add, show or drop a section in a prose file",
        description=(
            "The prose files are paragraphs, not lines, so their unit is a section: an "
            "anchor a pointer can resolve, a word budget, and a place derived from the "
            "task's block. `ship` calls `drop` for the first of its three edits."
        ),
    )
    actions = section_parser.add_subparsers(dest="action", required=True)

    section_add = actions.add_parser(
        "add",
        help="write a new section under its block, reflowed to the prose width",
        description=(
            "Write one rationale section: the prose in `--body`, within the word budget, "
            "filled to the configured width, and placed under the task's own block or "
            "beneath the section it extends. A table or a list is inserted as written."
        ),
    )
    section_add.add_argument(
        "anchor", help="the anchor, e.g. RK9 or S:VIII.2 (no §)"
    )
    section_add.add_argument("--title", required=True, help="the heading text")
    section_add.add_argument(
        "--body",
        help="the prose; omitted or '-' reads stdin, which is how a paragraph gets in",
    )
    section_add.add_argument(
        "--body-file", dest="body_file", metavar="PATH", help=_BODY_FILE.format(what="prose")
    )
    section_add.add_argument(
        "--role",
        default="improvements",
        help="which prose file (default: improvements)",
    )
    section_add.add_argument(
        "--level",
        type=int,
        help=(
            "heading depth; derived where omitted — a subsection at 3, and a new top level "
            "at the depth this file already writes one at"
        ),
    )
    section_add.add_argument("--json", action="store_true", help=_JSON_HELP)
    # Ungated and reached by omission: this command's whole input is a paragraph, so `--body`
    # left out *is* the pipe, which the help above states and RK171 makes readable by a surface.
    withheld(
        section_add,
        level="the heading depth is the file's shape and the writer derives it, so a caller setting one is a caller writing a heading the renderer would not",
    )
    section_add.set_defaults(
        handler=_section_add, reads_stdin=(Prose(dest="body", unless="body_file"),)
    )

    section_amend = actions.add_parser(
        "amend",
        help="correct a live section's prose or its heading text, in place",
        description=(
            "Rewrite one section's own prose, or its heading text, without deleting it. "
            "The door that was missing: `drop` refuses while an open line points at the "
            "anchor, `add` refuses the duplicate and the guard denies the hand edit, so a "
            "design was write-once until it shipped — which is the opposite of when it "
            "changes. The subtree is not touched: a subsection is amended by its own "
            "anchor. Neither is the anchor itself: that is `section move` under an outline, "
            "and `renumber` where the address is the task's id. Nor is the heading line, "
            "unless --title asks for it: a body-only amend leaves those bytes alone. An "
            "address that is not an anchor is read as a heading text, which is how the two "
            "regions carrying no anchor — the file's opening, and a table of contents — are "
            "reached; neither is charged the section word limit, which is a rationale's."
        ),
    )
    section_amend.add_argument(
        "anchor", help="the anchor, e.g. RK9 (no §), or an unanchored heading's own text"
    )
    section_amend.add_argument("--title", help="replace the heading text")
    section_amend.add_argument(
        "--body",
        help=(
            "the replacement prose; '-' reads stdin, and stdin is the default unless "
            "--title is the only thing being changed"
        ),
    )
    section_amend.add_argument(
        "--body-file",
        dest="body_file",
        metavar="PATH",
        help=_BODY_FILE.format(what="replacement prose"),
    )
    # The narrow form (RK1263), and the one to reach for on a one-clause correction: the prose
    # already on disk is what it edits, so a table, a fence or a block quote the call never
    # names is prose that cannot be lost retyping it.
    section_amend.add_argument(
        "--replace",
        metavar="OLD",
        help=(
            "the text to correct, edited in the prose already on disk — refused unless it "
            "occurs exactly once, so the edit's reach is visible in the call"
        ),
    )
    section_amend.add_argument(
        "--with",
        dest="replacement",
        metavar="NEW",
        help="what --replace becomes; the empty string deletes it",
    )
    section_amend.add_argument(
        "--role", default="improvements", help="which prose file (default: improvements)"
    )
    section_amend.add_argument(
        "--check",
        action="store_true",
        help="run every check and print the section as it would read, writing nothing",
    )
    section_amend.add_argument("--json", action="store_true", help=_JSON_HELP)
    # `omitted=False` and not an oversight: an amend with neither field is refused below rather
    # than defaulted to the pipe, so only the documented `-` reaches the read here.
    # Nothing is withheld: `--body-file` is served (RK1260), and this verb's whole subject is a
    # paragraph somebody has already drafted — which is the one a path is cheapest to name.
    section_amend.set_defaults(
        handler=_section_amend,
        reads_stdin=(Prose(dest="body", omitted=False, unless="body_file"),),
    )

    section_move = actions.add_parser(
        "move",
        help="re-address a section, its subtree and every pointer at it",
        description=(
            "Move one section to a free address, keeping its prose exactly where it is. The "
            "verb an outline had none of: `renumber` moves an id and leaves the pointer as "
            "typed under any other scheme, so a doubled address — what `lint` calls "
            "`section.ambiguous` and `add` refuses to create — was repairable only by the "
            "hand edit the guard denies. The heading, every nested anchor that extends it "
            "and the `→ §<anchor>` on every line naming one of them move together, or none "
            "of them do. The destination takes every refusal `add` computes, and stays under "
            "the parent the address already had: this write changes the address, not the "
            "place."
        ),
    )
    section_move.add_argument("anchor", help="the anchor to move, e.g. I.2 (no §)")
    section_move.add_argument(
        "--to", required=True, help="the free address to move it to — `anchors` names one"
    )
    section_move.add_argument(
        "--role", default="improvements", help="which prose file (default: improvements)"
    )
    section_move.add_argument("--json", action="store_true", help=_JSON_HELP)
    section_move.set_defaults(handler=_section_move)

    section_show = actions.add_parser(
        "show",
        help="print one section and its word count",
        description=(
            "Print one section whole, with the word count the budget is measured in. An "
            "address that is not an anchor is read as a heading text, so the file's opening "
            "and a table of contents answer too. `--own` prints what `section amend --body` "
            "takes, so the two extents are one on the section that has children. Reads; "
            "never writes."
        ),
    )
    section_show.add_argument(
        "anchor", help="the anchor, e.g. RK9, or an unanchored heading's own text"
    )
    section_show.add_argument(
        "--own",
        action="store_true",
        help=(
            "print this section's own prose alone, which is the extent `section amend "
            "--body` replaces — the round-trip on a section that has subsections"
        ),
    )
    section_show.add_argument("--role", default="improvements", help="which prose file")
    section_show.add_argument("--json", action="store_true", help=_JSON_HELP)
    section_show.set_defaults(handler=_section_show, reads_only=True)

    # The direction a pointer does not go (RK1310): an id resolves to a section and nothing
    # resolved a sentence to one, so a caller who knew only the text looped through `show`,
    # read the file and guessed the anchor again — which for an agent is a file printed into a
    # context window per turn.
    section_find = actions.add_parser(
        "find",
        help="which sections carry a sentence, and how many times each",
        description=(
            "Report the anchors whose own prose holds a string, with a count each, so a "
            "`section amend --replace` is addressed rather than guessed. The count is what "
            "decides the next call: one is what `--replace` accepts, and more is the "
            "ambiguity it refuses. The prose itself is `section show`'s. Reads; never writes."
        ),
    )
    section_find.add_argument(
        "text", help="the string to look for, exactly as the prose spells it"
    )
    section_find.add_argument(
        "--role",
        choices=PROSE_ROLES,
        help="one prose file (default: every one this project declares)",
    )
    section_find.add_argument("--json", action="store_true", help=_JSON_HELP)
    section_find.set_defaults(handler=_section_find, reads_only=True)

    # The read a heading-shaped view needs before it has an address (RK1758): `show` takes one
    # and `find` takes a sentence, so listing the sections meant parsing the Markdown again.
    section_list = actions.add_parser(
        "list",
        help="the sections a prose file holds, by heading, in file order",
        description=(
            "One row per heading, anchored or not: its address (none for the file's opening "
            "or a table of contents), title, level, line, own word count and the block it "
            "sits under. Off the same parse `section show` makes, with no git call and no "
            "prose printed. Reads; never writes."
        ),
    )
    section_list.add_argument(
        "--role",
        choices=PROSE_ROLES,
        help="one prose file (default: every one this project declares)",
    )
    section_list.add_argument("--block", help="only the sections under this block, e.g. C")
    section_list.add_argument("--json", action="store_true", help=_JSON_HELP)
    section_list.set_defaults(handler=_section_list, reads_only=True)

    section_drop = actions.add_parser(
        "drop",
        help="delete one section whole, subsections included",
        description=(
            "Delete one section and everything under it. Subsections included, because one "
            "left behind is orphaned prose under the next task's heading — which reads as "
            "that task's design and is the outcome worse than deleting too much. Refused "
            "when an open line points at the anchor or at anything under it: the section a "
            "live pointer names is `ship`'s to remove, and this verb's job is the orphan."
        ),
    )
    section_drop.add_argument("anchor", help="the anchor, e.g. RK9")
    section_drop.add_argument("--role", default="improvements", help="which prose file")
    section_drop.add_argument("--json", action="store_true", help=_JSON_HELP)
    section_drop.set_defaults(handler=_section_drop)

    block_parser = subcommands.add_parser(
        "block",
        help="say what the blocks are, and declare one no other write will invent for you",
        description=(
            "A block is declared by a heading and by nothing else, so every write refuses "
            "an undeclared one — and the guard denies the hand-edit that would declare it. "
            "Both refusals are right and the pair is a deadlock; this is the key. `list` is "
            "the read the other four assume has happened: which labels exist to file under."
        ),
    )
    block_actions = block_parser.add_subparsers(dest="action", required=True)

    # First of the five, because it is the one called before the other four (RK1188): the
    # question `add --block <x>` asks and nothing answered, which sent the author to grep the
    # file the hook exists to keep hands off.
    block_list = block_actions.add_parser(
        "list",
        help="print every declared block with its title and open count — call it before `add`",
        description=(
            "Where a task may go, at the moment one is placed. `add --block <x>` is the "
            "first flag on the first write of any new task and nothing said what `<x>` "
            "could be: `stats` prints letters and counts and never a title, `list --block` "
            "and `delivered <block>` both demand the letter they cannot enumerate. In file "
            "order, because a reader takes the sequence for the shape of the plan. A label "
            "the roadmap has lost keeps its ledger heading and is named as such — that is "
            "the row an `add` still refuses, and `block add` re-declares it."
        ),
    )
    block_list.add_argument(
        "--json", action="store_true", help="the rows, with every file each label is in"
    )
    block_list.set_defaults(handler=_block_list, reads_only=True)

    block_add = block_actions.add_parser(
        "add",
        help="write the heading into every governed file already organised by blocks",
        description=(
            "The label and the title are yours; everything else is derived per file. It "
            "goes after the last block's subtree — never at the end, where the roadmap's "
            "Non-goals live — or after the block `--after` names, which is a neighbour and "
            "not an index, so each file places it after its own copy of that heading. It is "
            "spelled at the level and with the separator that file's own first block heading "
            "uses. All of the files, or none of them."
        ),
    )
    block_add.add_argument("label", help="the block label, e.g. G")
    block_add.add_argument("--title", required=True, help="what the block is for")
    block_add.add_argument(
        "--after",
        help=(
            "open it after this block instead of last, e.g. C; refused where a file that "
            "wants the heading declares no such neighbour"
        ),
    )
    block_add.add_argument(
        "--organise",
        action="append",
        default=[],
        metavar="ROLE",
        help=(
            "also write the first block heading into this file, e.g. changelog; a file "
            "organised by nothing is skipped without it, and every ship there refuses"
        ),
    )
    block_add.add_argument("--json", action="store_true", help=_JSON_HELP)
    block_add.set_defaults(handler=_block_add)

    block_amend = block_actions.add_parser(
        "amend",
        help="give a declared block's heading new words, keeping its label and its work",
        description=(
            "The words on a heading the other three cannot change. `drop` plus `add` was the "
            "repair and it is refused the moment anything is filed under the label, so a "
            "title was write-once from the first `add` on. Narrow: the label is the identity "
            "and does not move, the subtree is untouched, and each file keeps its own level "
            "and separator. Every file that declares the label or none — a title corrected "
            "in one and left in another is the defect this closes."
        ),
    )
    block_amend.add_argument("label", help="the block label, e.g. G")
    block_amend.add_argument("--title", required=True, help="the words it should read")
    block_amend.add_argument("--json", action="store_true", help=_JSON_HELP)
    block_amend.set_defaults(handler=_block_amend)

    block_drop = block_actions.add_parser(
        "drop",
        help="remove the heading from every file where it stands over nothing",
        description=(
            "The inverse, and narrow in the one way that matters: a heading over work is "
            "not an empty heading. It is removed only where its whole subtree is blank, "
            "and refused by name where anything is filed under the label — open lines, "
            "paused ones, rationale sections. The ledger is the exception, left alone and "
            "said so, because history keeps the heading it was filed under."
        ),
    )
    block_drop.add_argument("label", help="the block label, e.g. G")
    block_drop.add_argument(
        "--prose",
        action="store_true",
        help="take the heading's note with it — loose prose only, never work",
    )
    block_drop.add_argument("--json", action="store_true", help=_JSON_HELP)
    block_drop.set_defaults(handler=_block_drop)

    block_merge = block_actions.add_parser(
        "merge",
        help="fold a label's duplicate headings into the first, moving the entries",
        description=(
            "The key RK391 named. Two headings under one label is a state the gate reports "
            "and every write refuses with `merge the two regions by hand` — which the guard "
            "denies. This is that merge, done by the tool: the first heading stays, every "
            "later one's entries move under it, and the emptied duplicates go. The ledger is "
            "included, not skipped, because history stays under a heading of the same label. "
            "All of the files, or none of them. A nested section is `section move`'s to place "
            "and refused here; loose prose is dropped only under --prose."
        ),
    )
    block_merge.add_argument("label", help="the block label, e.g. B")
    block_merge.add_argument(
        "--prose",
        action="store_true",
        help="drop a duplicate heading's loose prose as it is folded — never an entry",
    )
    block_merge.add_argument("--json", action="store_true", help=_JSON_HELP)
    block_merge.set_defaults(handler=_block_merge)

    scope_parser = subcommands.add_parser(
        "non-goal",
        help="write the roadmap's other bullet: a constraint, not a task",
        description=(
            "The one content of the roadmap that is not a task line, and until RK70 the one "
            "thing nothing governed: `Edit` denied and offered five commands that all write "
            "task lines, `lint` said nothing because a bullet with no marker is prose, and "
            "`sed` through `Bash` was the route left. Opt in with `[non_goals]`."
        ),
    )
    # Three actions, two of which write. `list` is here rather than as the top-level
    # `non-goals` its design named (RK69): one noun with three verbs, because `non-goal` and
    # `non-goals` are two addresses for one list and a near-twin is a command typed wrong.
    constraints = scope_parser.add_subparsers(dest="action", required=True)

    scope_add = constraints.add_parser(
        "add",
        help="insert one non-goal under the heading, filled to the prose width",
        description=(
            "Compose, validate and insert one non-goal. Addressed by its lead — unique and "
            "checked — because an id would buy a lifecycle for a list of eight lines that "
            "changes once a year. No marker, no dep and no pointer: a constraint has no "
            "status to state. It **opens the list** where the roadmap has no heading, as "
            "`criterion add` and `priority add` open theirs, and says so in the answer."
        ),
    )
    scope_add.add_argument(
        "--lead",
        required=True,
        help="what is not built — the bolded head a brief prints and a duplicate is judged on",
    )
    scope_add.add_argument(
        "--why",
        required=True,
        help="the reason it is not, in this file's own limit" + _PIPE,
    )
    scope_add.add_argument(
        "--json", action="store_true", help="the bullet, with the file and line it landed on"
    )
    scope_add.set_defaults(
        handler=_non_goal_add, reads_stdin=(Prose(dest="why", omitted=False),)
    )

    scope_amend = constraints.add_parser(
        "amend",
        help="rewrite one non-goal's reason where it already sits",
        description=(
            "Correct a constraint's reason in place, keeping the bullet's position. The door "
            "`record amend` and `section amend` already are one grammar over: without it the "
            "only route was drop-and-re-add, and `add` inserts after the last bullet — so a "
            "constraint that sat fifth of eight moved to eighth, and a reviewer read a "
            "deletion where a word changed. The lead is not a field: it is the address, so a "
            "changed one is a `drop` and an `add`."
        ),
    )
    scope_amend.add_argument(
        "lead", help="the lead, as the file reads it; the trailing stop and case do not matter"
    )
    scope_amend.add_argument(
        "--why", required=True, help="the corrected reason, in this file's own limit" + _PIPE
    )
    scope_amend.add_argument("--json", action="store_true", help=_JSON_HELP)
    scope_amend.set_defaults(
        handler=_non_goal_amend, reads_stdin=(Prose(dest="why", omitted=False),)
    )

    scope_list = constraints.add_parser(
        "list",
        help="print what may not be proposed at all — call it before `add`",
        description=(
            "The list that binds an `add`, at the moment one is *proposed* rather than the "
            "moment a task starts: until RK69 only `brief <id>` printed it, so the rule was "
            "carried by a sentence in a file. Presence, not enforcement — whether a proposal "
            "violates a constraint is a judgement about meaning, and this tool has no model "
            "(L4). An ungoverned list prints and says so, and is never refused."
        ),
    )
    scope_list.add_argument(
        "--json",
        action="store_true",
        help="the leads and each one's reason, with the file and what was left",
    )
    scope_list.add_argument(
        "--all",
        action="store_true",
        help="every non-goal, where the listing stops at twelve (--json always carries them)",
    )
    withheld(
        scope_list,
        all="the served tool answers in --json, which carries every non-goal already, so the flag would change nothing a caller there reads (RK1710)",
    )
    scope_list.set_defaults(handler=_non_goal_list, reads_only=True)

    scope_drop = constraints.add_parser(
        "drop",
        help="remove the non-goal a lead addresses, wrapped lines included",
        description=(
            "Delete one non-goal whole. The half a correction needs: a lead is the address, "
            "so a constraint whose lead changes is one retired and one written rather than an "
            "edit to an address. Where two bullets carry one lead the later goes, which makes "
            "this the door for `lint`'s non-goal.duplicate as well."
        ),
    )
    scope_drop.add_argument(
        "lead", help="the lead, as the file reads it; the trailing stop and case do not matter"
    )
    scope_drop.add_argument("--json", action="store_true", help=_JSON_HELP)
    scope_drop.set_defaults(handler=_non_goal_drop)

    criterion_parser = subcommands.add_parser(
        "criterion",
        help="what must be true for a block to be finished — the non-goal's positive twin",
        description=(
            "The roadmap's third list. A non-goal says what is not built; nothing said what "
            "would make a block done, so the only test left was a line count reaching zero — "
            "measured where a block was declared closed and reopened six times. One list per "
            "block, addressed by its lead, under a `## Done when — Block X` heading `ship` "
            "never touches. Opt in with `[criteria]`."
        ),
    )
    # Four actions and the same shape as `non-goal`'s three, `list` included for that verb's
    # reason: one noun with its verbs, because `criterion` and `criteria` are two addresses for
    # one list and a near-twin is a command typed wrong.
    criteria_actions = criterion_parser.add_subparsers(dest="action", required=True)

    criterion_add = criteria_actions.add_parser(
        "add",
        help="insert one criterion under its block's heading, filled to the prose width",
        description=(
            "Compose, validate and insert one criterion, addressed by its lead within its "
            "block. It **opens the block's list** where there is none, as `priority add` "
            "writes its own heading — but never the block: a label the roadmap does not "
            "declare is refused, so a typo opens nothing."
        ),
    )
    # RK1268. Exactly one address, and both flags optional to argparse: the choice is declared
    # below and enforced by `_one_answer` for both surfaces — a required mutually exclusive
    # group answers on the command line and says nothing over MCP, where both fields exist and
    # either can arrive.
    criterion_add.add_argument("--block", help="the block label this finishes, e.g. B")
    criterion_add.add_argument("--task", help="the id this finishes, e.g. RK42")
    criterion_add.add_argument(
        "--lead",
        required=True,
        help="what must be true — the bolded head a brief prints, unique in its list",
    )
    criterion_add.add_argument(
        "--why",
        required=True,
        help="how it is checked, in this file's own limit" + _PIPE,
    )
    criterion_add.add_argument(
        "--json",
        action="store_true",
        help="the bullet, with the file and line it landed on",
    )
    _one_list(
        criterion_add,
        required=(
            "`add` writes the bullet, so there is no lead on file yet for an omitted address "
            "to be looked up from"
        ),
    )
    criterion_add.set_defaults(
        handler=_criterion_add, reads_stdin=(Prose(dest="why", omitted=False),)
    )

    criterion_amend = criteria_actions.add_parser(
        "amend",
        help="rewrite one criterion's reason where it already sits",
        description=(
            "Correct a criterion's reason where it sits. `add` appends, so drop-and-re-add "
            "moves a line in a list read as the shape of what finishing means. The lead is "
            "not a field — it is the address, so a changed one is a `drop` and an `add`."
        ),
    )
    criterion_amend.add_argument(
        "lead", help="the lead, as the file reads it; the trailing stop and case do not matter"
    )
    criterion_amend.add_argument(
        "--block",
        help="which block's list it is in (default: the one that carries the lead)",
    )
    criterion_amend.add_argument("--task", help="which task's list it is in, by id")
    criterion_amend.add_argument(
        "--why", required=True, help="the corrected reason, in this file's own limit" + _PIPE
    )
    criterion_amend.add_argument("--json", action="store_true", help=_JSON_HELP)
    _one_list(criterion_amend)
    criterion_amend.set_defaults(
        handler=_criterion_amend, reads_stdin=(Prose(dest="why", omitted=False),)
    )

    criterion_list = criteria_actions.add_parser(
        "list",
        help="what would finish a block — one block's list, or every one declared",
        description=(
            "Print what a block has to satisfy. Presence, not enforcement — whether the work "
            "satisfies a criterion is a judgement this tool has no model for (L4). Never "
            "refused, and it says which empty it found: ungoverned, unasked, or all dropped."
        ),
    )
    criterion_list.add_argument(
        "--block", help="one block's list (default: everything that declares one)"
    )
    criterion_list.add_argument("--task", help="one task's list, by id")
    criterion_list.add_argument(
        "--json", action="store_true", help="the criteria, with the file and their lines"
    )
    _one_list(criterion_list)
    criterion_list.set_defaults(handler=_criterion_list, reads_only=True)

    criterion_drop = criteria_actions.add_parser(
        "drop",
        help="remove the criterion a lead addresses, wrapped lines included",
        description=(
            "Delete one criterion whole — the half a changed lead needs, the lead being the "
            "address. The heading stays: a block whose criteria all went is one somebody "
            "asked the question about, which is not a block nobody asked."
        ),
    )
    criterion_drop.add_argument(
        "lead", help="the lead, as the file reads it; the trailing stop and case do not matter"
    )
    criterion_drop.add_argument(
        "--block",
        help="which block's list it is in (default: the one that carries the lead)",
    )
    criterion_drop.add_argument("--task", help="which task's list it is in, by id")
    criterion_drop.add_argument("--json", action="store_true", help=_JSON_HELP)
    _one_list(criterion_drop)
    criterion_drop.set_defaults(handler=_criterion_drop)

    queue_parser = subcommands.add_parser(
        "priority",
        help="the order that outranks the id order, in the file the plan lives in",
        description=(
            "The one tier of `pick` a project declares rather than derives, moved out of "
            "`roadkeep.toml` and into a `## Priority` section of the roadmap (RK325). Every "
            "token in it names work, and work leaves — so unlike the prefix, the paths and "
            "the limits, the queue stops being true by itself, and the config was the one "
            "file nothing governs. The section wins wherever both are declared."
        ),
    )
    # Three verbs under one noun, for the reason `non-goal` has three (RK69): `priority` and
    # `priorities` are two addresses for one list, and a near-twin is a command typed wrong.
    ordering = queue_parser.add_subparsers(dest="action", required=True)

    queue_add = ordering.add_parser(
        "add",
        help="put a token in the queue — an id, or 'Block X'",
        description=(
            "Insert one entry under the priority heading. Appended by default, because a "
            "queue grows at the end and 'everything new is most urgent' is the order nobody "
            "meant; --first and --after are the two places that are not the end, and moving "
            "work up the order is the act the config file made unavailable."
        ),
    )
    queue_add.add_argument("token", help="an id of this project, or 'Block X'")
    placement = queue_add.add_mutually_exclusive_group()
    placement.add_argument(
        "--first", action="store_true", help="ahead of everything already queued"
    )
    placement.add_argument(
        "--after", metavar="TOKEN", help="directly after this entry, which must be queued"
    )
    queue_add.add_argument(
        "--json", action="store_true", help="the entry, its place in the order, and the line"
    )
    queue_add.set_defaults(handler=_priority_add)

    queue_list = ordering.add_parser(
        "list",
        help="the order as it stands, and which file declared it",
        description=(
            "The queue `pick` applies, in order, with the file it came from — because a "
            "project that wrote a section and is still being ordered by its config has a "
            "fact to learn and no other way to learn it, so an unordered one prints and "
            "says so."
        ),
    )
    queue_list.add_argument("--json", action="store_true", help=_JSON_HELP)
    queue_list.set_defaults(handler=_priority_list, reads_only=True)

    queue_drop = ordering.add_parser(
        "drop",
        help="take a token out of the queue",
        description=(
            "Delete one entry. There is no correction verb between the two: an entry carries "
            "a token and nothing else, so a token that changed is a different entry and a "
            "move is a drop and an insert."
        ),
    )
    queue_drop.add_argument("token", help="the entry to remove, as the file spells it")
    queue_drop.add_argument("--json", action="store_true", help=_JSON_HELP)
    queue_drop.set_defaults(handler=_priority_drop)

    # The third verb, and the one that exists because the other two could not be reached
    # (RK427): a project whose queue is still `roadkeep.toml`'s was reported a defect by the
    # gate and refused by both doors, which had never opened that file.
    queue_migrate = ordering.add_parser(
        "migrate",
        help="move roadkeep.toml's queue into the roadmap, where every queue verb reaches it",
        description=(
            "RK325 moved the queue into the roadmap and the gate still reads the old "
            "declaration, which is right — a project that has not migrated has a real "
            "order. This is the door between them. The config line is left alone, because "
            "nothing here writes `roadkeep.toml`: the section wins from the moment this "
            "returns, and `lint` names the leftover as `priority.config`."
        ),
    )
    queue_migrate.add_argument("--json", action="store_true", help=_JSON_HELP)
    queue_migrate.set_defaults(handler=_priority_migrate)

    refs_parser = subcommands.add_parser(
        "refs",
        help="declare the namespace a prose file's outline lives in, carrying its citations",
        description=(
            "Write `[refs] <role>` and re-address that file's own citations in the same "
            "transaction (RK1168). Declaring the key alone re-addresses every heading at once "
            "and carries none of the prose citing them: measured on one adoption, 7 citations "
            "dangled and 21 kept resolving into the other prose file's section of the same "
            "address, where nothing reports them. Both writes land or neither does. Only a "
            "declaration: a role that already has a namespace is a re-addressing, whose "
            "citations carry the old prefix and whose answer is a different transaction."
        ),
    )
    refs_parser.add_argument("role", help="the prose role, e.g. strategy")
    refs_parser.add_argument(
        "--as",
        dest="namespace",
        required=True,
        metavar="NS",
        help="the namespace, e.g. S — the letters before the colon of an address like S:I.2",
    )
    refs_parser.add_argument("--json", action="store_true", help=_JSON_HELP)
    refs_parser.set_defaults(handler=_refs)

