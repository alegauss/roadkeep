"""The plugin manifest and the hook it installs — declared in JSON, reasoned about here (RK22).

`.claude-plugin/plugin.json` and `hooks/hooks.json` are the fourth and fifth surfaces that
run this tool somewhere other than a developer's shell, and unlike `action.yml` and
`.pre-commit-hooks.yaml` they cannot explain themselves: **JSON has no comments**. So the
decisions those two files encode live here, next to the assertions that hold them.

* **One command for two events.** Both hooks run `roadkeep guard`, because the event is in
  the payload. A `roadkeep lint` in the `Stop` slot would exit 1, which the harness reads as
  a *non-blocking* error — the report would go to the user and never to the agent that wrote
  the drift, which is the one reader who can fix it in the same turn.
* **The matcher and the code agree.** The `PreToolUse` matcher lists the guarded tools, and
  :data:`~roadkeep.guarding.GUARDED_TOOLS` filters them again inside the command. Two lists
  that can disagree is exactly the failure this project exists to remove, so a test compares
  them rather than a reviewer.
* **`Bash` is matched, and answered with `ask`** (RK128). It used not to be, on the argument
  that catching one `sed -i` taxes every command — but the refusal claims the barrier owns
  these writes, so silence there was the claim being false. Nothing parses shell: a governed
  path mentioned in the command is the decidable half, and what the command does with it is
  the user's to say, since `deny` would refuse `git add` on a governed file.
* **Every hook has a timeout.** A `PreToolUse` hook is synchronous: an unbounded one turns a
  hung interpreter into a session that cannot write anything at all.
* **The hooks file is not declared, and that is what declaring it taught.** Both surfaces
  used to be named in the manifest on one argument — a declared path is one a test can check
  exists. But `hooks/hooks.json` at the plugin root is loaded by convention already, so the
  entry was a second reference to a loaded file and the loader failed the *whole plugin* over
  it: three hooks, five skills and the server, gone, on the first marketplace install. The
  convention was checkable all along. The MCP server stays declared, because its file is not
  where the convention looks — and because the convention *would* find the root `.mcp.json`,
  which names a launcher only this checkout has (RK322, measured below).
* **Both surfaces run the launcher the plugin ships**, so `/plugin install` is the whole setup
  and nothing has to be on PATH (RK24).
* **Declared twice, because a placeholder cannot be in two scopes.** `${CLAUDE_PLUGIN_ROOT}`
  is defined only for a plugin-provided config, and a project's own server must sit at the
  root as `.mcp.json` — so the file that served both roles started in neither here, and this
  repository, which writes the tool, was the one session with no `mcp__roadkeep__*` tool in
  it (RK81). The plugin's declaration moved beside the manifest, the root file became this
  project's, and a test holds them to one engine. Declaring is still not starting: the argv
  is run over real stdio, because JSON that parses is exactly what the broken state had.
* **The version is the module's.** This is the *only* second place the number is written
  (`pyproject.toml` reads the module, RK19), because `/plugin` shows a version to whoever
  installed it and "unknown" is not an answer somebody can pin. A duplicate held by a test
  is a duplicate; one held by review is a disagreement waiting for a release.
* **The marketplace entry states what the manifest cannot.** `marketplace.json` makes
  `/plugin install` reach this repository (RK26), and it carries a name, a source and a
  category — *not* the description, author, license, keywords or version, all of which
  `plugin.json` already states in the same commit. That rule is the same sentence as the one
  above: two copies of a description are two descriptions, and the one in the listing is the
  one nobody remembers to update.
* **The source is `./` because this repository is the plugin.** Shio publishes a marketplace
  whose plugin sits in a subdirectory; here the components (`hooks/`, `skills/`, `commands/`,
  `.claude-plugin/`) are at the root beside the package they run, so the plugin root is the
  repository root. A test resolves it rather than trusting the spelling.
"""

from __future__ import annotations

import json
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import conftest
import roadkeep
from roadkeep.cli import build_parser
from roadkeep.guarding import ASK_TOOLS, GUARDED_TOOLS, STOP_EVENTS, WRITE_TOOLS

HERE = Path(__file__).resolve().parents[1]
PLUGIN = HERE / "plugin"
MANIFEST = PLUGIN / ".claude-plugin" / "plugin.json"
HOOKS = HERE / "plugin" / "hooks" / "hooks.json"
#: The plugin's declaration, read by whoever installed it, and the one this repository
#: starts for itself (RK81). Two files because one placeholder cannot be both: a project
#: `.mcp.json` must live at the root under that exact name, and `${CLAUDE_PLUGIN_ROOT}` is
#: defined only for a plugin-provided config — left at the root, the declaration named a
#: variable nothing set here and the server was never launched in its own repository.
MCP = HERE / "plugin" / ".claude-plugin" / "mcp.json"
PROJECT_MCP = HERE / ".mcp.json"
SETTINGS = HERE / ".claude" / "settings.json"
MARKETPLACE = HERE / ".claude-plugin" / "marketplace.json"


def read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def declarations(event: str) -> list[dict]:
    """Every command declared for one event, matcher groups flattened."""
    return [
        hook
        for group in read(HOOKS)["hooks"].get(event, [])
        for hook in group["hooks"]
    ]


# -- the manifest ------------------------------------------------------------


def test_the_manifest_names_the_plugin_and_leaves_its_hooks_to_the_convention():
    """The hooks file is found by the loader, and naming it a second time cost every surface.

    This used to assert the opposite, on the argument that a declared path is one a test can
    check exists while a convention is not. The convention is checkable — `HOOKS.is_file()`
    is this line — and the declaration was not free: `hooks/hooks.json` at the plugin root is
    loaded *automatically*, so the manifest entry is a second reference to an already-loaded
    file, and the loader answers `Duplicate hooks file detected` by failing the **whole
    plugin**. Measured on the first marketplace install, in Turing and Shio: `× failed to
    load`, and with it the three hooks, the five skills and the server. The guard was gone,
    which is the one absence a session cannot notice — a hand-edit is simply allowed.

    So this holds the same rule `test_commands.py` already held for `./commands`, and for the
    same reason: a surface the loader finds by convention is declared by **not** declaring it.
    """
    manifest = read(MANIFEST)
    assert manifest["name"] == "roadkeep"
    assert manifest["description"]
    assert "hooks" not in manifest
    assert HOOKS.is_file()


def test_the_plugin_states_the_version_the_package_states(checkout):
    checkout.steady("plugin/.claude-plugin/plugin.json", "plugin/src/roadkeep/__init__.py")
    assert read(MANIFEST)["version"] == roadkeep.__version__


def test_the_plugin_points_at_the_repository_the_package_does():
    """`/plugin install` is the only route that shows these to somebody deciding to trust
    it, and the same two facts are asserted of the wheel in `tests/test_packaging.py`."""
    manifest = read(MANIFEST)
    assert manifest["license"] == "Apache-2.0"
    assert manifest["repository"] == "https://github.com/alegauss/roadkeep"


# -- the hook it installs ----------------------------------------------------


def test_the_matcher_lists_the_tools_the_command_filters_for():
    matchers = [group["matcher"] for group in read(HOOKS)["hooks"]["PreToolUse"]]
    assert len(matchers) == 1
    assert tuple(sorted(matchers[0].split("|"))) == tuple(sorted(GUARDED_TOOLS))


def test_the_matcher_reaches_the_bypass_the_barrier_used_to_claim(tmp_path):
    """RK128: `Bash` was unmatched, so the hook that prints "roadkeep owns its writes" said
    nothing at all to a `sed -i` on the same file. Matched now, and answered with `ask` — the
    payload the harness never resolves into a path is the one whose decision is not the
    hook's to make, and `deny` there would refuse `git add` on a governed file."""
    matcher = read(HOOKS)["hooks"]["PreToolUse"][0]["matcher"]
    assert "Bash" in matcher.split("|")
    assert set(ASK_TOOLS).isdisjoint(WRITE_TOOLS)


def test_the_turn_cannot_end_on_a_drifted_file():
    assert declarations("Stop"), "the `Bash` bypass would then be caught by nothing"
    # SubagentStop is handled by the command (STOP_EVENTS) and deliberately not declared:
    # a subagent's writes are in the files when the main turn ends, so the outer hook
    # already judges them, and a second run of `lint` per subagent buys nothing.
    assert "SubagentStop" in STOP_EVENTS
    assert "SubagentStop" not in read(HOOKS)["hooks"]


#: The plugin's own launcher, as a command line spells it (RK57). Everything before the
#: subcommand: an interpreter, and the script the plugin ships at its own root.
LAUNCHER = ("python", "${CLAUDE_PLUGIN_ROOT}/scripts/roadkeep.py")


def subcommand_of(command: str) -> str:
    """The CLI arguments a declared command passes, with the launcher stripped."""
    argv = shlex.split(command)
    assert tuple(argv[:2]) == LAUNCHER, command
    return build_parser().parse_args(argv[2:]).command


#: Every event this plugin declares a hook for. Named once, so a sixth event cannot be
#: added without the assertions below judging it.
EVENTS = ("SessionStart", "PreToolUse", "Stop")


def every_hook() -> list[dict]:
    return [hook for event in EVENTS for hook in declarations(event)]


def test_every_declared_command_is_one_the_cli_accepts():
    # The same argument `tests/test_surfaces.py` makes about the Action and the pre-commit
    # hook: a surface that drifts from the CLI fails a test instead of failing a session.
    commands = every_hook()
    assert len(commands) == 3
    for hook in commands:
        assert hook["type"] == "command"
        assert subcommand_of(hook["command"]) == "guard", hook["command"]


def test_no_event_is_declared_that_the_command_does_not_answer():
    assert set(read(HOOKS)["hooks"]) == set(EVENTS)


def test_the_write_path_is_announced_before_the_first_read(tmp_path):
    """RK82: the read side had no instrument, so the rule arrived after the `grep`.

    A session opened with a `grep` of the governed roadmap and a load of the skill in one
    batch of calls — the instruction not to read the file came back with the file. This is
    the one event that lands before any of it, and the assertion is that it says something.
    """
    assert declarations("SessionStart"), "the rule is then learned by breaking it again"
    finished = subprocess.run(
        [sys.executable, str(HERE / "plugin" / "scripts" / "roadkeep.py"), "-C", str(HERE), "guard"],
        input=json.dumps({"hook_event_name": "SessionStart", "cwd": str(HERE)}),
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert finished.returncode == 0, finished.stderr
    specific = json.loads(finished.stdout)["hookSpecificOutput"]
    assert specific["hookEventName"] == "SessionStart"
    assert "docs/ROADMAP.md" in specific["additionalContext"]


def test_one_command_answers_every_event():
    """The event is in the payload, so there is one entry point and one place to fix."""
    assert len({hook["command"] for hook in every_hook()}) == 1


def test_every_hook_bounds_how_long_it_may_block_the_write():
    for hook in every_hook():
        assert isinstance(hook.get("timeout"), int) and hook["timeout"] > 0, hook


# -- the MCP server it installs (RK24) ---------------------------------------


def test_the_manifest_points_at_the_server_it_ships():
    declared = PLUGIN / read(MANIFEST)["mcpServers"].removeprefix("./")
    assert declared == MCP and declared.is_file()


def test_the_declaration_decides_which_of_the_two_files_the_payload_launches():
    """The payload carries both, and this is the line that says which one runs (RK322).

    `.mcp.json` at a plugin root is a plugin surface by convention, exactly as
    `hooks/hooks.json` is, so the published tree declares this server twice — once beside the
    manifest for the plugin and once at the root for this repository (RK81). Which one an
    adopting session launched was the open question. Measured with
    `claude --plugin-dir <tree> mcp list`, from a project that is not this one:

    | manifest declares    | root `.mcp.json` names       | what launched                     |
    | -------------------- | ---------------------------- | --------------------------------- |
    | `.claude-plugin/…`   | `${CLAUDE_PROJECT_DIR:-.}`   | the declared file, connected      |
    | nothing              | `${CLAUDE_PROJECT_DIR:-.}`   | the root file, failed to connect  |
    | nothing              | `${CLAUDE_PLUGIN_ROOT}`      | the root file, connected          |
    | nothing              | `${CLAUDE_PLUGIN_ROOT:-.}`   | the root file, failed to connect  |

    So RK321's lesson does **not** generalise: naming `hooks/hooks.json` failed the whole
    plugin, and naming this one is the only thing that keeps the convention from starting a
    launcher path no adopter has. The line stays, and a test says so, because deleting it
    reads like the same tidy-up that fixed the hooks.

    The last row is why one file cannot serve both roots: `${VAR:-default}` is expanded from
    the environment, which has no `CLAUDE_PLUGIN_ROOT` in it, so the default reaches argv and
    the placeholder is never substituted. Each root gets the form its own scope resolves.
    """
    assert read(MANIFEST)["mcpServers"] == "./.claude-plugin/mcp.json"
    assert PROJECT_MCP.is_file(), "the file the convention finds when that declaration goes"
    assert ":-" not in read(MCP)["mcpServers"]["roadkeep"]["args"][0]
    assert "${CLAUDE_PLUGIN_ROOT}" not in json.dumps(read(PROJECT_MCP))


def test_one_server_named_for_the_package():
    """The name is a prefix an agent reads: the tools arrive as `mcp__roadkeep__add`. A
    second server here would be a second name for one engine."""
    assert list(read(MCP)["mcpServers"]) == ["roadkeep"]


def test_the_server_runs_a_command_line_the_cli_accepts():
    server = read(MCP)["mcpServers"]["roadkeep"]
    assert (server["command"], server["args"][0]) == LAUNCHER
    assert build_parser().parse_args(server["args"][1:]).command == "mcp"
    assert "env" not in server, "a server that needs configuration is one that fails silently"


# -- the same server, for the repository that writes it (RK81) ----------------


def test_this_repository_declares_the_server_for_itself_too():
    """The tool an agent cannot reach is the tool it works around.

    Measured: a whole session here drove the CLI through Bash, excavating flags with
    `--help`, because no `mcp__roadkeep__*` tool was offered. The plugin was installed for
    a different project, and the declaration at this root named `${CLAUDE_PLUGIN_ROOT}` —
    which only a plugin-provided config defines, so nothing could have started it.
    """
    server = read(PROJECT_MCP)["mcpServers"]["roadkeep"]
    assert server["args"][0] == "${CLAUDE_PROJECT_DIR:-.}/plugin/scripts/roadkeep.py"
    assert build_parser().parse_args(server["args"][1:]).command == "mcp"


def test_the_two_declarations_differ_only_in_where_the_launcher_is():
    """One engine, two roots. Anything else that drifts apart is a second server."""
    plugin = read(MCP)["mcpServers"]
    project = read(PROJECT_MCP)["mcpServers"]
    rooted = json.dumps(project).replace("${CLAUDE_PROJECT_DIR:-.}/plugin", "${CLAUDE_PLUGIN_ROOT}")
    assert json.loads(rooted) == plugin


def test_the_repository_approves_its_own_server_so_it_starts_unasked():
    """A project `.mcp.json` waits for approval, and a server awaiting approval is a
    server that never ran — which is indistinguishable, from the session's side, from the
    one that was never declared."""
    assert read(SETTINGS)["enabledMcpjsonServers"] == ["roadkeep"]


def test_the_declared_command_starts_and_offers_the_tools(tmp_path):
    """Declared is not started: this runs the argv the config states, over real stdio.

    Every assertion above reads JSON, and JSON that parses is what RK81 already had. The
    only proof that a tool reaches a client is a client's two messages getting answers.
    """
    server = read(MCP)["mcpServers"]["roadkeep"]
    argv = [
        sys.executable if server["command"] == "python" else server["command"],
        *(part.replace("${CLAUDE_PLUGIN_ROOT}", str(PLUGIN)) for part in server["args"]),
    ]
    conversation = "\n".join(
        json.dumps(message)
        for message in (
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        )
    )
    finished = subprocess.run(
        argv, input=conversation + "\n", cwd=tmp_path, capture_output=True, text=True, check=False
    )
    assert finished.returncode == 0, finished.stderr
    answers = [json.loads(line) for line in finished.stdout.splitlines() if line.strip()]
    assert answers[0]["result"]["serverInfo"]["name"] == "roadkeep"
    offered = {tool["name"] for tool in answers[1]["result"]["tools"]}
    assert {"add", "ship", "brief", "pick", "lint"} <= offered


# -- and it runs what the plugin carries (RK57) -------------------------------


def test_both_surfaces_run_the_launcher_the_plugin_ships():
    """`/plugin install` is the whole setup: no `pip install`, nothing on PATH.

    The path is `${CLAUDE_PLUGIN_ROOT}`-relative because that is what the harness
    substitutes, and asserted to exist because a plugin whose hook points at a missing file
    installs cleanly and then does nothing at all — which is how this was found.
    """
    launcher = HERE / "plugin" / "scripts" / "roadkeep.py"
    assert launcher.is_file()
    assert LAUNCHER[1].endswith("/scripts/roadkeep.py")
    declared = [hook["command"] for hook in every_hook()]
    declared.append(" ".join([read(MCP)["mcpServers"]["roadkeep"]["command"], *read(MCP)["mcpServers"]["roadkeep"]["args"]]))
    for command in declared:
        assert "${CLAUDE_PLUGIN_ROOT}" in command, command
        assert "roadkeep guard" not in command and "roadkeep mcp" not in command


def test_the_launcher_prefers_the_source_it_ships_over_anything_installed():
    # Position 0, not `append`: a plugin that silently ran an older installed copy would
    # report this version through `/plugin` while another one answered.
    source = (HERE / "plugin" / "scripts" / "roadkeep.py").read_text(encoding="utf-8")
    assert "sys.path.insert(0," in source
    assert '"src"' in source


def test_the_launcher_runs_from_any_directory(tmp_path, checkout):
    """A subprocess, because the whole claim is about a process the harness starts."""
    # Which is the reading that makes this one drift: the child imports the tree as it is now
    # and this compares against what the parent imported at collection (RK263).
    checkout.steady("plugin/src/roadkeep/__init__.py")
    finished = subprocess.run(
        [sys.executable, str(HERE / "plugin" / "scripts" / "roadkeep.py"), "--version"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert finished.returncode == 0, finished.stderr
    assert finished.stdout.strip().startswith(f"roadkeep {roadkeep.__version__} (")


def test_the_launcher_names_the_tree_it_ran_and_not_only_its_number(tmp_path):
    """RK79: a cache and a checkout both answer `0.1.0`, so the number cannot be the answer.

    The launcher is the surface where the two diverge — the hook and the MCP server go
    through it while `python -m roadkeep.cli` does not — so this asserts the directory it
    printed is the `src/` it put first on `sys.path`, and not whatever else was importable.
    """
    finished = subprocess.run(
        [sys.executable, str(HERE / "plugin" / "scripts" / "roadkeep.py"), "--version"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert finished.returncode == 0, finished.stderr
    assert str(HERE / "plugin" / "src" / "roadkeep") in finished.stdout


# -- the marketplace that installs it (RK26) ---------------------------------


def test_the_marketplace_offers_this_plugin_and_nothing_else():
    marketplace = read(MARKETPLACE)
    assert marketplace["$schema"].endswith("marketplace.schema.json")
    assert marketplace["name"] == "alegauss" and marketplace["owner"]["name"]
    # One entry, under the name the manifest states: a listing that renames the plugin is a
    # second name for it, and `/plugin install <name>@alegauss` is the one an install pins.
    entry, = marketplace["plugins"]
    assert entry["name"] == read(MANIFEST)["name"]


def test_the_source_resolves_to_the_directory_holding_the_manifest():
    """`./plugin` and not the checkout (RK1699): an install copies the source directory whole,
    honours no ignore file and may read nothing above it, so the payload has its own directory
    and the rest of the tree — the desktop app, the tests, the site — stays behind."""
    entry, = read(MARKETPLACE)["plugins"]
    # Relative to the marketplace *root* — the checkout — and not to `.claude-plugin/`,
    # which is where the file happens to sit.
    root = (HERE / entry["source"]).resolve()
    assert root == PLUGIN
    assert (root / ".claude-plugin" / "plugin.json").is_file()


def test_what_an_install_copies_is_the_payload_and_nothing_else():
    """RK1699's measurement, held: the tracked tree was 14.7 MiB with `gui/` at 4.8 of it, and
    the cache copy of `./` was all of that. `plugin/` measured 4.07 MiB when it moved.

    Read off git and not the disk, because an install copies a clone and a clone carries what
    is tracked — a `__pycache__` here is this machine's. The bound is loose on purpose: it is
    here to catch a directory coming back into the payload, not to price one more module."""
    tracked = conftest.git(PLUGIN, "ls-files", "-z", "--", ".").split("\0")
    files = [PLUGIN / one for one in tracked if one]
    assert files, "git lists nothing under plugin/, so this measures nothing"
    tops = {Path(one).parts[0] for one in tracked if one}
    # And the two files Codex reads at the plugin root (RK1736): its portable manifest and server.
    allowed = {".claude-plugin", "commands", "hooks", "scripts", "skills", "src"}
    assert tops <= allowed | {".codex-plugin", "mcp.json"}, tops
    written = sum(one.stat().st_size for one in files)
    assert written < 6 * 1024 * 1024, f"{written / 1048576:.2f} MiB"


def test_every_surface_the_payload_ships_has_frontmatter_a_parser_accepts():
    """The loader's reader, against ours, over every file whose head decides how it loads.

    `conftest.frontmatter` refuses what YAML refuses — that is the fix RK331 needed, because
    the two readers it replaced split on the first colon and certified two files the loader
    was dropping whole. A rule stated in a helper is still a rule one project believes, so
    where `pyyaml` is installed this holds the helper's answer against a real parse: same
    keys, same values, no field the helper invented and none the parser lost.

    `pyyaml` is a test-only import and skipped where absent, the way the corpora tests skip
    an unpinnable checkout. What does not skip is the rule: the helper runs either way, in
    every test that reads a description, so a machine without the parser still refuses.
    """
    yaml = pytest.importorskip("yaml", reason="pyyaml is not installed")
    surfaces = sorted(PLUGIN.glob("skills/*/SKILL.md")) + sorted(PLUGIN.glob("commands/*.md"))
    assert len(surfaces) >= 5, surfaces
    for path in surfaces:
        head = path.read_text(encoding="utf-8").split("---\n", 2)[1]
        parsed = yaml.safe_load(head)
        assert isinstance(parsed, dict), path.name
        assert conftest.frontmatter(path) == {key: str(value) for key, value in parsed.items()}


def test_the_plugin_root_carries_no_context_file_of_this_repositorys_own():
    """The payload is the tree, so the root is a namespace this repository shares (RK323).

    `claude plugin validate --strict` on the published tree said it in one line: *"CLAUDE.md
    at the plugin root is not loaded as project context. To ship context with your plugin,
    use a skill instead."* Which was already the design — the write path is
    `skills/roadkeep/SKILL.md` (RK23) — so the warning named a file doing its *other* job,
    and every run of the validator spent it on a false alarm. Two real errors were in the
    same output.

    Nothing can be kept out of the payload: a marketplace install is a clone of the tree,
    measured in `~/.claude/plugins/cache`, and no manifest field excludes a path. What can
    move is the file. `./.claude/CLAUDE.md` is loaded in this checkout exactly as a root one
    is, and `.claude/` is a directory the plugin loader looks in for nothing at all — which
    is the same repair the two roles of `.mcp.json` do not have (RK322), because a project's
    own server must sit at the root under that exact name.
    """
    assert not (HERE / "CLAUDE.md").exists()
    context = HERE / ".claude" / "CLAUDE.md"
    assert context.is_file()
    # The import is relative to the file holding it, so the move is what makes `../` right.
    assert "@../agents.md" in context.read_text(encoding="utf-8")
    assert (HERE / "agents.md").is_file()


def test_the_entry_states_nothing_the_manifest_already_states():
    """The listing and the manifest travel in one commit, so a description repeated here is
    the copy that goes stale — and a version repeated here is a third place to bump."""
    entry, = read(MARKETPLACE)["plugins"]
    manifest = read(MANIFEST)
    duplicated = sorted(set(entry) & set(manifest) - {"name"})
    assert duplicated == [], duplicated
    assert "version" not in entry
    # What is left is about the *listing* and has nowhere else to live.
    assert set(entry) == {"name", "source", "category"}


# -- the loader's own reader, on the whole payload (RK332) --------------------


def test_the_payload_passes_the_loaders_own_validator(tmp_path):
    """Every assertion above is this repository reading its own files. This one is not.

    JSON that parses is what RK81 had, and frontmatter the tests could read is what RK331
    had: three defects in this family were found by running `claude plugin validate` once,
    by hand, long after the surfaces shipped. So the fix for the class is to run it here —
    the reader that decides how a session loads, against the tree that gets published.

    **Not on this directory, which answers as something else.** `claude plugin validate .`
    on this checkout reports *"Validating marketplace manifest"* and passes without walking a
    single component: `marketplace.json` is found first and the listing is all it checks.
    That is why nobody had run it on the payload — the obvious command on the obvious path
    validates the wrong artefact. An install resolves `source: "./plugin"` to the plugin, so
    the copy below is that directory, the tree a session actually loads.

    `--strict` because the warnings are the half that names the payload boundary (RK323), and
    the copy is the whole of `plugin/` because that is what the payload is: no manifest field
    excludes a path, so a surface added there is one this validates without being told.

    Skipped where the CLI is absent, which is every adopting project's CI and possibly this
    one. A check that skips there and holds on the machine that publishes the plugin is worth
    more than one nobody can run at all — the argument `test_corpora` already makes.
    """
    claude = shutil.which("claude")
    if claude is None:
        pytest.skip("the `claude` CLI is not on PATH, so the loader's own reader cannot run")

    def validate(tree: Path) -> tuple[int, str]:
        finished = subprocess.run(
            [claude, "plugin", "validate", "--strict", str(tree)],
            capture_output=True,
            # `text=True` decodes with the *locale* codec, which on the machine that publishes
            # this plugin is cp1252 — and the validator answers in UTF-8. The clean run is
            # ASCII and passed; the control run below reports `✘` and `❯`, whose UTF-8 carries
            # `0x9d`, which cp1252 has no character for. So the reader thread raised
            # `UnicodeDecodeError` and the check RK334 added a CI job to stop skipping could
            # not run at all on Windows. `errors="replace"` because this string is a report
            # asserted on and printed: a codec must never be what fails an assertion about
            # the payload. Same argument as `_force_utf8` in `cli.py`, one process out.
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        return finished.returncode, finished.stdout + finished.stderr

    payload = tmp_path / "payload"
    # `plugin/` and nothing above it, which is what an install copies since RK1699 — and it
    # carries no listing, which is the root's.
    shutil.copytree(
        PLUGIN,
        payload,
        ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", ".ruff_cache"),
    )
    assert not (payload / ".claude-plugin" / "marketplace.json").exists()
    code, reported = validate(payload)
    assert code == 0, reported

    # A clean run prints one line about the manifest and nothing about the surfaces, so that
    # pass is no evidence it read one. This is: the same command, the same tree, one surface's
    # frontmatter broken. Not the way RK331 was broken any more — a plain scalar with a colon
    # in it — because the validator stopped refusing that (measured on Claude Code 2.1.336, a
    # pass), and a control the reader accepts proves nothing. An unterminated quote is a parse
    # error to every YAML reader, so this holds whichever one the validator ships next.
    broken = payload / "commands" / "lint.md"
    broken.write_text(
        broken.read_text(encoding="utf-8").replace("description: Check", 'description: "Check'),
        encoding="utf-8",
    )
    code, reported = validate(payload)
    assert code != 0, reported
    assert "frontmatter" in reported.lower(), reported


# -- the Codex package (RK1736, measured under RK1737) ----------------------------

PORTABLE = PLUGIN / ".codex-plugin" / "plugin.json"
CODEX_MCP = PLUGIN / "mcp.json"


def test_the_codex_manifest_states_what_the_claude_one_states(checkout):
    """Codex 0.167 reads `.codex-plugin/plugin.json` and, without one, falls back to the Claude
    manifest — whose server it then fails to start. Measured: a root `plugin.json` was never
    read. One package, so the identity is one fact written twice and held here."""
    checkout.steady("plugin/.codex-plugin/plugin.json", "plugin/src/roadkeep/__init__.py")
    portable, claude = read(PORTABLE), read(MANIFEST)
    for key in ("name", "version", "license", "repository", "homepage", "author", "keywords"):
        assert portable[key] == claude[key], key
    assert portable["version"] == roadkeep.__version__
    assert portable["mcpServers"] == "./mcp.json" and portable["skills"] == "./skills/"
    assert (PLUGIN / "skills" / "roadkeep" / "SKILL.md").is_file()
    assert "commands" not in portable
    assert not (PLUGIN / "plugin.json").exists(), "the root manifest Codex never read is gone"


def test_the_codex_server_finds_its_own_copy_and_names_no_variable():
    """Measured: Codex starts a plugin's server in the session's directory and expands neither
    `${PLUGIN_ROOT}` nor `${CLAUDE_PLUGIN_ROOT}` in its arguments, and passes it no variable
    naming the plugin. So the declaration locates the newest cached copy itself."""
    servers = read(CODEX_MCP)["mcpServers"]
    assert list(servers) == ["roadkeep"]
    server = servers["roadkeep"]
    assert server["type"] == "stdio" and server["command"] == "python"
    flag, code = server["args"]
    assert flag == "-c" and "${" not in code and "'scripts','roadkeep.py'" in code
    assert "cwd" not in server, "the session's directory is what binds the project (RK1732)"
    assert not (PLUGIN / ".mcp.json").exists()


def _cached(tmp_path: Path, version: str = roadkeep.__version__) -> Path:
    """The package as Codex unpacks it, under a Codex home of its own."""
    copy = tmp_path / "codex" / "plugins" / "cache" / "alegauss" / "roadkeep" / version
    shutil.copytree(PLUGIN, copy, ignore=shutil.ignore_patterns("__pycache__"))
    return copy


def _adopter(tmp_path: Path) -> Path:
    project = tmp_path / "adopter project"
    (project / "docs").mkdir(parents=True)
    (project / "roadkeep.toml").write_text(
        'prefix = "AD"\n[files]\nroadmap = "docs/ROADMAP.md"\n', encoding="utf-8"
    )
    (project / "docs" / "ROADMAP.md").write_text("# Roadmap\n", encoding="utf-8")
    return project


def test_a_clean_copy_of_the_package_guards_a_codex_patch(tmp_path):
    """The hook Codex discovers is the plugin's `hooks/hooks.json`; it sets `CLAUDE_PLUGIN_ROOT`
    for compatibility, and the guard tells the host by its turn id (RK1731)."""
    import os

    copy, project = _cached(tmp_path), _adopter(tmp_path)
    group = read(copy / "hooks" / "hooks.json")["hooks"]["PreToolUse"][0]
    command = group["hooks"][0]["command"].replace("${CLAUDE_PLUGIN_ROOT}", copy.as_posix())
    payload = {
        "hook_event_name": "PreToolUse",
        "tool_name": "apply_patch",
        "tool_input": {"command": "*** Begin Patch\n*** Delete File: docs/ROADMAP.md\n*** End Patch\n"},
        "cwd": str(project),
        "turn_id": "t",
    }
    done = subprocess.run(
        shlex.split(command),
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=project,
        env={**os.environ, "CLAUDE_PLUGIN_ROOT": str(copy), "PLUGIN_ROOT": str(copy)},
        check=True,
    )
    assert json.loads(done.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_a_clean_copy_of_the_package_serves_the_project_it_starts_in(tmp_path):
    import os

    older = _cached(tmp_path, "0.0.1")
    (older / "scripts" / "roadkeep.py").write_text("raise SystemExit('the older copy ran')\n")
    _cached(tmp_path)
    project = _adopter(tmp_path)
    server = read(PLUGIN / "mcp.json")["mcpServers"]["roadkeep"]
    talk = "".join(
        json.dumps({"jsonrpc": "2.0", **m}) + "\n"
        for m in (
            {"id": 1, "method": "initialize", "params": {}},
            {"id": 2, "method": "tools/call", "params": {"name": "list", "arguments": {}}},
        )
    )
    done = subprocess.run(
        [sys.executable, *server["args"]], input=talk, capture_output=True, text=True,
        encoding="utf-8", cwd=project, check=True,
        env={**os.environ, "CODEX_HOME": str(tmp_path / "codex")},
    )
    answers = [json.loads(line) for line in done.stdout.splitlines()]
    assert answers[0]["result"]["serverInfo"]["version"] == roadkeep.__version__
    assert not answers[1]["result"].get("isError"), answers[1]
    assert str(project.resolve()) in done.stderr
