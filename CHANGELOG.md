# Changelog

Grouped by the day each pull request was opened, in New Zealand time, newest first; only changes a workflow that uses the actions would notice ([AGENTS.md, Release](AGENTS.md#release)).

## 2027-01-01

- `setup-go` takes `private-module` and `private-module-key`, with which it also downloads one private module from GitHub, through a deploy key of its repository.

## 2026-12-29

- `release-github` takes `changelog`, the path of a changelog whose entries added since the previous version tag become the release's notes.
- Removed, because no consumer's workflow passed or read them: `git-version-check`'s `version-file`, `version-pattern` and `changelog` inputs and its `version` output, `release-github`'s `notes-file`, `homebrew-tap-pr`'s `body` and `setup-go`'s `go-version`. `git-version-check` takes the version from `version-command` alone.

## 2026-12-11

- First version: `setup-go`, `setup-python`, `setup-node`, `setup-flutter`, `setup-shellcheck`, `git-version-check`, `git-version-auto`, `git-version-tag`, `release-github` and `homebrew-tap-pr`.
