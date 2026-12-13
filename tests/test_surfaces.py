"""The surfaces that run the gate somewhere other than a developer's machine (RK17).

A gate that runs in one place has a documented bypass, so the same command is declared in
a GitHub Action and a pre-commit hook. Neither is executable here — one needs GitHub and
the other needs `pre-commit` — but the failure worth catching is not the runner's, it is
**a surface that calls a command line the CLI does not accept**: a stale `--strict`, a
flag renamed in `cli.py`, a `-C` after the subcommand. That is decidable right here, by
feeding every declared command to the real parser.

So each declaration is read out of its file, split, and parsed by `build_parser()`. A
surface that drifts from the CLI fails a test instead of failing a push.
"""

from __future__ import annotations

import argparse
import re
import shlex
from pathlib import Path

import pytest

from surface import bodies, calling, modules

from roadkeep.cli import build_parser
from roadkeep.verbs import adopting
from roadkeep.verbs.adopting import (
    ABOUT_THE_WIRING,
    ABOUT_THIS_TOOL,
    declare_wiring,
)

HERE = Path(__file__).resolve().parents[1]
ACTION = HERE / "action.yml"
HOOKS = HERE / ".pre-commit-hooks.yaml"
WORKFLOW = HERE / ".github" / "workflows" / "gate.yml"

#: A command as a declarative file spells one: the value of `run:` or `entry:`, or a line of
#: the block scalar one of those opens — a surface that has a flag to pass conditionally has
#: a script rather than a one-liner (RK84). Anchored at the start of the line either way, so
#: prose in a comment — this file's own examples included — is never a declaration.
_DECLARED = re.compile(r"^\s*(?:(?:run|entry):\s*)?(roadkeep\b.*)$", re.MULTILINE)


def declarations(path: Path) -> list[str]:
    return _DECLARED.findall(path.read_text(encoding="utf-8"))


def test_every_surface_declares_the_command_the_cli_accepts():
    # The whole point: two files that say `roadkeep lint` four ways, and one parser that
    # decides whether they still mean anything.
    found = declarations(ACTION) + declarations(HOOKS)
    assert len(found) == 4, found
    for declared in found:
        argv = shlex.split(declared)[1:]  # drop the program name
        args = build_parser().parse_args(argv)
        assert args.command == "lint", declared


def test_the_hook_ships_the_normalizing_variant_too():
    # RK16 is only reachable from a hook: a CI run that repaired the file would have to
    # commit it back, so `--fix` is offered where a human is standing there.
    fixes = [
        build_parser().parse_args(shlex.split(d)[1:]).fix for d in declarations(HOOKS)
    ]
    assert fixes == [False, True]


def test_the_hook_compares_against_the_commit_being_written():
    # RK36's check needs a revision, and a hook is the surface that always has one. The
    # action does not pass `--since`: a CI job's base branch is the caller's to name.
    since = [
        build_parser().parse_args(shlex.split(d)[1:]).since for d in declarations(HOOKS)
    ]
    assert since == ["HEAD", None]
    assert all(
        build_parser().parse_args(shlex.split(d)[1:]).since is None
        for d in declarations(ACTION)
    )


def test_the_action_reaches_the_baseline_flag_or_leaves_it_alone():
    # RK84's input, and the reason the action's `run:` is a script: a repository with
    # standing debt fails on the difference, and one without passes the same command it
    # always did. An empty input must not reach `--baseline` — `""` is not a revision.
    passed = [
        build_parser().parse_args(shlex.split(d)[1:]).baseline for d in declarations(ACTION)
    ]
    assert [bool(rev) for rev in passed] == [True, False]


def test_the_action_is_used_and_not_copied():
    # If CI ran its own `roadkeep lint` step, the action could break while the badge
    # stayed green — which is the one failure this repository cannot afford, since the
    # action is what adopting projects get.
    workflow = WORKFLOW.read_text(encoding="utf-8")
    assert "uses: ./" in workflow
    assert not declarations(WORKFLOW)


def test_the_hook_does_not_pass_filenames():
    # The command reads `roadkeep.toml` to learn what it governs. Handed a list of staged
    # paths it would examine whatever was touched instead of the backlog.
    text = HOOKS.read_text(encoding="utf-8")
    assert text.count("pass_filenames: false") == 2


def test_the_surfaces_are_valid_yaml():
    # Structure, when a parser is available. Skipped rather than made a dev dependency:
    # the tool never reads YAML, and the test above is the one that must always run.
    yaml = pytest.importorskip("yaml", reason="pyyaml is not installed")
    action = yaml.safe_load(ACTION.read_text(encoding="utf-8"))
    assert action["runs"]["using"] == "composite"
    assert set(action["inputs"]) == {"directory", "python-version", "baseline"}
    # Interpolated into `env:` and never into the script: an input is a string another
    # repository's workflow supplies, and `${{ }}` inside a `run:` is that string becoming
    # shell. The block scalar the two commands live in is where that would have shown.
    assert "${{" not in action["runs"]["steps"][-1]["run"]
    hooks = yaml.safe_load(HOOKS.read_text(encoding="utf-8"))
    assert [hook["id"] for hook in hooks] == ["roadkeep-lint", "roadkeep-lint-fix"]
    workflow = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    # The documentation area is gated by its own workflow and not by a job here (RK1400):
    # `site.yml` builds it on every push and pull request and deploys it when asked, so a
    # second build in this file would be two answers about one commit. `tests/test_area.py`
    # is what holds that workflow.
    assert set(workflow["jobs"]) == {"lint", "tests", "payload", "drift", "client"}


def test_the_job_that_may_not_skip_fails_where_its_reader_is_missing():
    """The payload check skips without the `claude` CLI, and a skip is a green (RK334).

    `test_the_payload_passes_the_loaders_own_validator` is deliberately skippable: an
    adopting project's CI has no reason to install the Claude CLI, and a check that cannot
    skip would redden somebody else's build over a tool they do not run. That argument covers
    every project except this one, where the payload *is* the release — so the job added for
    it has to fail when the install did not happen, rather than reporting success over a
    validator that never ran. `claude --version` is that assertion, and nothing else in the
    job would notice: pytest exits 0 on a skip.
    """
    yaml = pytest.importorskip("yaml", reason="pyyaml is not installed")
    job = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]["payload"]
    script = "\n".join(step.get("run", "") for step in job["steps"])
    assert "claude.ai/install.sh" in script
    assert "claude --version" in script
    # Installed for this job alone, which is the decision `test_the_surfaces_are_valid_yaml`
    # states from the other side: the tool never reads YAML, so it is no dev dependency.
    assert "pyyaml" in script
    assert "pytest -q tests/test_plugin.py" in script


def test_the_gate_declares_what_its_token_may_do():
    """RK335's half that is not a decision: every job here checks out and reads, and two of
    them run a third-party installer under whatever the repository default grants."""
    yaml = pytest.importorskip("yaml", reason="pyyaml is not installed")
    workflow = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    assert workflow["permissions"] == {"contents": "read"}


def test_the_reader_that_gates_a_merge_is_a_version_and_not_a_channel():
    """The half that is (RK335). A channel fetched fresh on every push means the tool the
    merge was gated by was chosen by a clock, and the file cannot say which one it was.

    What stays unpinned is named in the workflow rather than here: the loader is still a
    script fetched over TLS from the vendor's URL, and moving that trust to a key is the apt
    repository or the signed manifest. So the assertion is the one this file can make — the
    version is declared, it is what the installer is handed, and the step that proves the
    install happened proves it produced that version.
    """
    yaml = pytest.importorskip("yaml", reason="pyyaml is not installed")
    job = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]["payload"]
    pinned = job["env"]["CLAUDE_VERSION"]
    assert re.fullmatch(r"\d+\.\d+\.\d+", str(pinned)), pinned
    script = "\n".join(step.get("run", "") for step in job["steps"])
    assert 'bash -s "$CLAUDE_VERSION"' in script
    assert "stable" not in script, "a channel beside the pin is two answers about one reader"
    assert 'claude --version | grep -F "$CLAUDE_VERSION"' in script


def test_the_channel_is_asked_where_its_answer_cannot_gate_a_merge():
    """The cost RK335 accepted, given a signal that does not undo it (RK356).

    The pin means the validator drifts behind what an installing user gets, and the drift is
    quiet in the direction that matters: a payload defect the newer reader sees and the pinned
    one does not ships green. So the channel is asked again, in a job that **cannot fail the
    workflow** — which is what makes the question free to ask rather than a second answer about
    the reader a merge was gated by.

    Both halves are asserted, because either alone puts the channel back in the gate: a script
    that exits non-zero reddens the run whatever the flag says it meant to do, and the flag on
    a job that gates nothing is the declaration that it never should. And the pin is not read
    here — one number in two jobs is two numbers that will disagree, so this job compares
    nothing and reports which reader answered.
    """
    yaml = pytest.importorskip("yaml", reason="pyyaml is not installed")
    workflow = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    job = workflow["jobs"]["drift"]
    assert job["continue-on-error"] is True
    assert job["needs"] == "payload"
    script = "\n".join(step.get("run", "") for step in job["steps"])
    assert "bash -s stable" in script
    assert "::warning::" in script and "::notice::" in script
    assert "exit 1" not in script
    # Named in the advice and never expanded: telling a reader which number to raise is the
    # useful half, and reading it here would be the number living in two jobs.
    assert "$CLAUDE_VERSION" not in script and "CLAUDE_VERSION" not in job.get("env", {})


def test_the_client_job_asserts_its_reader_ran_before_it_reports():
    """RK1010, and `payload`'s lesson one surface over: **a skip is a green**.

    The editor host is the sixth surface and the only one written in a language nothing else
    here speaks. Most of what proves it needs nothing — the manifest, the archive and the scan
    holding it to carrying no rule are read by pytest — but the harness that runs the client
    against the real command needs node, and `tests/test_editor.py` skips those cases without
    it. So the job pins a version and asserts node answered *before* the tests run: without
    that step a runner image that dropped node would report this surface as proven while
    testing none of it, which is exactly what `claude --version` is doing two jobs up.

    And the archive is built here rather than only read: what an installing reader takes is
    written from the files in this tree with no toolchain, so a break in it is this
    repository's own and there is no vendor to wait for.
    """
    yaml = pytest.importorskip("yaml", reason="pyyaml is not installed")
    job = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]["client"]
    pinned = job["env"]["NODE_VERSION"]
    assert re.fullmatch(r"\d+", str(pinned)), pinned
    steps = "\n".join(step.get("run", "") for step in job["steps"])
    assert 'node --version | grep -F "v$NODE_VERSION."' in steps
    assert "pytest -q tests/test_editor.py" in steps
    assert "scripts/build_vsix.py" in steps
    # No dependency and no build step on the Python side, which is the half of RK1010 that is
    # about this repository rather than about the client.
    assert "npm" not in steps and "npx" not in steps


def test_the_client_is_gated_against_this_repository_s_own_docs():
    """The same fixture everything else here is gated on. A client tested against a fixture of
    its own is a client that agrees with a file nobody ships."""
    yaml = pytest.importorskip("yaml", reason="pyyaml is not installed")
    job = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]["client"]
    assert any(step.get("uses", "").startswith("actions/checkout") for step in job["steps"])
    assert any(step.get("uses", "").startswith("actions/setup-node") for step in job["steps"])


# -- every write says what to stage, or says why it does not (RK1130) -----------

#: The write commands that print no `git add --` line, each with the reason. Four of them
#: write a file the caller **named** — `init` scaffolds it, `install` and `uninstall` wire the
#: harness, `adopt` writes nothing at all and estimates — and `export` writes the projection
#: *as the work*, so a line restating it is the answer repeating the question. Declared rather
#: than derived: an exemption nobody wrote down is a verb that quietly stopped answering.
EXEMPT = {
    "init": "scaffolds the files the caller asked for, so the paths are the argument",
    "install": "wires the harness's own surfaces, which are not governed files",
    "uninstall": "un-wires the same surfaces, and names each as it takes it out",
    "export": "the projection *is* the work here, so the staging line restates the argument",
    # Found by the closure below rather than by a reader, which is the whole argument for it.
    "repair": "writes nothing itself: it re-enters the dispatcher per step, and each step's "
    "own output is deliberately not suppressed — so the staging lines are the steps'",
    # RK1142: the one write whose file is not in the repository at all. `.roadkeep/` is
    # git-ignored by the same run that creates it (RK89), so there is nothing to stage and a
    # `git add --` line naming an ignored path would be a command that does nothing.
    "capture filed": "writes into `.roadkeep/reports/`, which the tool teaches git to ignore",
}


def writes() -> dict[str, str]:
    """Every command the parser declares that is not `reads_only`, as `<path>` → handler."""
    found: dict[str, tuple[str, bool]] = {}

    def walk(parser, path=()):
        for action in parser._actions:
            if isinstance(action, argparse._SubParsersAction):
                for name, sub in action.choices.items():
                    walk(sub, (*path, name))
        handler = parser.get_default("handler")
        if handler is not None:
            found[" ".join(path)] = (handler.__name__, bool(parser.get_default("reads_only")))

    walk(build_parser())
    return {name: handler for name, (handler, reads) in found.items() if not reads}


def test_every_write_command_is_either_wired_or_exempted():
    """RK1130's closure. The sweep was mechanical and that is exactly why it needs one: a verb
    added tomorrow inherits the defect silently, and what the defect costs is a commit that
    passes the gate locally and fails it in a clean checkout."""
    declared = set(writes())
    assert set(EXEMPT) <= declared, sorted(set(EXEMPT) - declared)
    wired = declared - set(EXEMPT)
    # The number in RK1130's own line was 32 — read as `63 - 31 reads_only`, one command
    # short. Stated here as the parser answers it, because that is the reading that binds.
    # 34 since `capture filed` (RK1142), which is exempt: its file is not in the repository.
    # 33 since RK1147: `adopt` was exempt with the reason *writes nothing*, which is a
    # `reads_only` declaration written as a comment in a test — so the parser says it now, the
    # verb is out of the write lock, and this row is gone rather than restating it.
    # 34 since `refs` (RK1168), which is wired: it writes a prose file and `roadkeep.toml`, and
    # the staging line names both — the config being the half a reviewer would otherwise miss.
    # 35 since `block amend` (RK1204), which is wired for its three siblings' reason: it
    # rewrites a heading in every file that declares the label, and the staging line is the
    # only place a commit learns that the ledger's copy moved with the roadmap's.
    # 36 since `declare` (RK1264), wired for `refs`' reason exactly: it writes a governed file
    # and `roadkeep.toml`, and the config is the half of that commit a reviewer would miss.
    # 39 since the criteria's three writes (RK1265), each wired for the reason every bullet
    # grammar's are: they write the roadmap and the staging line is what a commit reads.
    # 40 since `govern` (RK1272), wired for `declare`'s reason: the one file it writes is
    # `roadkeep.toml`, and a number moved there changes what every other write is held to.
    # 41 since `supersede` (RK1274), wired for every bullet grammar's: it writes the decisions
    # file, and the staging line is what a commit about a replaced constraint reads.
    # 42 since `revise` (RK1453), wired for `supersede`'s reason exactly: it is the correction
    # door in the same file, and a commit fixing a word in a constraint stages it the same way.
    # 44 since `dismiss` and `reopen` (RK1618), both wired: one writes the dismissed store and
    # the other moves a line between it and the roadmap, and a commit that filed a finding
    # nobody looked at again reads the staging line for the file it landed in.
    # 45 since `validate` (RK1690), wired for `record amend`'s reason: it writes a line under a
    # ledger entry, and the staging line is what a commit recording a verdict reads.
    # 46 since `move` (RK1760), wired for `record move`'s reason: it rewrites the roadmap and
    # its projections, and the staging line is what a commit re-filing a line reads.
    # 48 since `project add` and `project drop` (RK1762), wired for `govern`'s reason: the one
    # file each writes is `roadkeep.toml`, and a sibling moved there changes what a dep answers.
    assert len(declared) == 48 and len(wired) == 42


def test_every_wired_write_reaches_the_one_printer():
    """Executed rather than asserted, which is `test_doors`' rule: each handler is read for the
    call, because a staging line composed per verb is a line that comes to differ per verb.

    **Read by syntax since RK1644.** Both halves sliced the source: a record's body was the
    span between `\\n    def <name>(self` and the next `\\n    def `, and a handler's was
    everything after `def <name>(` up to the next top-level `def` — so a nested function, a
    docstring naming the producer, and the file's remaining text were one body, and a method
    whose signature wrapped across two lines had none. `surface.bodies` and `surface.calling`
    ask the tree, where a body is a body."""
    # `surface.modules` and never a glob of its own (RK496): the one module allowed to ask the
    # filesystem what this package holds is the one every survey quantifies over, so a layout
    # that moves takes this reader with it instead of leaving it quietly covering nothing.
    source = {one.where: one.text for one in modules() if one.where.startswith("verbs/")}
    handlers = {handler for name, handler in writes().items() if name not in EXEMPT}
    PRODUCERS = ("_staging_rows", "_scope_rows")
    # **The hop, derived** (RK1170): every record method that reaches a producer itself, found
    # by reading the package rather than named here. `stated` was the first and `retired` the
    # second — one shape carries two doors — and a pair spelled in this test is a list that
    # grows by one every slice, which is the restatement the task is about.
    composing = {
        name
        for one in modules()
        for name, body in bodies(one.text).items()
        if any(calling(body, producer) for producer in PRODUCERS)
    }
    assert composing, "no record composes the staging line — the hop below would be vacuous"
    missing = []
    for handler in sorted(handlers):
        body = next(
            (found[handler] for text in source.values() if handler in (found := bodies(text))),
            "",
        )
        # `_staging_rows` since RK1170: the sentence is composed where the answer is and written
        # by the one seam, so what a handler must reach is the producer rather than a printer.
        if any(calling(body, producer) for producer in PRODUCERS):
            continue
        # **One hop, where the verb moved onto its record** (RK1170): a handler that renders
        # through one of those methods composes the line inside it, so this follows the
        # delegation rather than calling a moved verb a missing one.
        if any(calling(body, f".{name}") for name in composing):
            continue
        # **The hop RK1617 put between them.** A migrated handler no longer names a register at
        # all: it hands its record to `answered`, which reads both off it. So reaching that is
        # reaching the composing method, one frame further out.
        #
        # Exactly as strong as the line above and not less, which is worth saying because it
        # looks weaker. That one matches a *method name* — any body containing `.stated(`
        # passes, whatever class the record is — so neither resolves the type, and `answered`
        # calls `.stated(` unconditionally. What it is not is a list: there is one contract
        # function, and a second would be the drift this file exists to catch.
        if calling(body, "answered"):
            continue
        missing.append(handler)
    assert not missing, missing


def _wiring_verbs() -> set[str]:
    """Every subcommand `declare_wiring` puts on the parser, by the path a caller types.

    Read off a parser this function is the only contributor to, so what it answers is this
    module's declaration and not the CLI's — a verb another module owns would otherwise make
    the partition below a statement about somebody else's file.
    """
    parser = argparse.ArgumentParser()
    subcommands = parser.add_subparsers(dest="command")
    declare_wiring(subcommands)

    def walk(one, prefix=()):
        for action in one._actions:  # noqa: SLF001 - argparse exposes no public reader
            if not isinstance(action, argparse._SubParsersAction):
                continue
            for name, sub in action.choices.items():
                yield " ".join((*prefix, name))
                yield from walk(sub, (*prefix, name))

    found = set(walk(parser))
    # A name that is another's prefix is a **group** and not a verb — `capture` takes no handler
    # and refuses a call with no action — so it belongs to neither list and is dropped rather
    # than assigned to one. Read off the shape and not from a list of group names here, which
    # would be a second declaration to keep in step with the first.
    return {one for one in found if not any(other.startswith(f"{one} ") for other in found)}


def test_the_module_that_declares_the_wiring_names_every_verb_it_declares():
    """RK1397. The docstring opened with *the two whose subject is this tool* and the module
    declared four — `capture filed` (RK1142) and `capture sweep` (RK1394) arrived under that
    same rule, and `declare` (RK1264) had dropped out of the other half. Each drift was one line
    an author did not think to touch, because this was the one count in the package that was
    prose confronted with nothing. It is a partition now, and this is the population."""
    declared = _wiring_verbs()
    named = set(ABOUT_THIS_TOOL) | set(ABOUT_THE_WIRING)
    assert sorted(named - declared) == [], "named and not declared"
    assert sorted(declared - named) == [], "declared and in neither list"
    # A partition and not two overlapping lists: a verb in both would let either drift without
    # the closure above ever failing.
    assert not set(ABOUT_THIS_TOOL) & set(ABOUT_THE_WIRING)


def test_the_docstring_no_longer_carries_a_number_that_can_drift():
    """The half that keeps the fix rather than the symptom. What went wrong was not the wording
    but that a count sat in prose with nothing holding it, so a wording that counts again is the
    same defect however right the number is on the day it is written."""
    opening = (adopting.__doc__ or "").split("\n\n")[0]
    assert "whose subject is this tool" in opening
    assert not re.search(r"\bthe (two|three|four|five|six)\b", opening), opening


# -- every prose field a write renders is measured first (RK1502) --------------

#: A project with something for every write below to act on, and limits small enough that a
#: sentence of ordinary length is over one of them. `line` is declared too, because that is
#: what a pause is charged against (RK1479) and a fixture without it reads `defer` as accepting
#: prose it is in fact measuring — the false positive this table was nearly written around.
MEASURING = """prefix = "RK"

[files]
roadmap = "ROADMAP.md"
changelog = "CHANGELOG.md"
improvements = "IMPROVEMENTS.md"
decisions = "DECISIONS.md"
deferred = "DEFERRED.md"
dismissed = "DISMISSED.md"

[limits]
line = 140
symptom = 40
why = 40
section = 6

[non_goals]
lead = 60
why = 60

[criteria]
lead = 60
why = 60
"""

MEASURING_FILES = {
    "ROADMAP.md": """# Roadmap

## Block A

- 📋 **RK1** (deps: —) **A first symptom** — Because of a reason. → §RK1
- ⏳ **RK3** (deps: —) **A third symptom** — Because of a reason. → §RK3

## Non-goals

- **No web UI.** Files and a CLI.

## Done when — Block A

- **The gate passes** It passes on this project's own docs.
""",
    # And a line no entry grammar reads (RK1708), which `record amend --line` rewrites whole.
    "CHANGELOG.md": (
        "# Shipped\n\n## Block A\n\n- ✅ **RK9** **A shipped symptom** — It works now.\n\n"
        "- **RK-0f** — adopted history.\n"
    ),
    "IMPROVEMENTS.md": (
        "# Improvements\n\n## Block A\n\n### §RK1 A first design\n\nThe reasoning.\n\n"
        "### §RK3 A third design\n\nThe other reasoning.\n"
    ),
    "DECISIONS.md": (
        "# Decisions\n\n## Block A\n\n"
        "- ✅ **RK9** **A shipped symptom** — The store is the repository.\n"
    ),
    "DEFERRED.md": "# Deferred\n\n## Block A\n",
    # One entry, because RK1655 gave `reopen` a section to measure: a body over its limit has
    # to reach the write, and a store holding only a heading refuses at the id first.
    "DISMISSED.md": (
        "# Ruled out\n\n## Block A\n\n"
        "- \U0001F6AB **RK7** **A finding traced and left alone** — "
        "holds while (the caller validates first): the path is unreachable.\n"
    ),
}

OVER = ("a word that is plainly far too long to fit " * 4).strip() + "."
OVER_BODY = ("a word " * 200).strip() + "."

#: `(command, prose dest)` → the argv that reaches the write with that field over its limit.
#: Held **total** against what the parsers declare, so a nineteenth prose field is a red here
#: until somebody says how to reach it — which is the whole of what RK1479 cost: three lines to
#: repair, and a budget predicting a refusal that never came to find.
MEASURED: dict[tuple[str, str], list[str]] = {
    ("add", "why"): ["add", "--block", "A", "--symptom", "A symptom", "--why", OVER],
    # RK1632. The field every line leads with, measured at the door it had no pipe to.
    ("add", "symptom"): ["add", "--block", "A", "--symptom", OVER, "--why", "Because."],
    ("add", "section_body"): [
        "add", "--block", "A", "--symptom", "A symptom", "--why", "Because.",
        "--section", "A design", "--section-body", OVER_BODY,
    ],
    ("amend", "why"): ["amend", "RK1", "--why", OVER],
    ("restate", "symptom"): ["restate", "RK1", "--symptom", OVER],
    ("defer", "reason"): ["defer", "RK1", "--reason", OVER],
    # RK1618. `defer`'s row one store over, and the same measurement: the reason is wrapped in
    # a derived premise before anything is rendered, so what refuses it is the *line*, and a
    # write that composed the wrapper without measuring it would be L1 inverted again.
    ("dismiss", "reason"): [
        "dismiss", "--block", "A", "--symptom", "A symptom",
        "--premise", "the guard runs first", "--reason", OVER,
    ],
    # RK1655. `add`'s section row at the door that had no way to write one, so the body is
    # measured against the same prose limit before either file is touched.
    ("reopen", "section_body"): [
        "reopen", "RK7", "--section", "The premise that broke", "--section-body", OVER_BODY,
    ],
    ("retire", "reason"): ["retire", "RK1", "--reason", OVER],
    # RK1751. The same retirement reached across a project boundary, and measured before the
    # sibling is even looked for: a reason over its limit is this side's refusal.
    ("move", "reason"): ["move", "RK1", "--to", "elsewhere", "--reason", OVER],
    ("ship", "why"): ["ship", "RK1", "--why", OVER],
    ("ship", "decides"): ["ship", "RK1", "--why", "Done.", "--decides", OVER],
    ("ship", "superseded_design"): [
        "ship", "RK1", "--why", "Done.", "--superseded-design", OVER,
    ],
    ("record add", "why"): [
        "record", "add", "--block", "A", "--symptom", "A symptom", "--why", OVER,
    ],
    ("record amend", "why"): ["record", "amend", "RK9", "--why", OVER],
    # RK1708. The whole line, measured against the ledger's own line ceiling.
    ("record amend", "body"): ["record", "amend", "--line", "7", "--body", OVER],
    ("revise", "decides"): ["revise", "RK9", "--decides", OVER],
    # RK1690. What a person saw, measured against the ledger's own `why` limit before the line
    # under the entry is composed.
    ("validate", "saw"): ["validate", "RK9", "worked", "--saw", OVER],
    ("section add", "body"): [
        "section", "add", "RK3", "--title", "A design", "--body", OVER_BODY,
    ],
    ("section amend", "body"): ["section", "amend", "RK1", "--body", OVER_BODY],
    ("non-goal add", "why"): ["non-goal", "add", "--lead", "No second UI", "--why", OVER],
    ("non-goal amend", "why"): ["non-goal", "amend", "No web UI.", "--why", OVER],
    ("criterion add", "why"): [
        "criterion", "add", "--block", "A", "--lead", "A second criterion", "--why", OVER,
    ],
    ("criterion amend", "why"): [
        "criterion", "amend", "The gate passes", "--block", "A", "--why", OVER,
    ],
}


def prose_fields() -> set[tuple[str, str]]:
    """Every prose field a **write** declares, off the parsers that declare them.

    `reads_stdin` is where a command says which of its arguments is a paragraph (RK171), which
    makes the population derived rather than listed — the property RK1502 asked for, since what
    made `defer` invisible was that its field is *composed* by the tool rather than taken from
    a flag, so a reader scanning for a bare `--why` reaching a schema saw nothing missing.
    """
    found: set[tuple[str, str]] = set()

    def walk(parser, path=()):
        for action in parser._actions:
            if isinstance(action, argparse._SubParsersAction):
                for name, sub in action.choices.items():
                    walk(sub, (*path, name))
        if not parser.get_default("reads_only"):
            for one in parser.get_default("reads_stdin") or ():
                found.add((" ".join(path), one.dest))

    walk(build_parser())
    return found


def _measuring(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "roadkeep.toml").write_text(MEASURING, encoding="utf-8", newline="")
    for name, body in MEASURING_FILES.items():
        with (root / name).open("w", encoding="utf-8", newline="") as handle:
            handle.write(body)
    return root


def test_every_prose_field_a_write_takes_is_named_in_the_table():
    """RK1502. RK1479 set out to price a pause and found the write did not measure it: a reason
    that pushed the line past its limit landed, and `lint` reported it afterwards — L1 inverted
    on the one door where nobody had noticed. The repair was three lines; finding it took a
    budget predicting a refusal that never came.

    Total against the parsers, so a nineteenth field is a red until somebody says how to reach
    it — which is the difference between this and the reader that missed `defer`."""
    declared = prose_fields()
    assert declared == set(MEASURED), {
        "declared, unreachable here": sorted(declared - set(MEASURED)),
        "named, no longer declared": sorted(set(MEASURED) - declared),
    }


@pytest.mark.parametrize("case", sorted(MEASURED))
def test_the_field_is_refused_before_anything_is_rendered(tmp_path, capsys, case):
    """Refused and **nothing written**, which is the half that makes it L1 rather than a gate:
    a write that renders first and reports afterwards has already spent the paragraph.

    On the *fact* of a refusal and never on which limit: what bounds a pause is the rendered
    line and not the `why` (RK1479), and a test naming the code would encode that decision here
    instead of leaving it where the reasoning is."""
    from roadkeep.cli import main

    root = _measuring(tmp_path / "project")
    before = {
        name: (root / name).read_text(encoding="utf-8") for name in MEASURING_FILES
    }
    assert main(["-C", str(root), *MEASURED[case]]) != 0, case
    said = capsys.readouterr().err
    # `limit is` and not a code: five of these refusals are composed by the verb rather than
    # rendered from a `Violation`, so a code would test which door happened to raise. What is
    # under test is that a *number* was compared, which every one of them states.
    assert "limit is" in said, (case, said)
    for name, held in before.items():
        assert (root / name).read_text(encoding="utf-8") == held, (case, name)
