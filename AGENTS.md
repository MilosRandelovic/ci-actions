# Agent notes — ci-actions

This file applies to the entire repository. Keep it synchronised with what the actions do: their refusals, what they change in a consumer's repository, and how they are tested.

## Role

- Shared composite GitHub Actions for Miloš's personal repositories, referenced as `MilosRandelovic/ci-actions/actions/<name>@main`. A consumer, or consuming repository, is one of those repositories whose workflows use the actions or are to move to them.
- The repository is public because a private repository's actions cannot be used from a public one, and several consumers are public. Nothing here may hold a secret, a private hostname or a detail of a private repository; a caller passes its own token or key as an input.
- Scope is toolchain setup and the version, tag and release steps of a release workflow. Build, lint and test steps stay in each consuming repository, because what a repository validates is its own contract (its `AGENTS.md` Validation block) and a shared job would hide it.

## Architecture

- One directory per action under `actions/`, holding `action.yml` and any script it runs. Every action is a composite action. The one file beside the directories, `actions/version-form`, is under Contracts and fixtures.
- Logic longer than a line lives in a POSIX `sh` script beside the `action.yml`, run as `sh "$GITHUB_ACTION_PATH/<script>"`, because a script can be run by a test and linted by shellcheck and an inline command cannot. The scripts are `sh`, not bash, because they also run in job containers that have no bash.
- A script reads its inputs from the environment and writes its outputs to `GITHUB_OUTPUT`, and a variable for the job's later steps to `GITHUB_ENV`. It reports a refusal as a `::error::` line on stderr and exits non-zero before it has written either.
- `actions-examples/` holds complete workflows that use the actions. They are documentation and are not run here, but they are copied into consumers, so the validator holds their steps to the same step rules as the actions'.

## Conventions

- The common, shell, Python and documentation standards of the personal workspace apply. They live in a private repository, so they are named here and not linked.
- Departures from the shell standard: `tag.sh`, `release.sh` and `install.sh` change something outside the checkout (a pushed tag, a release with its tag, an installed package) and take no `--dry-run`, which Miloš chose on 2026-12-07 to keep the scripts small, so do not add one; and a re-run of `tag.sh` or `release.sh` is not always a no-op, since `tag.sh` refuses a tag the checkout already has and GitHub refuses a second release for a tag, so that no tag or release is moved or overwritten. `configure-private-module.sh` takes no `--dry-run` either: it changes the home directory and git's global settings, which a hosted runner throws away with the job.
- An input's description and default are written in `action.yml`, which is right where the README disagrees. The README names each action's inputs and outputs and explains behaviour; its table and its `Inputs:` and `Outputs:` lines are kept by hand, and `test/validate-actions.py` holds the examples to the action directories.
- A new action needs a very strong reason and Miloš's confirmation of that action before it is written, which he made mandatory on 2027-01-01. Always analyse first whether changing an existing action suits better, with an input, an output or a step, and give him that analysis with the proposal. Each action is one more contract with the repositories that use it, and one more step their workflows have to put in the right place. A private Go module, for example, is two inputs of `setup-go`, because an action of its own would have to run before `setup-go` in every workflow that needs it.
- An action takes an input, or gives an output, only when a workflow of a consuming repository needs it, which Miloš chose on 2026-12-24. Adding one later breaks nobody and removing one breaks its callers, so an input arrives with its first caller. The one exception is `git-version-tag`, which no consumer's workflow uses and Miloš kept on 2026-12-24 for a consumer that tags without releasing.
- Where a toolchain's version comes from:
  - The uv and Python versions `setup-python` installs when a caller names none are the defaults of its inputs, so an edit here moves every consumer that uses the action and does not pass its own; a repository that needs another version passes `uv-version` or `python-version`.
  - `python-version` also decides the Python uv uses, over a project's own `.python-version`, which Miloš chose on 2026-12-24, so a caller that passes none runs on the default; the README's setup-python section says how.
  - An example passes neither `uv-version` nor `python-version`, because an example is copied and a version written in it would pin the copy; nothing checks that, so only discipline holds it.
  - The Go, Node.js and Flutter versions are pinned in each repository, in `go.mod`, `.nvmrc` and `.fvmrc`, which the actions read, except that `setup-node`'s `node-version` wins when a caller passes it.
- Third-party actions are referenced at a major version tag, as the consuming repositories do. Miloš chose this over commit pins on 2026-12-06; the exposure is that a moved tag changes what runs with a caller's token.

## Safety invariants

- Never put a `${{ }}` expression inside a `run:` command, in an action, an example or this repository's own workflow. The expression is pasted into the script text before the shell reads it, so a caller's value can run as code. Pass every value through `env:` (or `with:` for a used action). `test/validate-actions.py` enforces this in each of them. It reads `run:` commands only: `git-version-check`'s `version-command` is a command by design, passed through `with:` and run by `sh -c`, so a caller that builds it from an expression holding someone else's text runs that text, and nothing here can check a caller.
- Every third-party action is referenced at a version. `test/validate-actions.py` rejects a reference with none, in actions, examples and the workflow.
- What `git-version-auto` and the actions that tag, release or open a pull request refuse:
  - `git-version-tag` refuses an empty or invalid tag and one that already exists in the checkout, and never forces its push, so `origin` refuses a tag of that name that points elsewhere and no tag is moved.
  - `release-github` refuses, among others, an empty tag, a tag that is not `v` followed by a version and a `changelog` that does not exist; it creates a tag that does not exist on the checked-out commit, uses one that exists where it is, and leaves a second release for the same tag to GitHub to refuse.
  - `homebrew-tap-pr` refuses an empty tag and a kind other than `formula` or `cask`.
  - `git-version-auto` changes nothing in the repository. It refuses a shallow checkout, a repository with no tag of the form `v1.2.3`, and a checked-out commit that already carries the latest tag of the form `v1.2.3` or that the tag does not lead to, so a re-run of an old release gets no version.
- Do not name the repositories or tooling of an organisation Miloš works for or with anywhere in this repository, because it is public and a name here would publish an association that is not this repository's to publish. Referencing a public action in a `uses:` line is not such an association.

## Contracts and fixtures

- Every action's inputs, outputs and defaults are a contract with the repositories that use it. A change to one reaches every consumer that uses the action at its next run, since the action is referenced at `@main`. Keep such a change backward compatible, or change the consumers in the same piece of work and say so in the pull request.
- The title, commit message and branch name `homebrew-tap-pr` gives its pull request are part of that contract, because a consumer's own workflow may match on them. Nothing here matches on them and nothing checks them.
- The label names `git-version-auto` reads (`semver:major`, `semver:minor`, `semver:patch` and `semver:none`) are part of that contract too: each consumer that uses the action creates those labels by hand, and a renamed one here would read as no label there, which is a minor bump. A commit pushed without a pull request counts as one labelled `semver:none`, which Miloš chose on 2026-12-26, so a direct push releases nothing by itself and never changes what the pull requests ask for. When GitHub lists several merged pull requests for one commit the highest label among them counts, which he chose on the same day because GitHub does not state the order it lists them in.
- The version form (`1.2.3` with an optional suffix) is written once, in `actions/version-form`, as an extended regular expression anchored at its end. `check.sh` and `notes.sh` each read it from beside their own action's directory, so the tag `git-version-check` makes is always one `notes.sh` accepts; `next.sh` keeps its own, narrower pattern (`v` and three numbers with no leading zero, and no suffix), because a suffix leaves no part to bump and the shell reads a number with a leading zero as octal, so it does not read `actions/version-form`.

## Tests

- Tests are standard-library `unittest` modules named `test-*.py`; validators are named `validate-*.py`; `test/run-all.py` discovers both.
- A script test runs the script in a scratch directory, a git repository where the script works on one, never against a real remote.
  - `git`, `jq` and the POSIX tools are the machine's own, which Known exposures accounts for.
  - The cases that show `next.sh` or `notes.sh` stopping when git cannot list the tags, or `notes.sh` when `git log` fails, put a `git` in front that fails that one subcommand and is the machine's own for the rest.
  - A git failure a case can produce with a real repository or remote, such as an unreachable `origin`, uses the real git.
  - A guard that only a damaged repository reaches, such as `check.sh`'s on a tag lookup that fails for another reason than a missing tag, has no case, which Miloš chose on 2026-12-26.
- The cases of `configure-private-module.sh` fetch with the machine's own git through a stand-in `ssh` that records its arguments, and allow git no other protocol, so none reaches GitHub. They run outside a git repository, because there a lost `--global` fails and inside one it could pass. That Go fetches a private module through git's settings, and that GitHub accepts the key, is shown only by a workflow that gives `setup-go` a private module.
- The other tools a script would change something with, or whose presence it decides on, are stand-ins: `gh`, `uv` and the package installers record their arguments, `gh` also answers `next.sh`'s lookup of a commit's pull requests with the JSON a case stored for that commit, and for the installer script `sudo` records its arguments, `shellcheck` only has to exist and `id` prints the user a case asks for. That script's `PATH` holds the stand-ins alone, plus a link to the machine's `sed` in the case that prints its header.
- Every script an action runs has a test under `test/`; nothing checks that, so only discipline holds it.
- A script test builds the script's environment from the `env:` block of the step that runs it (`test/helpers.py`, `step_environment`), because a test that writes the variable names itself cannot see a name the action misspells.

## Known exposures

- `setup-flutter`'s `read-version.sh` needs `jq` to read `.fvmrc`. The hosted runners have `jq` and a job container may not; without it the script reports that `.fvmrc` holds no version.
- `git-version-auto`'s `next.sh` needs `gh` and `jq` to look up and read each commit's pull requests; a hosted runner has both and a job container may not. The JSON its test cases store stands for GitHub's answer, so that GitHub answers in that shape, and that a commit merged by a pull request is listed with it, is shown only by a workflow that uses the action. A merged commit that GitHub lists no pull request for counts as `semver:none`, and the job log names each commit counted that way: when nothing else in the range asks for a release, the run releases nothing in a job that passes and the next run looks the commit up again; when something does, the release goes out at the version the other pull requests give, which can be too low, and the commit is not looked up again, because it is then behind the new tag.
- `setup-go`'s `configure-private-module.sh`, which runs only for a caller with a private module, needs `git` and, when the module is downloaded, `ssh`; a hosted runner has both and a job container may not. GitHub's host key is written in the script, so when GitHub replaces that key every job that has to download the module fails, with ssh's message about the host key, until the script is changed or the `/etc/ssh/ssh_known_hosts` of the runner, or of the job container when the job runs in one, holds the new key.
- `release-github`'s `release.sh` needs `gh` to create the release. The hosted runners have `gh` and a job container may not; without it the shell's own "not found" stops the step, under `set -eu`.
- This repository's CI runs on the hosted Linux runner, where `sh` is dash and `awk`, `sed` and `wc` are the GNU or mawk builds. A local test run uses the developer's own `/bin/sh` and the BSD tools of macOS, so a pass on a Mac does not prove the runner's behaviour; a script avoids constructs that differ between the two (an empty search string in `awk`'s `index`, padded `wc` output read as text). Nothing here runs the scripts in a job container without bash, or on a macOS runner.
- Every action that uses a third-party action (the setup actions that install a toolchain, and `homebrew-tap-pr`) relies on that action accepting the inputs passed to it, which only a workflow that uses it proves. The scripts that `setup-go`, `setup-python`, `setup-flutter` and `homebrew-tap-pr` run beside the wrapped action are tested.
- A step's or a job's `if:` condition, in an action or an example, is evaluated only by GitHub Actions. Nothing here runs one.
- `check.sh` and `notes.sh` find `actions/version-form` one directory above their own. In a workflow run it is there only because the runner fetches the whole repository for an action referenced by a path in it, which only a workflow that uses the action proves.
- The version form admits a few suffixes that git cannot hold in a tag name, such as `1.2.3-a..b` or `1.2.3-rc.`; `git-version-check` reports such a tag as available, and the release then fails.
- `test/validate-actions.py` does not check these names: an output's `value:` naming a step or a step output that does not exist, an `inputs.<name>` in a `with:` block or an `if:` that the action does not declare, and an input an example passes or an output it reads. A misspelt one reads as empty in a workflow run, or leaves the input at its default, and fails nothing unless a script refuses that value, as each script that takes a tag refuses an empty one; an empty `exists`, or an empty `skip` in `release-auto-version.yml`, makes the release examples skip every later step in a job that passes. A script test catches the misspelling only in the `env:` block of the step that runs its script, and there only in a value that is one input; a value that is any other expression is supplied by the test and its expression is not read, and `release-github`'s `NOTES_FILE` is the one there is.
- The stand-ins for `uv` and the package installers always succeed, and so does the one for `gh` except where a case of `next.sh` makes its lookup fail, so no other case shows that a failure of the real tool fails its step.

## Release

- A merge to `main` is the release: a consumer that uses the actions references them at `@main`, so a change reaches it at its next run, with that workflow's own token. Miloš chose this on 2026-12-24 over a `v1` tag that moves, because that tag would have to be moved by hand after every merge.
- Every pull request that changes what an action does, takes or gives adds a line to `CHANGELOG.md` under the day the pull request was opened, in New Zealand time; a change to the tests or the documents alone adds none.

## Validation

```sh
uv sync --locked
uv run --locked yamllint --strict .
uv run --locked python test/run-all.py
shellcheck actions/*/*.sh
```
