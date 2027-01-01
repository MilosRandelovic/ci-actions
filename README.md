# ci-actions

Shared composite GitHub Actions for Miloš's personal repositories. They cover what the repositories' workflows had each written out for themselves: setting up a toolchain at a pinned version, and the version, tag and release steps of a release workflow. Build, lint and test steps stay in each repository's own workflow.

## Usage

Reference an action from a workflow step:

```yaml
- uses: MilosRandelovic/ci-actions/actions/<action-name>@main
```

The repository is public, so public and private repositories can both use it. An action holds no secret: a caller passes its own token or key where one is needed.

## Available actions

| Action | What it does |
| --- | --- |
| [setup-go](#setup-go) | Installs Go at the version the module declares and downloads the module's dependencies, a private one included when its key is given |
| [setup-python](#setup-python) | Installs Python and a pinned uv, then creates the locked project environment |
| [setup-node](#setup-node) | Installs the Node.js version the repository pins, with the npm cache, and runs `npm ci` |
| [setup-flutter](#setup-flutter) | Installs the Flutter SDK the project pins in `.fvmrc`, with its cache, and fetches the dependencies at their locked versions |
| [setup-shellcheck](#setup-shellcheck) | Makes shellcheck available, installing it only when it is missing |
| [git-version-check](#git-version-check) | Reads the version a repository declares, derives its tag and says whether the tag exists |
| [git-version-auto](#git-version-auto) | Works out the next version from the latest tag of the form `v1.2.3` and the semver labels of the pull requests merged since it |
| [git-version-tag](#git-version-tag) | Creates a lightweight tag on the checked-out commit and pushes it, for a workflow that creates no release |
| [release-github](#release-github) | Creates the GitHub release for a tag, and the tag when it does not exist, with notes from the changelog entries or the commits since the previous version tag |
| [homebrew-tap-pr](#homebrew-tap-pr) | Opens the pull request that carries a formula or cask update into a tap |

Each section below names the action's inputs and outputs and says what the action does with them. An input's description and default are in the action's `action.yml`, which is right where the two disagree. Complete workflows that use the actions are in [actions-examples](actions-examples).

The setup actions read their files (`go.mod`, `pyproject.toml`, `.nvmrc`, `.fvmrc` and the lockfiles) at the repository root, so they suit a repository whose project is at its root.

### setup-go

```yaml
- uses: MilosRandelovic/ci-actions/actions/setup-go@main
```

For a repository whose module requires a private one:

```yaml
- uses: MilosRandelovic/ci-actions/actions/setup-go@main
  with:
    private-module: github.com/example/private-module
    private-module-key: ${{ secrets.PRIVATE_MODULE_KEY }}
```

Inputs: `private-module`, `private-module-key`.

The Go version is read from `go.mod`, and the module's dependencies are then downloaded. `actions/setup-go`, which this action runs, takes the version from the `toolchain` line of `go.mod` when there is one and from its `go` line otherwise. The cache is keyed on `go.sum`; a module with no dependencies has none, and `actions/setup-go` then warns and goes on without a cache.

The workflow's own token cannot read another private repository, so a private module needs a key. It is a deploy key of the module's repository: the public half is added there, without write access, and the private half is a secret of each repository that uses the module. It has no passphrase, because nothing in a job can type one. `private-module` is the path of that repository, `github.com/<owner>/<repository>`, spelled as `go.mod` spells it, without a major version or a package after it. Any other form fails the step. Capitals that differ from those in `go.mod` are not noticed until the download, which fails. An empty key fails the step too; that is what a run gives when it may not read the secret, such as one for a pull request from a fork.

With a private module the action writes the key into the job's home directory, has git fetch that repository over SSH with it, and sets `GOPRIVATE`, for its own download and for the later steps, so Go asks neither the public proxy nor the checksum database for the module. It serves one private module: a second use in the same job with another one replaces the key and `GOPRIVATE`, and git then offers the second key for both repositories. Git matches an address by its beginning, so a repository of the same owner whose name starts with the module's is fetched over SSH with the key too. Every other SSH connection git makes in the later steps also uses this key, and a known-hosts file that holds only GitHub's host key, unless the step or the repository sets an SSH command of its own.

### setup-python

```yaml
- uses: MilosRandelovic/ci-actions/actions/setup-python@main
  with:
    groups: dev
```

Inputs: `python-version`, `uv-version`, `groups`.

`python-version` and `uv-version` have defaults, which a repository that needs another version overrides. `python-version` is what `actions/setup-python` installs and puts on the `PATH`, and it is the Python uv uses: the action passes it to `astral-sh/setup-uv`, which sets `UV_PYTHON` for the rest of the job, so the sync and every later `uv` command use that version whatever the project's `.python-version` says. A project whose `requires-python` excludes it fails at the sync. The sync is `uv sync --locked`, so a stale lockfile fails the step; `groups` names dependency groups to include, separated by spaces.

### setup-node

```yaml
- uses: MilosRandelovic/ci-actions/actions/setup-node@main
```

Inputs: `node-version`, `registry-url`.

Installs the Node.js version pinned in `.nvmrc` (or the `node-version` given, which wins) with the npm cache keyed on `package-lock.json`, then runs `npm ci`. `registry-url` configures npm for a registry such as GitHub Packages. `actions/setup-node`, which this action runs, applies a GitHub Packages address only to packages under the repository owner's scope (`@owner/...`), so every other package still comes from npm's own registry, and applies any other registry to every package. The token is the caller's to pass as `NODE_AUTH_TOKEN` in the `env` of every step that reaches the registry, this one included when `npm ci` installs a package from it.

### setup-flutter

```yaml
- uses: MilosRandelovic/ci-actions/actions/setup-flutter@main
```

No inputs.

Installs the Flutter version the project pins in `.fvmrc`, from the stable channel and with its cache, and fails when the file or the version in it is missing. Then runs `flutter pub get --enforce-lockfile`, so a stale or missing `pubspec.lock` fails the step.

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
    version-command: jq -r .version package.json
```

Inputs: `version-command`, `existing-tag`.

Outputs: `tag`, `exists`.

`version-command` is a shell command that prints the version and nothing else, read from the file that declares it or from the built program. A value that is not of the form `1.2.3`, with an optional suffix such as `-beta.1`, fails the step. The tag is `v` followed by the version.

`existing-tag` says what a tag that already exists means. `fail` stops the job, which suits a release workflow whose passing run must mean a release: either the version was not bumped, or this is a re-run after its release. `report` sets the `exists` output and goes on, which suits a release workflow in a repository where some merges to `main` release nothing. A repository that holds its own tap is an example, because the merge of its formula or cask update bumps no version. Tags are fetched from `origin` first, so the checkout does not need them; a checkout with no remote named `origin` fetches none, and only its own tags are looked at.

A workflow that gates its later steps on `exists`, as `actions-examples/release-go-homebrew.yml` does, does not finish a release on a re-run once the tag exists: the re-run finds the tag and skips what is left. `release-github` creates the tag together with the release, so a failure before it leaves no tag and a re-run starts again; only a step after it, such as the tap's pull request, can be left undone, and that is finished by hand. With `fail`, a re-run after the tag exists stops at the check, so a step left undone after the release is finished by hand there too.

### git-version-auto

```yaml
- id: version
  uses: MilosRandelovic/ci-actions/actions/git-version-auto@main
  with:
    github-token: ${{ secrets.GITHUB_TOKEN }}
```

Inputs: `github-token`.

Outputs: `version`, `tag`, `skip`.

For a repository that writes its version nowhere: the next version is the latest plain version tag bumped by the highest semver label among the pull requests merged since that tag. A plain version tag is `v` and three numbers, such as `v1.2.3`, with no suffix and no leading zero in a part. The labels are `semver:major`, `semver:minor` and `semver:patch`, and a pull request with no semver label counts as minor. The outputs are the version, such as `1.3.0`, and its tag, `v1.3.0`; the action creates no tag, which is left to `release-github` or `git-version-tag`. `actions-examples/release-auto-version.yml` is a release workflow built on it.

`semver:none` marks a pull request that releases nothing, such as a change to the documents, the tests or a workflow, and a commit pushed to the branch without a pull request counts as one. When every commit since the latest tag came from a pull request whose only semver label is `semver:none`, or from no pull request, `skip` is `true`, `version` and `tag` are empty, and the workflow must gate its later steps on `skip`. Those changes go out with the next release, at the version the other pull requests' labels give. A pull request that carries `semver:none` beside another semver label takes the other one.

The pull requests are found from the commits on the first-parent line since the latest tag, one lookup each, so the release carries every merge since that tag and not only the one that started the run. A pull request merged into another pull request's branch counts through that other one's labels, unless GitHub lists both on one commit: when a commit lists several merged pull requests, the highest label among them counts.

The step fails when no plain version tag exists, so the first one is created by hand; `v1.2.3-rc.1` and `v1.02.3` are not plain version tags. It also fails when the checked-out commit is already tagged with the latest version, or does not come after it, so a re-run of an old release cannot publish old code as the next version.

The notes `release-github` writes start after the highest version tag other than the one being released, suffixed ones included. So when someone has made a tag by hand that ranks above the latest plain version tag, such as `v1.3.0-rc.1` above `v1.2.3`, the version counts every merge since `v1.2.3` but the notes leave out what `v1.3.0-rc.1` already contains. A tag with a leading zero in a part does the same when it ranks above the latest plain version tag.

The checkout needs full history and tags (`fetch-depth: 0`); a shallow checkout fails the step. The token needs `pull-requests: read`. The labels themselves are created in each repository by hand. The workflow must let one run release at a time, with a `concurrency` group as in `actions-examples/release-auto-version.yml`, because two runs that overlap can work out the same tag, and the second then fails at the release.

### git-version-tag

```yaml
- uses: MilosRandelovic/ci-actions/actions/git-version-tag@main
  with:
    tag: ${{ steps.version.outputs.tag }}
```

Inputs: `tag`.

For a workflow that tags a version and creates no release, as `actions-examples/release-tag-only.yml` does; a workflow that uses `release-github` needs no tagging step, because that action creates the tag. The job needs `contents: write` and a checkout that kept its credentials. The tag is lightweight. A tag that already exists is never moved: one in the checkout fails the step before anything is pushed, and the push is not forced, so `origin` refuses a tag of that name that points elsewhere.

### release-github

```yaml
- uses: MilosRandelovic/ci-actions/actions/release-github@main
  with:
    tag: ${{ steps.version.outputs.tag }}
    github-token: ${{ secrets.GITHUB_TOKEN }}
    changelog: CHANGELOG.md
    assets: |
      Program.zip
```

Inputs: `tag`, `github-token`, `changelog`, `assets`.

The release is created for the tag, with the tag as its title. A tag that does not exist yet is created on the checked-out commit, so nothing is tagged when a step before the release fails; a tag that exists is used where it is and never moved, and the notes the action writes still run to the checked-out commit. A release that already exists for the tag is refused by GitHub.

`changelog` names a changelog whose new entries become the notes, for a repository that groups its changelog by date because a pull request does not know the version it will be released in. An entry is a line that starts with `- `, indented or not, so headings and other text are left out. It is new when the file at the previous version tag has no line equal to it, so an entry moved under another heading is not repeated, a reworded one is, and one worded exactly as an older entry is left out. Without `changelog`, or when it has no new entry, the notes hold one line per commit since the previous version tag, merges left out.

A version tag is `v` followed by a version of the form `1.2.3`, so a tag such as `nightly`, or one with another prefix, is never taken as the previous one, and a released tag of any other form fails the step. The previous tag is the highest version tag other than the one being released, a pre-release such as `1.2.3-rc.1` ranking below `1.2.3`, which makes the notes the same before and after the new tag is created; a release on an older line while a higher version exists therefore starts its notes after that higher version. With no previous tag the notes hold every entry of the changelog, or the newest fifty commits.

The checkout needs full history and tags (`fetch-depth: 0`); a shallow checkout fails the step. Asset paths are passed to `gh` as written, one per line, with no wildcard expansion, and each must be an existing file; `gh`'s `path#label` form for a display label is not supported.

### homebrew-tap-pr

```yaml
- uses: MilosRandelovic/ci-actions/actions/homebrew-tap-pr@main
  with:
    token: ${{ secrets.TAP_PAT }}
    tag: ${{ steps.version.outputs.tag }}
    kind: cask
    path: homebrew-tap
```

Inputs: `token`, `tag`, `kind`, `path`.

The token must be able to push a branch and open a pull request in the tap. It is a personal access token, not the workflow's own `GITHUB_TOKEN`: that token cannot reach another repository, and a pull request it opens starts no workflow, so the tap's own checks would not run on the update. `path` is the tap checkout, which is the workflow's own checkout when it runs in the tap itself. The pull request carries every changed and untracked file under `path`, so git must ignore any build output there. The commit message and title are `Update Homebrew <kind> for release <tag>`, and the branch is `release/update_<kind>_<tag>`; an empty `tag`, or a `kind` other than `formula` or `cask`, fails the step before a pull request is opened.

A tap that releases from the same repository needs no rule for the merge of its own update when its workflow checks a declared version with `git-version-check`: that merge does not bump the version, so `actions-examples/release-go-homebrew.yml` finds the tag and releases nothing. When such a tap's workflow uses `git-version-auto` instead, a person labels the update's pull request `semver:none` by hand before merging it, because `homebrew-tap-pr` adds no label and unlabelled it would be released as a minor version, and that release opens the next update, which is released again when it is unlabelled too.

## Development

```sh
uv sync --locked
uv run --locked yamllint --strict .
uv run --locked python test/run-all.py
shellcheck actions/*/*.sh
```

`test/validate-actions.py` holds every action to the same shape and keeps the examples in step with the action directories. The scripts an action runs live beside its `action.yml`, and each has a test that runs it as the action does, in a scratch directory: `git` runs for real in a scratch repository, with a scratch origin where the script fetches or pushes, `jq` is the machine's own, and `gh`, `ssh`, `uv` and the package installers are stand-ins that record what they were asked to do. The Tests section of [AGENTS.md](AGENTS.md) says what each stand-in answers and where a case departs from this.

A new action needs a very strong reason, an analysis of whether changing an existing one suits better, and Miloš's confirmation, all before it is written ([AGENTS.md, Conventions](AGENTS.md#conventions)). To add one he has confirmed: create `actions/<name>/action.yml`, keep any logic longer than a line in a script beside it with a test under `test/`, add a row and a section here, and use it in an example.

A merge to `main` is the release, since a workflow that uses the actions references them at `@main`. A pull request that changes what an action does, takes or gives adds a line to [CHANGELOG.md](CHANGELOG.md).
