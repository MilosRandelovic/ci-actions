# ci-actions

Shared composite GitHub Actions for Miloš's personal repositories. They cover what the repositories' workflows had each written out for themselves: setting up a toolchain at a pinned version, and the version, tag and release steps of a release workflow. Build, lint and test steps stay in each repository's own workflow.

## Usage

Reference an action from a workflow step:

```yaml
- uses: MilosRandelovic/ci-actions/actions/<action-name>@main
```

The repository is public, so public and private repositories can both use it. An action holds no secret: a caller passes its own token where one is needed.

## Available actions

| Action | What it does |
| --- | --- |
| [setup-go](#setup-go) | Installs Go at the version the module declares and downloads the module's dependencies |
| [setup-python](#setup-python) | Installs Python and a pinned uv, then creates the locked project environment |
| [setup-node](#setup-node) | Installs the Node.js version the repository pins, with the npm cache, and runs `npm ci` |
| [setup-flutter](#setup-flutter) | Installs the Flutter SDK the project pins in `.fvmrc`, with its cache, and fetches the dependencies at their locked versions |
| [setup-shellcheck](#setup-shellcheck) | Makes shellcheck available, installing it only when it is missing |
| [git-version-check](#git-version-check) | Reads the version a repository declares, derives its tag and says whether the tag exists |
| [git-version-tag](#git-version-tag) | Creates a lightweight tag on the checked-out commit and pushes it |
| [release-github](#release-github) | Creates the GitHub release for a tag, with notes from the commits since the previous version tag or from a file |
| [homebrew-tap-pr](#homebrew-tap-pr) | Opens the pull request that carries a formula or cask update into a tap |

Each section below names the action's inputs and outputs. Their descriptions and defaults are in the action's `action.yml`, which is the one place a default is written, so that a changed default cannot leave a stale copy here. Complete workflows that use the actions are in [actions-examples](actions-examples).

### setup-go

```yaml
- uses: MilosRandelovic/ci-actions/actions/setup-go@main
```

Inputs: `go-version`, `go-version-file`, `cache`, `download`, `working-directory`.

The Go version is read from the file `go-version-file` names unless `go-version` gives one, and the module's dependencies are downloaded unless `download` is `false`. The version file and the `go.sum` that keys the cache are looked up in the working directory; a module with no dependencies has no `go.sum`, and the wrapped action then warns and goes on without a cache.

### setup-python

```yaml
- uses: MilosRandelovic/ci-actions/actions/setup-python@main
  with:
    groups: dev
```

Inputs: `python-version`, `uv-version`, `sync`, `groups`, `working-directory`.

The uv version is the pin every repository shares. The sync, which runs unless `sync` is `false`, is `uv sync --locked`, so a stale lockfile fails the step; `groups` names dependency groups to include, separated by spaces.

### setup-node

```yaml
- uses: MilosRandelovic/ci-actions/actions/setup-node@main
```

Inputs: `node-version`, `node-version-file`, `registry-url`, `scope`, `install`, `working-directory`.

Installs the Node.js version pinned in `.nvmrc` (or another `node-version-file`, or the `node-version` given, which wins) with the npm cache keyed on `package-lock.json`, then runs `npm ci` unless `install` is `false`. `registry-url` and `scope` configure npm for a registry such as GitHub Packages; the token is the caller's to pass as `NODE_AUTH_TOKEN` in the `env` of every step that reaches the registry, this one included when `npm ci` installs a package from it.

### setup-flutter

```yaml
- uses: MilosRandelovic/ci-actions/actions/setup-flutter@main
```

Inputs: `flutter-version`, `channel`, `pub-get`, `working-directory`.

Installs the Flutter version the project pins in `.fvmrc` (or the `flutter-version` given, which wins) with its cache, and fails when there is neither. Then runs `flutter pub get --enforce-lockfile` unless `pub-get` is `false`, so a stale or missing `pubspec.lock` fails the step.

### setup-shellcheck

```yaml
- uses: MilosRandelovic/ci-actions/actions/setup-shellcheck@main
```

No inputs.

Does nothing when shellcheck is already on the PATH. Otherwise it installs with Homebrew where that exists, with `apt-get` directly when the job runs as root (as in a container), and with `sudo apt-get` on a hosted Linux runner.

### git-version-check

```yaml
- id: version
  uses: MilosRandelovic/ci-actions/actions/git-version-check@main
  with:
    version-file: scripts/common.sh
    version-pattern: '^SHORT_VERSION="(.*)"$'
```

Inputs: `version-file`, `version-pattern`, `version-command`, `tag-prefix`, `existing-tag`, `changelog`.

Outputs: `version`, `tag`, `exists`.

The version comes from one of two places. `version-file` with `version-pattern` reads it from a file: the pattern is an extended regular expression that matches the whole of the version's line, with one capture group around the version. `version-command` is a shell command that prints the version and nothing else, for a version only the built program knows. A value that is not of the form `1.2.3`, with an optional suffix such as `-beta.1`, fails the step.

`existing-tag` says what a tag that already exists means. `fail` stops the job, which is what a pull-request check wants: the version was not bumped. `report` sets the `exists` output and goes on, which is what a release workflow wants: a merge that did not bump the version releases nothing. Tags are fetched from `origin` first, so the checkout does not need them.

A release that fails after its tag is pushed does not finish on a re-run: the re-run finds the tag, and a workflow that gates its later steps on `exists`, as the release example does, skips what is left. Finish it by hand, or delete the tag and run again.

`changelog` names a file that must hold a `## [version]` heading for the version, alone on its line or followed by a space and more, such as a date.

### git-version-tag

```yaml
- uses: MilosRandelovic/ci-actions/actions/git-version-tag@main
  with:
    tag: ${{ steps.version.outputs.tag }}
```

Inputs: `tag`.

The job needs `contents: write` and a checkout that kept its credentials. The tag is lightweight. A tag that already exists is never moved: one in the checkout fails the step before anything is pushed, and the push is not forced, so `origin` refuses a tag of that name that points elsewhere.

### release-github

```yaml
- uses: MilosRandelovic/ci-actions/actions/release-github@main
  with:
    tag: ${{ steps.version.outputs.tag }}
    github-token: ${{ secrets.GITHUB_TOKEN }}
    assets: |
      Program.zip
```

Inputs: `tag`, `github-token`, `title`, `notes-file`, `assets`.

Outputs: `previous-tag`, `notes-file`.

The notes hold one line per commit since the previous version tag, merges left out. A version tag is the released tag's own prefix followed by a version of the form `1.2.3`, so a tag such as `nightly`, or one with another prefix, is never taken as the previous one. The prefix is the text before the longest such version the tag ends in, so digits at the end of a prefix are read as the start of the version: `app21.2.3` has the prefix `app` and the version `21.2.3`. The previous tag is the highest such tag other than the one being released, a pre-release such as `1.2.3-rc.1` ranking below `1.2.3`, which makes the notes the same before and after the new tag is created; a release on an older line while a higher version exists therefore starts its notes after that higher version. With no previous tag the notes hold the newest fifty commits.

A caller that writes its own notes, from a changelog for one, passes the file as `notes-file`; the notes are then not written from the commits and `previous-tag` is empty.

Without `notes-file` the checkout needs full history and tags (`fetch-depth: 0`); a shallow checkout fails the step. The tag may already exist, as it does after `git-version-tag`; a release that already exists for it is refused by GitHub. Asset paths are passed to `gh` as written, one per line, with no wildcard expansion, and each must be an existing file; `gh`'s `path#label` form for a display label is not supported.

### homebrew-tap-pr

```yaml
- uses: MilosRandelovic/ci-actions/actions/homebrew-tap-pr@main
  with:
    token: ${{ secrets.TAP_PAT }}
    tag: ${{ steps.version.outputs.tag }}
    kind: cask
    path: homebrew-tap
    add-paths: Casks/program.rb
```

Inputs: `token`, `tag`, `kind`, `path`, `add-paths`, `body`.

Outputs: `pull-request-url`.

The token must be able to push a branch and open a pull request in the tap. It is a personal access token, not the workflow's own `GITHUB_TOKEN`: that token cannot reach another repository, and a pull request it opens starts no workflow, so the tap's own checks would not run on the update. `path` is the tap checkout, which is the workflow's own checkout when it runs in the tap itself. Without `add-paths` the pull request carries every changed and untracked file under `path`, build output included, so name the formula or cask file. The commit message and title are `Update Homebrew <kind> for release <tag>`, and the branch is `release/update_<kind>_<tag>`. A tap whose release workflow runs on every merge can skip the merge of its own update by looking for that title anywhere in the merge commit's message, as the release example does with `contains`: a merge commit's message starts with `Merge pull request` and carries the title after it, so a test on how the message starts never matches.

## Development

```sh
uv sync --locked
uv run --locked yamllint --strict .
uv run --locked python test/run-all.py
shellcheck actions/*/*.sh
```

`test/validate-actions.py` holds every action to the same shape and keeps the table above and the examples in step with the action directories. The scripts an action runs live beside its `action.yml`, and each has a test that runs it as the action does, in a scratch directory: `git` runs for real in a scratch repository, with a scratch origin where the script fetches or pushes, `jq` is the machine's own, and `gh`, `uv` and the package installers are stand-ins that record what they were asked to do.

Adding an action: create `actions/<name>/action.yml`, keep any logic longer than a line in a script beside it with a test under `test/`, add a row and a section here, and use it in an example.
