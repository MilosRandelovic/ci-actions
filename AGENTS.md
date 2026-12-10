# Agent notes — ci-actions

This file applies to the entire repository. Keep it synchronised with what the actions do: their refusals, what they change in a consumer's repository, and how they are tested.

## Role

- Shared composite GitHub Actions for Miloš's personal repositories, referenced as `MilosRandelovic/ci-actions/actions/<name>@main`.
- The repository is public because a private repository's actions cannot be used from a public one, and several consumers are public. Nothing here may hold a secret, a private hostname or a detail of a private repository; a caller passes its own token as an input.
- Scope is toolchain setup and the version, tag and release steps of a release workflow. Build, lint and test steps stay in each consuming repository, because what a repository validates is its own contract (its `AGENTS.md` Validation block) and a shared job would hide it.

## Architecture

- One directory per action under `actions/`, holding `action.yml` and any script it runs. Every action is a composite action.
- Logic longer than a line lives in a POSIX `sh` script beside the `action.yml`, run as `sh "$GITHUB_ACTION_PATH/<script>"`, because a script can be run by a test and linted by shellcheck and an inline command cannot. The scripts are `sh`, not bash, because they also run in job containers that have no bash.
- A script reads its inputs from the environment and writes its outputs to `GITHUB_OUTPUT`. It reports a refusal as a `::error::` line on stderr and exits non-zero before it has written any output.
- `actions-examples/` holds complete workflows that use the actions. They are documentation and are not run here, but they are copied into consumers, so the validator holds their steps to the same step rules as the actions'.

## Conventions

- The common, shell, Python and documentation standards of the personal workspace apply. They live in a private repository, so they are named here and not linked.
- Departures from the shell standard: `tag.sh`, `release.sh` and `install.sh` change something outside the checkout (a pushed tag, a release, an installed package) and take no `--dry-run`, which Miloš chose on 2026-12-07 to keep the scripts small, so do not add one; and a re-run of `tag.sh` or `release.sh` is not always a no-op, since `tag.sh` refuses a tag the checkout already has and GitHub refuses a second release for a tag, so that no tag or release is moved or overwritten.
- An input's description and default are written in `action.yml` only. The README names each action's inputs and outputs and explains behaviour; `test/validate-actions.py` holds the table and the examples to the action directories; the `Inputs:` and `Outputs:` lines are kept by hand.
- Version pins that every consumer shares (the uv version and the default Python version) are defaults of the setup actions, so one edit here moves them everywhere. An example does not override one; nothing checks that, so only discipline holds it. The Node.js and Flutter versions are pinned in each repository, in `.nvmrc` and `.fvmrc`, which the actions read.
- Third-party actions are referenced at a major version tag, as the consuming repositories do. Miloš chose this over commit pins on 2026-12-06; the exposure is that a moved tag changes what runs with a caller's token.

## Safety invariants

- Never put a `${{ }}` expression inside a `run:` command, in an action, an example or this repository's own workflow. The expression is pasted into the script text before the shell reads it, so a caller's value can run as code. Pass every value through `env:` (or `with:` for a used action). `test/validate-actions.py` enforces this in each of them.
- Every third-party action is referenced at a version. `test/validate-actions.py` rejects a reference with none, in actions, examples and the workflow.
- `git-version-tag` refuses an empty or invalid tag and one that already exists in the checkout, and never forces its push, so `origin` refuses a tag of that name that points elsewhere and no tag is moved. `release-github` refuses, among others, an empty tag and, when it writes the notes from the commits, a tag that does not end in a version (with `notes-file` the tag's form is the caller's to check); it is built to run after the tag exists, and leaves a second release for the same tag to GitHub to refuse.
- Do not name the repositories or tooling of an organisation Miloš works for or with anywhere in this repository, because it is public and a name here would publish an association that is not this repository's to publish. Referencing a public action in a `uses:` line is not such an association.

## Contracts and fixtures

- Every action's inputs, outputs and defaults are a contract with the repositories that use it. A change to one reaches every consumer at its next run, since consumers reference `@main`. Keep such a change backward compatible, or change the consumers in the same piece of work and say so in the pull request.
- The title, commit message and branch name `homebrew-tap-pr` gives its pull request are part of that contract, because a tap's release workflow looks for the title to skip its own update. Nothing checks them, so change one only together with the taps and the examples' skip condition.
- The version form (`1.2.3` with an optional suffix) is written in `check.sh` and in `notes.sh`, since each action stands alone; `test_version_form_is_the_one_git_version_check_accepts` in `test/test-release-github.py` holds the two to one expression.

## Tests

- Tests are standard-library `unittest` modules named `test-*.py`; validators are named `validate-*.py`; `test/run-all.py` discovers both.
- A script test runs the script in a scratch directory, a git repository where the script uses git, never against a real remote. `git`, `jq` and the POSIX tools are the machine's own, which Known exposures accounts for.
- The other tools a script would change something with, or whose presence it decides on, are stand-ins: `gh`, `uv` and the package installers record their arguments, and for the installer script `sudo` records its arguments, `shellcheck` only has to exist and `id` prints the user a case asks for. That script's `PATH` holds the stand-ins alone, plus a link to the machine's `sed` in the case that prints its header.
- Every script an action runs has a test under `test/`; nothing checks that, so only discipline holds it.
- A script test builds the script's environment from the `env:` block of the step that runs it (`test/helpers.py`, `step_environment`), because a test that writes the variable names itself cannot see a name the action misspells.
- A test module's docstring names as proved only what a case in that file kills. A branch with no case is listed there as not proved; a docstring with no such list claims every branch of its subject has a case, the subject being the scripts or module its docstring names; a step's `if:` condition and a wrapped third-party action are never part of it (Known exposures).

## Known exposures

- `setup-flutter`'s `read-version.sh` needs `jq` when it reads `.fvmrc`, that is when no `flutter-version` is given. The hosted runners have `jq` and a job container may not; without it the script reports that `.fvmrc` holds no version.
- This repository's CI runs on the hosted Linux runner, where `sh` is dash and `awk`, `sed` and `wc` are the GNU or mawk builds. A local test run uses the developer's own `/bin/sh` and the BSD tools of macOS, so a pass on a Mac does not prove the runner's behaviour; a script avoids constructs that differ between the two (an empty search string in `awk`'s `index`, padded `wc` output read as text). Nothing here runs the scripts in a job container without bash, or on a macOS runner.
- Every action that uses a third-party action (the setup actions that install a toolchain, and `homebrew-tap-pr`) relies on that action accepting the inputs passed to it, which only a workflow that uses it proves. The scripts that `setup-python`, `setup-flutter` and `homebrew-tap-pr` run beside the wrapped action are tested.
- A step's or a job's `if:` condition, in an action or an example, is evaluated only by GitHub Actions. Nothing here runs one.

## Validation

```sh
uv sync --locked
uv run --locked yamllint --strict .
uv run --locked python test/run-all.py
shellcheck actions/*/*.sh
```
