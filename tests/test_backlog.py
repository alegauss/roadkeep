"""Resolving deps, and the four answers to "is it done?" (RK28).

The claim under test is that **unresolvable is not the same as open**. Every other
assertion here exists to keep that one honest: a block dep resolves, a range dep
resolves, an id-shaped mistake is reported, and only genuine outside work is called
unresolvable — otherwise the distinction would just be a label on everything the
parser found difficult.

The dep kinds are the ones the live backlogs write. `Block P` is Shio's, `T451–T457`
and `real design partners` are Turing's; none of the three was invented here.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import corpora
from roadkeep.backlog import (
    _SATISFIES,
    Backlog,
    DepStatus,
    Readiness,
    Stage,
    id_order,
    number_of,
)
from roadkeep.cli import EXIT_OK, EXIT_USAGE, main
from roadkeep.config import Config
from roadkeep.kernel.document import Document
from roadkeep.kernel.schema import DESIGNED, SHIPPED, Dep, DepKind, Schema

HERE = Path(__file__).resolve().parents[1]


def write_project(
    tmp_path: Path, roadmap: str, changelog: str = "", deferred: str | None = None
) -> Config:
    store = 'deferred = "DEFERRED.md"\n' if deferred is not None else ""
    (tmp_path / "roadkeep.toml").write_text(
        'prefix = "RK"\n[files]\nroadmap = "ROADMAP.md"\nchangelog = "CHANGELOG.md"\n'
        + store,
        encoding="utf-8",
    )
    (tmp_path / "ROADMAP.md").write_text(roadmap, encoding="utf-8")
    (tmp_path / "CHANGELOG.md").write_text(changelog, encoding="utf-8")
    if deferred is not None:
        (tmp_path / "DEFERRED.md").write_text(deferred, encoding="utf-8")
    return Config.discover(tmp_path)


def line(task_id: str, deps: str, block: str = "A") -> str:
    return (
        f"- {DESIGNED} **{task_id}** (deps: {deps}) **A symptom** "
        f"— a reason. → §{task_id}\n"
    )


def shipped(task_id: str) -> str:
    return f"- {SHIPPED} **{task_id}** **A symptom** — a reason.\n"


def paused(task_id: str) -> str:
    return f"- ⏸ **{task_id}** (deps: —) **A symptom** — set aside: waiting. → §{task_id}\n"


# -- classification ----------------------------------------------------------


@pytest.mark.parametrize(
    ("token", "kind"),
    [
        ("RK5", DepKind.TASK),
        ("Block P", DepKind.BLOCK),
        ("Block BJ", DepKind.BLOCK),
        ("RK451–RK457", DepKind.RANGE),
        ("RK451–457", DepKind.RANGE),
        ("RK451-457", DepKind.RANGE),
        ("real design partners", DepKind.EXTERNAL),
        ("upstream review", DepKind.EXTERNAL),
        # Mistakes must not hide as external work, or a typo becomes a permanent
        # blocker nobody can see.
        ("RK007", DepKind.TASK),
        ("RK9x", DepKind.TASK),
        ("SH341", DepKind.TASK),
        # A descending range is not a range; it falls through to external, so the
        # schema reports it (see the next test) instead of the resolver claiming
        # nothing here can ever satisfy it.
        ("RK457–RK451", DepKind.EXTERNAL),
    ],
)
def test_a_dep_is_classified_by_what_it_names(token, kind):
    assert Schema().classify_dep(Dep(token)) == kind


def test_only_an_id_shaped_mistake_is_a_format_violation():
    schema = Schema()
    assert schema.validate(_task(deps=("Block P", "real design partners"))) == ()
    codes = {v.code for v in schema.validate(_task(deps=("RK007",)))}
    assert codes == {"deps.format"}


def test_a_range_that_does_not_ascend_is_reported_rather_than_called_external():
    codes = {v.code for v in Schema().validate(_task(deps=("RK457–RK451",)))}
    assert codes == {"deps.range"}


def test_free_text_naming_this_projects_ids_is_reported_rather_than_called_external():
    # The measured case (RK389): `--dep "RK5 + RK7"` matched no arm but the last, so a line
    # blocked on two real ids — one of them already shipped — read as blocked forever on work
    # that does not exist, and only a separate `deps` call ever said so.
    found = Schema().validate(_task(deps=("RK5 + RK7",)))
    assert {v.code for v in found} == {"deps.compound"}
    assert "RK5 and RK7" in found[0].message


def test_one_id_buried_in_prose_is_the_same_mistake_told_in_the_singular():
    found = Schema().validate(_task(deps=("the rewrite after RK5",)))
    assert {v.code for v in found} == {"deps.compound"}
    assert "names RK5 of this project" in found[0].message
    assert "its own dep" in found[0].message


def test_external_work_that_names_no_id_of_this_project_stays_external():
    # The arm this must not close. Turing's T902 waits on `roadkeep RK378 + RK377`, which is
    # another project's backlog — ids, but not *these* ids, and the whole point of free text.
    schema = Schema()
    assert schema.validate(_task(deps=("roadkeep T378 + T377",))) == ()
    assert schema.validate(_task(deps=("upstream review",))) == ()
    # And an id is bounded on both sides: `RK55` is one id, not `RK5` inside a longer word.
    assert schema.ids_named("RK55") == ("RK55",)


def _task(**over):
    from roadkeep.kernel.schema import Task

    fields = dict(
        id="RK9",
        status=DESIGNED,
        block="A",
        symptom="A symptom",
        why="a reason.",
        deps=(),
        ref="RK9",
    )
    fields.update(over)
    return Task(**fields)


# -- resolution --------------------------------------------------------------


def test_a_task_dep_resolves_against_both_files(tmp_path):
    config = write_project(
        tmp_path,
        "## Block A — The model\n" + line("RK9", "RK1 ✅, RK5") + line("RK5", "—"),
        "## Block A — The model\n" + shipped("RK1"),
    )
    backlog = Backlog.load(config)
    statuses = {r.dep.id: r.status for r in backlog.resolve(backlog.entry("RK9").task)}
    assert statuses == {"RK1": DepStatus.SHIPPED, "RK5": DepStatus.OPEN}


def test_an_id_that_exists_in_neither_file_is_unknown_not_open(tmp_path):
    config = write_project(tmp_path, "## Block A — The model\n" + line("RK9", "RK77"))
    backlog = Backlog.load(config)
    (resolution,) = backlog.resolve(backlog.entry("RK9").task)
    assert resolution.status is DepStatus.UNKNOWN
    assert "neither" in resolution.detail


def test_a_block_dep_resolves_against_that_blocks_open_tasks(tmp_path):
    config = write_project(
        tmp_path,
        "## Block A — The model\n"
        + line("RK9", "Block B")
        + "## Block B — Authoring\n"
        + line("RK5", "—", block="B"),
    )
    backlog = Backlog.load(config)
    (resolution,) = backlog.resolve(backlog.entry("RK9").task)
    assert resolution.kind is DepKind.BLOCK
    assert resolution.status is DepStatus.OPEN
    assert "RK5" in resolution.detail


def test_a_collective_dep_expands_to_the_open_tasks_it_names(tmp_path):
    # One answer, two callers (RK35): the graph would otherwise walk into a dep it treats
    # as opaque, and the gate says out loud what one token costs a reader counting deps.
    config = write_project(
        tmp_path,
        "## Block A — The model\n"
        + line("RK9", "Block B")
        + line("RK10", "RK20–RK30")
        + line("RK25", "—")
        + "## Block B — Authoring\n"
        + line("RK5", "—", block="B")
        + line("RK6", "—", block="B"),
    )
    backlog = Backlog.load(config)
    assert backlog.expand(Dep("Block B")) == ("RK5", "RK6")
    assert backlog.expand(Dep("RK20–RK30")) == ("RK25",)
    # A task and something outside the backlog name no members, rather than themselves.
    assert backlog.expand(Dep("RK5")) == ()
    assert backlog.expand(Dep("real design partners")) == ()


def test_a_heading_written_before_its_first_line_does_not_satisfy_the_dep(tmp_path):
    """The checkmark beside a blocker nobody had filed (RK432).

    A heading proves the label was declared and nothing more — `block add` writes one into
    every organised file at declaration time — so "declared and nothing open" was two
    states, and reading the second as completion offered RK9 as ready against work that
    does not exist. What lifts it is a first `add` under the label, which is why the
    dependent is `blocked-outside` and not `blocked`.
    """
    config = write_project(
        tmp_path, "## Block A — The model\n" + line("RK9", "Block B") + "## Block B — Authoring\n"
    )
    backlog = Backlog.load(config)
    (resolution,) = backlog.resolve(backlog.entry("RK9").task)
    assert resolution.status is DepStatus.UNRESOLVABLE
    assert not resolution.satisfied
    assert "is empty" in resolution.detail
    assert backlog.readiness(backlog.entry("RK9").task) is Readiness.OUTSIDE


def test_the_answer_a_block_dep_gets_is_the_stage_the_block_is_in(tmp_path):
    """One waiter per stage, and the mapping is the whole of what a block dep resolves to.

    The resolver had grown its own copy of the walk :class:`Standing` makes, two settled
    answers short (RK432). `empty` and `unknown` share a status because the question a
    status settles is whether waiting is over, and under neither label is there work to
    wait for; which of the two it is stays on the line, the detail being the standing's own
    sentence. A sixth status would hand `pick` a new word for a decision it already makes.
    """
    config = write_project(
        tmp_path,
        "## Block A — The model\n"
        + line("RK1", "Block A")
        + line("RK2", "Block B")
        + line("RK3", "Block C")
        + line("RK4", "Block D")
        + line("RK5", "Block Z")
        + "## Block C — Query\n## Block D — The gate\n",
        "## Block B — Authoring\n" + shipped("RK8") + "## Block C — Query\n",
        "## Block C — Query\n" + paused("RK7"),
    )
    backlog = Backlog.load(config)
    resolved = {
        task_id: backlog.resolve(backlog.entry(task_id).task)[0]
        for task_id in ("RK1", "RK2", "RK3", "RK4", "RK5")
    }
    assert {task_id: r.status for task_id, r in resolved.items()} == {
        "RK1": DepStatus.OPEN,  # live — the five waiters are themselves under Block A
        "RK2": DepStatus.SHIPPED,  # finished — the ledger files one under it
        "RK3": DepStatus.DEFERRED,  # paused — the store holds one and nothing is open
        "RK4": DepStatus.UNRESOLVABLE,  # empty — a heading and no line anywhere
        "RK5": DepStatus.UNRESOLVABLE,  # unknown — no heading declares it at all
    }
    # The detail is the standing's sentence and not a second spelling of it, which is what
    # keeps `deps`, `brief` and `list` answering one block in one set of words (RK429).
    assert resolved["RK4"].detail == backlog.standing("D").sentence
    assert backlog.readiness(backlog.entry("RK3").task) is Readiness.PAUSED


def test_a_block_the_ledger_finished_and_the_store_still_holds_is_paused(tmp_path):
    # Paused outranks recorded in `Standing.of`, and the resolver inherits that ranking
    # rather than restating it (RK432): a block that shipped two lines and set a third
    # aside is not done, and the dependent is `blocked-paused` — a decision away, not a
    # ship away.
    config = write_project(
        tmp_path,
        "## Block A — The model\n" + line("RK9", "Block B") + "## Block B — Authoring\n",
        "## Block B — Authoring\n" + shipped("RK1") + shipped("RK2"),
        "## Block B — Authoring\n" + paused("RK3"),
    )
    backlog = Backlog.load(config)
    (resolution,) = backlog.resolve(backlog.entry("RK9").task)
    assert resolution.status is DepStatus.DEFERRED
    assert "1 set aside" in resolution.detail
    assert backlog.readiness(backlog.entry("RK9").task) is Readiness.PAUSED


def test_every_settled_stage_has_an_answer(tmp_path):
    # A stage nobody mapped must fail a test rather than raise a `KeyError` out of a
    # resolver every query calls, which is the only thing that makes "a table a reader can
    # check for totality" true of a machine too.
    assert set(_SATISFIES) | {Stage.LIVE} == set(Stage)


def test_a_block_declared_only_by_the_ledger_still_resolves(tmp_path):
    # The last task of a block ships, its roadmap heading goes, and the dep must not
    # flip from satisfied to unresolvable because the file it emptied stopped saying
    # the block ever existed.
    config = write_project(
        tmp_path,
        "## Block A — The model\n" + line("RK9", "Block B"),
        "## Block B — Authoring\n" + shipped("RK5"),
    )
    backlog = Backlog.load(config)
    (resolution,) = backlog.resolve(backlog.entry("RK9").task)
    assert resolution.status is DepStatus.SHIPPED
    assert backlog.declared_blocks() == {"A", "B"}


def test_a_range_dep_resolves_against_the_ids_inside_it(tmp_path):
    config = write_project(
        tmp_path,
        "## Block A — The model\n"
        + line("RK9", "RK20–RK30")
        + line("RK25", "—")
        + line("RK40", "—"),
    )
    backlog = Backlog.load(config)
    (resolution,) = backlog.resolve(backlog.entry("RK9").task)
    assert resolution.kind is DepKind.RANGE
    assert resolution.status is DepStatus.OPEN
    assert "RK25" in resolution.detail and "RK40" not in resolution.detail


def test_a_range_with_no_open_members_is_satisfied_not_unknown(tmp_path):
    # Ids are non-contiguous by design, so "nothing open in RK20–RK30" is an answer
    # and not a gap: Turing's T477 waits on T451–T457, all of which have shipped.
    config = write_project(tmp_path, "## Block A — The model\n" + line("RK9", "RK20–RK30"))
    backlog = Backlog.load(config)
    (resolution,) = backlog.resolve(backlog.entry("RK9").task)
    assert resolution.status is DepStatus.SHIPPED


# -- what became of a label (RK429) ------------------------------------------


def test_the_four_states_a_label_can_be_in(tmp_path):
    """One reader, because three commands were about to compose this three times.

    The discriminator between `finished` and `empty` is **entries under the label**, not
    the heading: `block add` writes the heading into every organised file the moment the
    label is declared, so a heading in the ledger proves only that somebody declared it.
    """
    config = write_project(
        tmp_path,
        "## Block A — The model\n"
        + line("RK9", "—")
        + "\n## Block B — Authoring\n"
        + "\n## Block C — Query\n",
        "## Block B — Authoring\n" + shipped("RK1") + "\n## Block C — Query\n",
    )
    backlog = Backlog.load(config)
    states = {label: backlog.standing(label).stage for label in "ABCZ"}
    assert states == {
        "A": Stage.LIVE,
        # Declared in both files and filed under in the ledger: done.
        "B": Stage.FINISHED,
        # Declared in both files and filed under in neither — the heading is what
        # `block add` wrote, and it is the fact this must not read as completion.
        "C": Stage.EMPTY,
        "Z": Stage.UNKNOWN,
    }
    assert backlog.standing("B").recorded == 1
    assert backlog.standing("A").open == 1


def test_every_count_is_taken_whatever_the_state_turned_out_to_be(tmp_path):
    # An early return once made `recorded` read 0 for a live block the ledger files
    # entries under — a field only true in the branch that needed it, which is a payload
    # a caller reads wrongly exactly once.
    config = write_project(
        tmp_path,
        "## Block A — The model\n" + line("RK9", "—"),
        "## Block A — The model\n" + shipped("RK1") + shipped("RK2"),
    )
    standing = Backlog.load(config).standing("A")
    assert standing.stage is Stage.LIVE
    assert (standing.open, standing.recorded, standing.paused) == (1, 2, 0)


def test_a_ledger_that_only_retired_work_still_had_the_last_word(tmp_path):
    # `recorded` and not `shipped`: a retirement is filed in the ledger too, so the claim
    # `finished` makes is that the ledger has the last word — not that anything shipped.
    config = write_project(
        tmp_path,
        "## Block A — The model\n",
        f"## Block A — The model\n- 🗑 **RK1** **A symptom** — nobody will do it.\n",
    )
    standing = Backlog.load(config).standing("A")
    assert (standing.stage, standing.recorded) == (Stage.FINISHED, 1)


def test_a_block_whose_lines_were_all_set_aside_is_neither_of_the_two(tmp_path):
    """The state the first cut of this read as `empty`, in a sentence that was false.

    A deferred line is work: it keeps its id, its deps and its design, and a `resume`
    brings it back (RK92). Calling that block empty says nothing was ever filed under it,
    which the store on disk contradicts — and calling it finished is worse.
    """
    (tmp_path / "roadkeep.toml").write_text(
        'prefix = "RK"\n[files]\nroadmap = "ROADMAP.md"\n'
        'changelog = "CHANGELOG.md"\ndeferred = "DEFERRED.md"\n',
        encoding="utf-8",
    )
    (tmp_path / "ROADMAP.md").write_text("## Block A — The model\n", encoding="utf-8")
    (tmp_path / "CHANGELOG.md").write_text(
        "## Block A — The model\n" + shipped("RK1"), encoding="utf-8"
    )
    (tmp_path / "DEFERRED.md").write_text(
        "## Block A — The model\n"
        "- ⏸ **RK2** (deps: —) **A symptom** — set aside: waiting. → §RK2\n",
        encoding="utf-8",
    )
    standing = Backlog.load(Config.discover(tmp_path)).standing("A")
    # Paused outranks the ledger: a block that shipped one line and set the other aside
    # is not finished, and that is the fact a `resume` would change.
    assert standing.stage is Stage.PAUSED
    assert (standing.paused, standing.recorded) == (1, 1)
    assert "1 set aside" in standing.sentence


def test_a_dep_on_a_ruled_out_finding_is_unresolvable_and_names_the_premise(tmp_path):
    """RK1656. `Backlog.resolve` read three files, so a dep naming a dismissal was
    `deps.unknown` — *in neither the roadmap nor the changelog, so nothing can say whether it
    is done* — about a store that says precisely what was decided.

    **Unresolvable and not deferred**, which is the answer RK92's fifth status does not give:
    a pause is revivable and `resume` is its door, and a dismissal is a finding this project
    decided not to file, so nothing the roadmap holds open satisfies a dep on one. The
    sentence carries the **premise**, which is what a retirement's cannot: the claim whose
    breaking is what a `reopen` needs, so the dependent's reader is told what would change.
    """
    (tmp_path / "roadkeep.toml").write_text(
        'prefix = "RK"\n[files]\nroadmap = "ROADMAP.md"\n'
        'changelog = "CHANGELOG.md"\ndismissed = "DISMISSED.md"\n',
        encoding="utf-8",
    )
    (tmp_path / "ROADMAP.md").write_text(
        "## Block A — The model\n" + line("RK9", "RK2"), encoding="utf-8"
    )
    (tmp_path / "CHANGELOG.md").write_text("## Block A — The model\n", encoding="utf-8")
    (tmp_path / "DISMISSED.md").write_text(
        "## Block A — The model\n"
        "- 🚫 **RK2** **A finding traced and left alone** — "
        "holds while (the caller validates first): the path is unreachable.\n",
        encoding="utf-8",
    )
    backlog = Backlog.load(Config.discover(tmp_path))
    (resolution,) = backlog.resolve(backlog.entry("RK9").task)
    assert resolution.status is DepStatus.UNRESOLVABLE
    assert "ruled out" in resolution.detail
    assert "the caller validates first" in resolution.detail, "the premise, which is the half"
    # And the line is blocked in the sense nothing open lifts, which is what keeps `pick`
    # from offering it: a `ship` of anything the roadmap holds changes nothing here.
    assert backlog.readiness(backlog.entry("RK9").task) is Readiness.OUTSIDE


def test_the_sentence_each_state_answers_with(tmp_path):
    # Spelled verbatim once, here, where it is written. Every other test asserts the word
    # or the distinguishing prefix, so a reword is one edit rather than four.
    config = write_project(
        tmp_path,
        "## Block A — The model\n" + line("RK9", "—") + "\n## Block C — Query\n",
        "## Block A — The model\n" + shipped("RK1") + "\n## Block B — Authoring\n"
        + shipped("RK2"),
    )
    backlog = Backlog.load(config)
    said = {label: backlog.standing(label).sentence for label in "ABCZ"}
    assert said == {
        "A": "Block A has 1 open",
        "B": "Block B is finished: nothing open, and the ledger records 1 filed under it",
        "C": "Block C is empty: the heading is declared and no task line is filed under it",
        "Z": "no heading declares Block Z",
    }
    # Only three of them explain an empty answer: `live` was emptied by a filter and
    # `unknown` is already refused in every surface's own words.
    settled = {label: backlog.standing(label).settled for label in "ABCZ"}
    assert settled == {"A": False, "B": True, "C": True, "Z": False}


def test_the_sentence_is_spelled_once_and_names_the_project_word(tmp_path):
    # `heading_word` is configurable (RK75), so a report saying "Block G" on a project
    # whose headings all say "Track" names nothing its author wrote.
    (tmp_path / "roadkeep.toml").write_text(
        'prefix = "RK"\n[headings]\nword = "Track"\n[files]\n'
        'roadmap = "ROADMAP.md"\nchangelog = "CHANGELOG.md"\n',
        encoding="utf-8",
    )
    (tmp_path / "ROADMAP.md").write_text("## Track A — The model\n", encoding="utf-8")
    (tmp_path / "CHANGELOG.md").write_text("", encoding="utf-8")
    standing = Backlog.load(Config.discover(tmp_path)).standing("A")
    assert standing.sentence.startswith("Track A is empty")


# -- the distinction that matters -------------------------------------------


def test_work_outside_the_backlog_is_unresolvable_not_open(tmp_path):
    config = write_project(
        tmp_path, "## Block A — The model\n" + line("RK9", "real design partners")
    )
    backlog = Backlog.load(config)
    (resolution,) = backlog.resolve(backlog.entry("RK9").task)
    assert resolution.status is DepStatus.UNRESOLVABLE
    assert not resolution.satisfied
    assert "nothing here will ever" in resolution.detail


def test_a_task_blocked_outside_the_backlog_is_not_merely_blocked(tmp_path):
    config = write_project(
        tmp_path,
        "## Block A — The model\n"
        + line("RK9", "real design partners")
        + line("RK10", "RK5")
        + line("RK11", "RK1 ✅"),
        "## Block A — The model\n" + shipped("RK1"),
    )
    backlog = Backlog.load(config)
    readiness = {e.task.id: backlog.readiness(e.task) for e in backlog.roadmap.entries}
    # Three different answers, where before there were two: RK9 never becomes ready
    # by shipping anything in this backlog, and `pick` must not offer it.
    assert readiness == {
        "RK9": Readiness.OUTSIDE,
        "RK10": Readiness.BLOCKED,
        "RK11": Readiness.READY,
    }


def test_a_block_no_heading_declares_is_unresolvable_not_satisfied(tmp_path):
    # RK37: emptiness is not completion. `Block Z` has nothing open for the same
    # reason a mistyped or renamed block has nothing open — it does not exist.
    config = write_project(tmp_path, "## Block A — The model\n" + line("RK9", "Block Z"))
    backlog = Backlog.load(config)
    (resolution,) = backlog.resolve(backlog.entry("RK9").task)
    assert resolution.kind is DepKind.BLOCK
    assert resolution.status is DepStatus.UNRESOLVABLE
    assert not resolution.satisfied
    # The standing's one spelling (RK429, RK432). The old trailing clause — "a block
    # nothing declares is not a block with nothing open" — argued for a rule that no
    # longer exists: a block with nothing open is not satisfied either.
    assert resolution.detail == "no heading declares Block Z"


def test_an_undeclared_block_never_reads_as_ready(tmp_path):
    # The failure this closes: RK9 waited on a block nothing ever built, and `pick`
    # would have offered it as the next task to start.
    config = write_project(
        tmp_path,
        "## Block A — The model\n"
        + line("RK9", "Block Z")
        + line("RK10", "Block A")
        + "## Block B — Authoring\n",
    )
    backlog = Backlog.load(config)
    readiness = {e.task.id: backlog.readiness(e.task) for e in backlog.roadmap.entries}
    assert readiness == {"RK9": Readiness.OUTSIDE, "RK10": Readiness.BLOCKED}


def test_a_task_with_no_deps_is_ready(tmp_path):
    config = write_project(tmp_path, "## Block A — The model\n" + line("RK9", "—"))
    backlog = Backlog.load(config)
    assert backlog.readiness(backlog.entry("RK9").task) is Readiness.READY


# -- the live corpora --------------------------------------------------------


def test_this_repository_resolves_every_dep(governed):
    backlog = Backlog.load(Config.discover(governed))
    unresolved = [
        (e.task.id, r.dep.id, str(r.status))
        for e in backlog.roadmap.entries
        for r in backlog.resolve(e.task)
        if r.status is DepStatus.UNKNOWN
    ]
    assert unresolved == []


def test_shios_block_deps_all_name_a_block_it_declares():
    """The counter-check on RK37: the new answer must be reachable only by a mistake.

    Skipped where the corpus carries no block dep at all, which is what re-pinning to
    `9b91a136bc` found (RK1144): every one Shio had at `b9302e8e` has since shipped. A shape the
    corpus no longer carries is an **absent input** and not a failing assertion — the rule
    `corpora.require` already applies to a missing revision, one step along — and the test stays
    for the pin that carries one again rather than being weakened into passing on nothing.
    """
    corpora.require(corpora.SHIO)

    def blocks(corpus):
        schema = corpora.config(corpus).schema_for("roadmap")
        return {
            schema.block_of_dep(dep)
            for e in corpora.document(corpus, "roadmap").entries
            for dep in e.task.deps
            if schema.classify_dep(dep) is DepKind.BLOCK
        }

    document = corpora.document(corpora.SHIO, "roadmap")
    declared = {h.label for h in document.headings if h.label}
    named = blocks(corpora.SHIO)
    if not named:
        # Where the shape went, and whether the pin is what took it: RK1145 froze it and RK1148
        # has the baseline say so, rather than a sentence here asserting a history.
        corpora.retired(
            corpora.SHIO,
            "block dep",
            blocks,
            also=f"the shape is frozen at {corpora.BLOCK_DEP.where.name}",
        )
    assert named <= declared


#: What each corpus carries **at its pin**, re-measured when RK1144 moved them. `BLOCK` was
#: Shio's at `b9302e8e` and `RANGE` was Turing's at `f08304fcb1`, and both have shipped out of
#: the live trees since — so the evidence for those two kinds is dated rather than gone, which
#: is the same rule every `at <rev>` citation in this repository follows. The model still has
#: them and the synthetic tests still exercise them; what a corpus proves is what it holds.
CARRIED_KINDS = [
    (corpora.SHIO, {DepKind.TASK}),
    (corpora.TURING, {DepKind.EXTERNAL}),
]


@pytest.mark.parametrize(
    ("corpus", "expected"),
    CARRIED_KINDS,
    ids=lambda value: value.name if isinstance(value, corpora.Corpus) else "",
)
def test_the_live_backlogs_use_the_kinds_this_model_has(corpus, expected):
    corpora.require(corpus)
    schema = corpora.config(corpus).schema_for("roadmap")
    document = corpora.document(corpus, "roadmap")
    kinds = {
        schema.classify_dep(dep) for e in document.entries for dep in e.task.deps
    }
    assert expected <= kinds
    # And none of them is a format violation any more: they were never mistakes.
    assert not [
        v
        for e in document.entries
        for v in schema.validate(e.task)
        if v.code.startswith("deps")
    ]


# -- the command -------------------------------------------------------------


def test_the_command_reports_each_dep_and_the_verdict(tmp_path, capsys):
    write_project(
        tmp_path,
        "## Block A — The model\n" + line("RK9", "RK1 ✅, real design partners"),
        "## Block A — The model\n" + shipped("RK1"),
    )
    assert main(["-C", str(tmp_path), "deps", "RK9"]) == EXIT_OK
    out = capsys.readouterr().out
    assert "unresolvable" in out and "shipped" in out
    # The verdict is a line of its own; RK13 appends the graph after it, so it is no
    # longer the last word.
    assert "RK9: blocked-outside" in out.splitlines()


def test_json_carries_the_kind_and_the_status(tmp_path, capsys):
    # Against a *finished* Block B — the ledger files an entry under it — because that is
    # now what makes a block dep satisfied (RK432), and this test is about the payload
    # carrying the kind beside the status rather than about which state that is.
    write_project(
        tmp_path,
        "## Block A — The model\n" + line("RK9", "Block B") + "## Block B — Authoring\n",
        "## Block B — Authoring\n" + shipped("RK5"),
    )
    assert main(["-C", str(tmp_path), "deps", "RK9", "--json"]) == EXIT_OK
    payload = json.loads(capsys.readouterr().out)
    assert payload["readiness"] == "ready"
    (dep,) = payload["deps"]
    assert (dep["dep"], dep["kind"], dep["status"]) == ("Block B", "block", "shipped")
    # The sentence itself is spelled verbatim in one test (RK429); every other reads its
    # lead, so a reword is one edit.
    assert dep["detail"].startswith("Block B is finished")


def test_asking_about_a_shipped_task_says_where_it_went(tmp_path, capsys):
    write_project(
        tmp_path,
        "## Block A — The model\n",
        "## Block A — The model\n" + shipped("RK1"),
    )
    assert main(["-C", str(tmp_path), "deps", "RK1"]) == EXIT_USAGE
    assert "in the changelog" in capsys.readouterr().err


# -- one ordering, so a fifth caller cannot write a fourth one (RK109) -------

SPLIT = Schema(prefixes=("T",), id_suffix=True, ref_scheme="outline")
PADDED = Schema(prefixes=("D",), id_pad=2, heading_word="Track")


def test_the_ordering_is_numeric_and_not_lexical():
    ids = ["RK10", "RK9", "RK100", "RK1"]
    assert sorted(ids, key=lambda i: id_order(i, Schema())) == [
        "RK1",
        "RK9",
        "RK10",
        "RK100",
    ]


def test_a_split_task_sorts_directly_after_the_number_it_split():
    # `T24b` is the task Turing numbered *after* T24 on purpose. Read as no id it counted
    # as zero, and zero is first — so `pick` offered it ahead of T1.
    ids = ["T25", "T24b", "T1", "T24"]
    assert sorted(ids, key=lambda i: id_order(i, SPLIT)) == ["T1", "T24", "T24b", "T25"]


def test_an_id_this_project_cannot_read_sorts_last_and_never_first():
    # `D1` is a spelling this project's own gate refuses; the ordering used to read it as
    # 1 and put it ahead of D02. A string the gate will not admit is not a claim on the
    # front of the queue, so it goes to the end, by its own text.
    ids = ["D02", "D1", "D01", "nonsense"]
    assert sorted(ids, key=lambda i: id_order(i, PADDED)) == [
        "D01",
        "D02",
        "D1",
        "nonsense",
    ]


def test_the_number_is_read_within_one_family_when_a_range_asks_for_one():
    tracks = Schema(prefixes=("C", "V"), ref_scheme="outline")
    assert number_of("C14", tracks) == 14
    assert number_of("C14", tracks, "C") == 14
    assert number_of("V15", tracks, "C") is None
    assert number_of("D1", PADDED) is None


# -- the read before a proposal (RK385) ---------------------------------------


def test_a_block_states_what_it_delivered(tmp_path, capsys):
    """RK378 restated RK340 the day after it shipped; `add` accepted it, `lint` passed it,
    `pick` offered it, and the duplication surfaced only when a worker claimed the line."""
    from roadkeep.cli import EXIT_OK, main

    root = _shipped(tmp_path)
    assert main(["-C", str(root), "delivered", "A"]) == EXIT_OK
    out = capsys.readouterr().out
    # Three, because the retired one is a claim too — see below.
    assert "Block A, 3 delivered" in out
    assert "A first symptom" in out and "A second symptom" in out


def test_the_outcome_sentence_is_left_out(tmp_path, capsys):
    # A duplicate collides with the *claim*; the outcome is written in the vocabulary of the
    # fix and never matches, so printing it doubles a read made before every proposal.
    from roadkeep.cli import EXIT_OK, main

    root = _shipped(tmp_path)
    assert main(["-C", str(root), "delivered", "A"]) == EXIT_OK
    assert "it was done" not in capsys.readouterr().out


def test_a_retired_claim_is_in_it_and_says_which_it_is(tmp_path, capsys):
    # A claim that was abandoned is still one somebody argued about, and a proposal restating
    # it wants the argument more than the outcome — so the marker says which.
    from roadkeep.cli import EXIT_OK, main

    root = _shipped(tmp_path)
    assert main(["-C", str(root), "delivered", "A"]) == EXIT_OK
    out = capsys.readouterr().out
    assert "🗑 DX3" in out


def test_a_letter_nothing_declares_is_refused_rather_than_answered(tmp_path, capsys):
    # This answered exit 0 with `Block Z has delivered nothing yet` (RK433), and the answer
    # is consumed as evidence: a caller who mistyped the letter is told the block is clear
    # and files the duplicate this verb exists to prevent. Nothing reaches stdout at all.
    from roadkeep.cli import EXIT_USAGE, main

    root = _shipped(tmp_path)
    assert main(["-C", str(root), "delivered", "Z"]) == EXIT_USAGE
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "no heading declares Block Z" in captured.err
    assert "not a block that delivered nothing" in captured.err


def test_a_declared_block_with_nothing_in_the_ledger_says_which_state_it_is_in(
    tmp_path, capsys
):
    # Never an empty stdout: "this block has delivered nothing" and "this command found
    # nothing to read" look the same to a caller, and only one of them is an answer. Which
    # of the four states produced the empty count is the other half of it — a block being
    # worked and a heading opened before its lines are the same silence otherwise.
    from roadkeep.cli import EXIT_OK, main

    root = _shipped(tmp_path)
    assert main(["-C", str(root), "delivered", "B"]) == EXIT_OK
    out = capsys.readouterr().out
    assert "Block B has delivered nothing yet" in out and "Block B has 1 open" in out

    assert main(["-C", str(root), "delivered", "C"]) == EXIT_OK
    out = capsys.readouterr().out
    assert "has delivered nothing yet" in out and "Block C is empty" in out


def test_the_state_of_the_block_rides_with_a_listing_too(tmp_path, capsys):
    # On the answered branch as well, unlike `_print_standing`: nothing filtered this count,
    # so the state of the label is the whole reason it is what it is — and reading three
    # entries under a finished block is a different decision from three under a live one.
    from roadkeep.cli import EXIT_OK, main

    root = _shipped(tmp_path)
    assert main(["-C", str(root), "delivered", "A"]) == EXIT_OK
    out = capsys.readouterr().out
    assert "Block A, 3 delivered" in out
    assert "Block A is finished" in out and "records 3 filed under it" in out


def test_the_word_the_project_files_work_under_is_the_one_printed(tmp_path, capsys):
    # RK75: the header spelled `Block` from a literal, so a project whose headings all say
    # `Track` read a report naming nothing it wrote.
    from roadkeep.cli import EXIT_OK, main

    (tmp_path / "roadkeep.toml").write_text(
        'prefix = "RK"\n[files]\nroadmap = "ROADMAP.md"\nchangelog = "CHANGELOG.md"\n'
        '[headings]\nword = "Track"\n',
        encoding="utf-8",
    )
    (tmp_path / "ROADMAP.md").write_text("## Track A — The model\n", encoding="utf-8")
    (tmp_path / "CHANGELOG.md").write_text(
        "## Track A — The model\n- ✅ **RK1** **A first symptom** — it was done.\n",
        encoding="utf-8",
    )
    assert main(["-C", str(tmp_path), "delivered", "A"]) == EXIT_OK
    out = capsys.readouterr().out
    assert "Track A, 1 delivered" in out and "Block A" not in out


def test_the_payload_carries_the_claim_and_the_marker(tmp_path, capsys):
    import json

    from roadkeep.cli import EXIT_OK, main

    root = _shipped(tmp_path)
    assert main(["-C", str(root), "delivered", "A", "--json"]) == EXIT_OK
    payload = json.loads(capsys.readouterr().out)
    rows = payload["delivered"]
    assert [row["id"] for row in rows] == ["DX1", "DX2", "DX3"]
    assert all("symptom" in row and "marker" in row for row in rows)
    assert "why" not in rows[0]
    # The count is the evidence for the word, as it is at `pick` (RK429, RK433).
    assert (payload["standing"]["state"], payload["standing"]["recorded"]) == ("finished", 3)


def test_the_payload_is_a_refusal_where_the_label_is_not_one(tmp_path, capsys):
    # A name nothing declares is a refusal on every surface, which is the line `brief --json`
    # already draws (RK409): no payload, and no `"delivered": []` a caller reads as clear.
    from roadkeep.cli import EXIT_USAGE, main

    root = _shipped(tmp_path)
    assert main(["-C", str(root), "delivered", "Z", "--json"]) == EXIT_USAGE
    assert capsys.readouterr().out == ""


def test_the_guard_names_it_beside_the_other_read():
    # Both reads before a proposal, in the table an agent meets when its `Edit` is denied:
    # `non-goal list` says what may not be proposed, and this says what already was.
    from roadkeep.guarding import _INSTEAD

    offered = dict(_INSTEAD["roadmap"])
    assert "delivered <x>" in offered
    assert "before `add`" in offered["delivered <x>"]


def _shipped(tmp_path):
    (tmp_path / "roadkeep.toml").write_text(
        'prefix = "DX"\n[files]\nroadmap = "ROADMAP.md"\nchangelog = "CHANGELOG.md"\n',
        encoding="utf-8",
    )
    for name, body in (
        # Four labels, one per state the verb has to tell apart (RK433): A finished, B live
        # with a line nothing has shipped under it, C a heading before its lines, and Z a
        # letter nothing declares at all.
        (
            "ROADMAP.md",
            "# Roadmap\n\n## Block A — The model\n"
            "\n## Block B — Authoring\n\n"
            "- 📋 **DX4** (deps: —) **A fourth symptom** — Because of a reason. → §DX4\n"
            "\n## Block C — Query\n",
        ),
        (
            "CHANGELOG.md",
            "# Shipped\n\n## Block A — The model\n\n"
            "- ✅ **DX1** **A first symptom** — it was done.\n"
            "- ✅ **DX2** **A second symptom** — it was done.\n"
            "- 🗑 **DX3** **A third symptom** — superseded by DX1: it was the same thing.\n",
        ),
    ):
        with (tmp_path / name).open("w", encoding="utf-8", newline="") as handle:
            handle.write(body)
    return tmp_path


# -- the shape that outlived the pin that demonstrated it (RK1145) ---------------


@pytest.mark.parametrize(
    ("shape", "expected"),
    [(corpora.BLOCK_DEP, DepKind.BLOCK), (corpora.RANGE_DEP, DepKind.RANGE)],
    ids=lambda value: value.shape if isinstance(value, corpora.Frozen) else "",
)
def test_a_dep_kind_no_live_corpus_carries_is_still_read_off_real_bytes(shape, expected):
    """RK1145. RK1144's re-pin retired the evidence for two of the four kinds: Shio's block deps
    and Turing's ranges had shipped out, so RK28's argument — that these were **read off real
    backlogs** rather than imagined — came to rest on revisions nothing reads.

    The bytes are theirs, copied at the revision named in the fixture's own directory, and the
    fixture is a project so `Config.discover` reads it the way it reads anything. A line written
    by hand to look like a range dep would prove the parser reads what this repository imagines,
    which is not the question the corpora exist to answer.
    """
    config = corpora.thawed(shape)
    document = config.document("roadmap")
    schema = config.schema_for("roadmap")
    kinds = {schema.classify_dep(dep) for e in document.entries for dep in e.task.deps}
    assert expected in kinds
    # And it is no format violation, which is the other half of what the live test asserted:
    # these shapes were never mistakes, and a frozen one has to keep saying so.
    assert not [
        v
        for e in document.entries
        for v in schema.validate(e.task)
        if v.code.startswith("deps")
    ]


def test_every_frozen_fixture_is_a_row_and_every_row_is_a_fixture():
    """RK1391. `FROZEN_SHAPES` carries the sentence — *declared rather than globbed, so a
    fixture nobody reads is a row with no test and a test with no row cannot silently stop
    reading one* — and half of it was held. A row whose directory is missing fails the moment
    `thawed` reads it; a directory nobody declared was read by nothing and reported by nothing.

    RK1390 is the measurement: it added a third fixture, and a forgotten row would have left
    the suite green over bytes copied out of somebody else's repository for a shape nothing
    asserts. This is the same closure every other census in this suite makes — a set confronted
    with what it is a set *of* — and the table stays the declaration: what is globbed is the
    listing it is checked against, never a replacement for it.
    """
    declared = {shape.where.name for shape in corpora.FROZEN_SHAPES}
    assert len(declared) == len(corpora.FROZEN_SHAPES), "two rows name one directory"
    found = {one.name for one in corpora.FROZEN.iterdir() if one.is_dir()}
    assert found == declared, {
        "on disk, declared by no row": sorted(found - declared),
        "declared, no directory": sorted(declared - found),
    }


@pytest.mark.parametrize(
    "shape", corpora.FROZEN_SHAPES, ids=lambda one: f"{one.corpus}-{one.rev}"
)
def test_a_frozen_excerpt_still_round_trips_and_says_where_it_came_from(shape):
    # L3 over their bytes, which is why freezing the line rather than reconstructing it is the
    # whole point — and the provenance is prose the parser ignores, so the fixture carries where
    # it came from inside itself rather than in a table beside it.
    config = corpora.thawed(shape)
    document = config.document("roadmap")
    # `open(..., newline="")` and not `read_text(newline=...)`: that keyword is 3.13, this
    # package supports 3.11, and the difference showed up only in CI — where the bytes are the
    # whole point, so translating them would break the round-trip this fixture exists to prove.
    with config.path("roadmap").open("r", encoding="utf-8", newline="") as handle:
        source = handle.read()
    assert document.render() == source
    assert document.entries and document.rejects == ()
    assert shape.rev in source and "frozen excerpt" in source


# -- a dep on a sibling project's task (RK1716) ------------------------------------


def siblings(tmp_path: Path, projects: str = 'turing = "../turing"\n') -> Config:
    """This project waits on four things in `turing`, which is roadkeep-governed too: one
    shipped there, one open there, one it never filed, and a range with nothing open."""
    turing = tmp_path / "turing"
    turing.mkdir()
    (turing / "roadkeep.toml").write_text(
        'prefix = "T"\n[files]\nroadmap = "ROADMAP.md"\nchangelog = "CHANGELOG.md"\n',
        encoding="utf-8",
    )
    (turing / "ROADMAP.md").write_text(
        "## Block A — The model\n" + line("T6", "—"), encoding="utf-8"
    )
    (turing / "CHANGELOG.md").write_text(
        "## Block A — The model\n" + shipped("T5") + shipped("T1"), encoding="utf-8"
    )
    here = tmp_path / "here"
    here.mkdir()
    write_project(
        here,
        "## Block A — The model\n"
        + line("RK9", "turing: T5")
        + line("RK10", "turing: T6")
        + line("RK11", "turing: T99")
        + line("RK12", "elsewhere: T5")
        + line("RK13", "turing: T1–T3"),
    )
    with (here / "roadkeep.toml").open("a", encoding="utf-8") as handle:
        handle.write("[projects]\n" + projects)
    return Config.discover(here)


def _answers(config: Config) -> dict[str, tuple[DepStatus, str]]:
    backlog = Backlog.load(config)
    return {
        entry.task.id: (r.status, r.detail)
        for entry in backlog.roadmap.entries
        for r in backlog.resolve(entry.task)
    }


def test_a_dep_on_a_declared_sibling_is_answered_by_its_ledger(tmp_path):
    answers = _answers(siblings(tmp_path))
    assert answers["RK9"][0] is DepStatus.SHIPPED
    assert answers["RK10"][0] is DepStatus.OPEN
    assert answers["RK10"][1].startswith("turing: open")
    assert answers["RK13"][0] is DepStatus.SHIPPED


def test_an_id_the_sibling_never_filed_is_unresolvable_and_never_unknown(tmp_path):
    """`deps.unknown` is this project's gap to fix; an id missing from another repository is
    not a line anybody here can add."""
    status, detail = _answers(siblings(tmp_path))["RK11"]
    assert status is DepStatus.UNRESOLVABLE
    assert detail.startswith("turing: ")


def test_a_name_no_table_declares_names_the_table_that_would_answer_it(tmp_path):
    """RK1761: still unresolvable, but no longer read as a sentence about a vendor."""
    status, detail = _answers(siblings(tmp_path))["RK12"]
    assert status is DepStatus.UNRESOLVABLE
    assert "[projects.elsewhere]" in detail and "outside the backlog" not in detail


def test_pick_offers_the_line_whose_sibling_shipped_and_holds_the_open_one(tmp_path):
    backlog = Backlog.load(siblings(tmp_path))
    ready = {
        entry.task.id: backlog.readiness(entry.task) for entry in backlog.roadmap.entries
    }
    assert ready["RK9"] is Readiness.READY
    assert ready["RK10"] is Readiness.BLOCKED
    assert ready["RK11"] is Readiness.OUTSIDE


def test_the_table_form_names_the_same_checkout(tmp_path):
    answers = _answers(siblings(tmp_path, '[projects.turing]\npath = "../turing"\n'))
    assert answers["RK9"][0] is DepStatus.SHIPPED


def test_an_absent_checkout_holds_the_dependent_and_says_why(tmp_path):
    status, detail = _answers(siblings(tmp_path, 'turing = "../nowhere"\n'))["RK9"]
    assert status is DepStatus.UNRESOLVABLE
    assert "no checkout" in detail


def test_a_sibling_is_named_by_a_word_and_not_a_path(tmp_path):
    from roadkeep.config import ConfigError

    with pytest.raises(ConfigError):
        siblings(tmp_path, '"../turing" = "../turing"\n')


def test_the_sibling_is_read_and_never_written_and_nothing_here_is_annotated(tmp_path):
    """A ✅ derived from a checkout this machine may lack would be `deps.stale` on every machine
    without it, so the line keeps what was typed — and the gate passes either way."""
    config = siblings(tmp_path)
    turing = tmp_path / "turing"
    before = {p.name: p.read_bytes() for p in turing.iterdir()}
    roadmap = (tmp_path / "here" / "ROADMAP.md").read_bytes()
    assert main(["-C", str(tmp_path / "here"), "lint", "--fix"]) in (EXIT_OK, 1)
    assert {p.name: p.read_bytes() for p in turing.iterdir()} == before
    assert (tmp_path / "here" / "ROADMAP.md").read_bytes() == roadmap
    from roadkeep.linting import lint

    assert not [f for f in lint(config).findings if f.code == "deps.stale"]


# -- a sibling dep on a name nothing declares (RK1761) ------------------------------


def undeclared(tmp_path: Path) -> Config:
    """No `[projects]` at all: two lines spell `x: X1`, one `x: waits on the API`, one
    `node: v20` — the first is a sibling dep and the other two are sentences."""
    write_project(
        tmp_path,
        "## Block A — The model\n"
        + line("RK9", "x: X1")
        + line("RK10", "x: X1–X4")
        + line("RK11", "x: waits on the API")
        + line("RK12", "node: v20"),
        changelog="## Block A — The model\n" + shipped("RK1"),
    )
    return Config.discover(tmp_path)


def test_an_undeclared_sibling_dep_names_its_table_in_deps(tmp_path):
    answers = _answers(undeclared(tmp_path))
    assert answers["RK9"][0] is DepStatus.UNRESOLVABLE
    assert "[projects.x]" in answers["RK9"][1]
    assert "[projects.x]" in answers["RK10"][1]


def test_prose_after_a_colon_stays_free_text(tmp_path):
    answers = _answers(undeclared(tmp_path))
    assert "outside the backlog" in answers["RK11"][1]
    assert "outside the backlog" in answers["RK12"][1]


def test_lint_files_an_undeclared_sibling_once_per_name(tmp_path):
    from roadkeep.linting import lint

    found = [
        f for f in lint(undeclared(tmp_path)).findings if f.code == "deps.sibling-undeclared"
    ]
    assert len(found) == 1
    assert found[0].id == "RK9"
    assert "[projects.x]" in found[0].message and "1 more dep name it" in found[0].message


def test_declared_against_a_ledger_that_shipped_it_the_line_is_ready(tmp_path):
    from roadkeep.linting import lint

    config = siblings(tmp_path)
    found = [f for f in lint(config).findings if f.code == "deps.sibling-undeclared"]
    assert [f.id for f in found] == ["RK12"]  # `elsewhere`, never the declared `turing`
    backlog = Backlog.load(config)
    (rk9,) = [e for e in backlog.roadmap.entries if e.task.id == "RK9"]
    assert backlog.readiness(rk9.task) is Readiness.READY


def test_add_and_amend_say_it_at_write_time_without_refusing(tmp_path):
    from roadkeep.authoring import add, amend

    config = undeclared(tmp_path)
    added = add(config, block="A", symptom="Something waits", why="It waits.", deps=["y: Y2"])
    assert added.undeclared == ("y",)
    assert "[projects.y]" in added.added(config, None, False)
    amended = amend(config, "RK11", add_deps=["z: Z7"])
    assert amended.undeclared == ("z",)
    assert "[projects.z]" in amended.stated(config)
    assert amended.payload(config)["undeclared"] == ["z"]


# -- a sibling known only by its git remote (RK1716) --------------------------------


def _remote(tmp_path: Path) -> str:
    """The `turing` sibling committed into a repository of its own, whose path is the remote."""
    from conftest import git_commit, git_init

    siblings(tmp_path)  # writes tmp/turing and tmp/here
    turing = tmp_path / "turing"
    git_init(turing)
    git_commit(turing, "sibling")
    return str(turing)


def _fresh(monkeypatch, tmp_path: Path) -> Path:
    import roadkeep.backlog as backlog

    cache = tmp_path / "cache"
    monkeypatch.setenv("XDG_CACHE_HOME", str(cache))
    monkeypatch.setattr(backlog, "_FETCHED", {})
    monkeypatch.setattr(backlog, "_SIBLINGS", {})
    return cache


def _remote_only(tmp_path: Path, remote: str) -> Config:
    here = tmp_path / "here"
    text = (here / "roadkeep.toml").read_text(encoding="utf-8").split("[projects]")[0]
    (here / "roadkeep.toml").write_text(
        text + f"[projects.turing]\npath = \"../absent\"\ngit = {remote!r}\n", encoding="utf-8"
    )
    return Config.discover(here)


def test_a_sibling_known_only_by_its_remote_answers_through_a_fetch(tmp_path, monkeypatch):
    remote = _remote(tmp_path)
    cache = _fresh(monkeypatch, tmp_path)
    before = sorted(p.name for p in (tmp_path / "turing").iterdir())
    answers = _answers(_remote_only(tmp_path, remote))
    assert answers["RK9"][0] is DepStatus.SHIPPED
    assert answers["RK10"][0] is DepStatus.OPEN
    assert answers["RK11"][0] is DepStatus.UNRESOLVABLE
    # Only the cache was written: the remote's working tree is as it was.
    assert cache.is_dir()
    assert sorted(p.name for p in (tmp_path / "turing").iterdir()) == before


def test_an_unreachable_remote_holds_the_dependent_and_says_why(tmp_path, monkeypatch):
    siblings(tmp_path)
    _fresh(monkeypatch, tmp_path)
    status, detail = _answers(_remote_only(tmp_path, str(tmp_path / "no-such-repo")))["RK9"]
    assert status is DepStatus.UNRESOLVABLE
    assert "fetching" in detail


def test_a_remote_that_hangs_is_answered_within_the_timeout(tmp_path, monkeypatch):
    import subprocess

    siblings(tmp_path)
    _fresh(monkeypatch, tmp_path)

    def hangs(*args, **kwargs):
        raise subprocess.TimeoutExpired(args[0], kwargs.get("timeout"))

    monkeypatch.setattr(subprocess, "run", hangs)
    status, detail = _answers(_remote_only(tmp_path, "https://example.invalid/t.git"))["RK9"]
    assert status is DepStatus.UNRESOLVABLE
    assert "did not answer within" in detail


def test_lint_never_fetches(tmp_path, monkeypatch):
    remote = _remote(tmp_path)
    cache = _fresh(monkeypatch, tmp_path)
    from roadkeep.linting import lint

    lint(_remote_only(tmp_path, remote))
    assert not cache.exists()


# -- what a ship unblocks next door (RK1724) ------------------------------------------


def _governed(root: Path, prefix: str, projects: str) -> None:
    root.mkdir(parents=True, exist_ok=True)
    (root / "roadkeep.toml").write_text(
        f'prefix = "{prefix}"\n[files]\nroadmap = "ROADMAP.md"\nchangelog = "CHANGELOG.md"\n'
        f'improvements = "IMPROVEMENTS.md"\n[projects]\n{projects}',
        encoding="utf-8",
    )
    (root / "ROADMAP.md").write_text("## Block A — The model\n", encoding="utf-8")
    (root / "CHANGELOG.md").write_text("## Block A — The model\n", encoding="utf-8")
    (root / "IMPROVEMENTS.md").write_text(
        "# Improvements\n\n## Block A — The model\n", encoding="utf-8"
    )


def test_a_ship_names_the_sibling_line_it_unblocked_and_writes_nothing_there(tmp_path, capsys):
    turing, dumont = tmp_path / "turing", tmp_path / "dumont"
    _governed(turing, "T", 'dumont = "../dumont"\n')
    _governed(dumont, "D", 'turing = "../turing"\n')
    for root, deps in ((turing, []), (dumont, ["--dep", "turing: T1"])):
        assert main(
            ["-C", str(root), "add", "--block", "A", "--symptom", "A symptom",
             "--why", "Because of a reason.", "--section", "A design",
             "--section-body", "The design.", *deps]
        ) == EXIT_OK
    before = {p.name: p.read_bytes() for p in dumont.iterdir()}
    capsys.readouterr()
    assert main(["-C", str(turing), "ship", "T1", "--why", "It works now."]) == EXIT_OK
    assert "unblocks dumont: D1" in capsys.readouterr().out
    assert {p.name: p.read_bytes() for p in dumont.iterdir()} == before


def test_a_ship_nothing_waited_on_says_nothing_and_publishes_an_empty_list(tmp_path, capsys):
    turing, dumont = tmp_path / "turing", tmp_path / "dumont"
    _governed(turing, "T", 'dumont = "../dumont"\n')
    _governed(dumont, "D", 'turing = "../turing"\n')
    assert main(
        ["-C", str(turing), "add", "--block", "A", "--symptom", "A symptom",
         "--why", "Because of a reason.", "--section", "A design", "--section-body", "The design."]
    ) == EXIT_OK
    capsys.readouterr()
    assert main(["-C", str(turing), "ship", "T1", "--why", "It works now.", "--json"]) == EXIT_OK
    assert json.loads(capsys.readouterr().out)["unblocks"] == []


def test_the_sibling_s_session_start_names_the_line_a_ship_made_ready(tmp_path):
    """A Dumont session that starts on something else never runs `pick`, so the start says it —
    from the checkout `[projects]` names, with no network call."""
    from roadkeep.guarding import announce

    turing, dumont = tmp_path / "turing", tmp_path / "dumont"
    _governed(turing, "T", 'dumont = "../dumont"\n')
    _governed(dumont, "D", 'turing = "../turing"\n')
    for root, deps in ((turing, []), (dumont, ["--dep", "turing: T1"])):
        assert main(
            ["-C", str(root), "add", "--block", "A", "--symptom", "A symptom",
             "--why", "Because of a reason.", "--section", "A design",
             "--section-body", "The design.", *deps]
        ) == EXIT_OK
    before = str(announce({"cwd": str(dumont)}, dumont))
    assert "D1 (turing: T1)" not in before
    assert main(["-C", str(turing), "ship", "T1", "--why", "It works now."]) == EXIT_OK
    assert "D1 (turing: T1)" in str(announce({"cwd": str(dumont)}, dumont))
