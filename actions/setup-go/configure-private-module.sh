#!/bin/sh
# Let the job's Go commands download one private module from GitHub with a deploy key.
#
# Go fetches a private module with git over HTTPS, and a deploy key works over SSH alone, so git is
# told to fetch the module's repository over SSH with the key, and Go is told not to ask the public
# proxy or checksum database for it. The key and the file holding GitHub's host key are named to ssh
# by their full path, because in a job container ssh looks in the home directory of the account and
# not in the one HOME names.
#
# Git uses both for its other SSH connections in the job too, unless a step or the repository sets an
# SSH command of its own, and fetches any repository whose address starts with the module's the same
# way. Needs git, and ssh when the module is downloaded; a hosted runner has both and a job container
# may not. POSIX sh, because it also runs in job containers that have no bash; CI runs it under dash.
#
# Usage: configure-private-module.sh
# Reads from the environment:
#   PRIVATE_MODULE      path of the module's repository, github.com/<owner>/<repository>
#   PRIVATE_MODULE_KEY  private half of a deploy key that may read that repository
#   GITHUB_ENV          file the variables for the job's later steps are written to
# Options: --help  print this header

set -eu

if [ "${1:-}" = "--help" ]; then
    sed -n '2,/^$/s/^# \{0,1\}//p' "$0"
    exit 0
fi

fail() {
    echo "::error::$1" >&2
    exit 1
}

# A pattern and not grep, which would accept a value whose first line alone is of the form, and a
# second line would set a variable of its own for the later steps, since the value goes to GITHUB_ENV.
# With .git at the end, as in a clone address, the settings below would match nothing Go asks for.
case "${PRIVATE_MODULE:-}" in
    *[!A-Za-z0-9._/-]* | *.git | github.com//* | github.com/*/ | github.com/*/*/*) form=wrong ;;
    github.com/*/*) form=right ;;
    *) form=wrong ;;
esac
[ "$form" = right ] || fail "private-module is '${PRIVATE_MODULE:-}'; it must be of the form github.com/<owner>/<repository>, with no .git, major version or package path after it"
[ -n "${PRIVATE_MODULE_KEY:-}" ] || fail "private-module-key is empty; is the secret set in this repository, and may this run read it?"

umask 077
mkdir -p "$HOME/.ssh"
key="$HOME/.ssh/private-go-module"
hosts="$HOME/.ssh/private-go-module-hosts"
printf '%s\n' "$PRIVATE_MODULE_KEY" >"$key"
# GitHub's host key, from https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/githubs-ssh-key-fingerprints
echo 'github.com ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOMqqnkVzrm0SdG6UOoqKLsabgH5C9okWi0dh2l9GKJl' >"$hosts"

# UserKnownHostsFile takes a list of files separated by spaces, which -i does not, so $hosts has double
# quotes for ssh inside the single quotes for the shell.
git config --global core.sshCommand "ssh -i '$key' -o IdentitiesOnly=yes -o UserKnownHostsFile='\"$hosts\"'"
git config --global "url.git@github.com:${PRIVATE_MODULE#github.com/}.insteadOf" "https://$PRIVATE_MODULE"
echo "GOPRIVATE=$PRIVATE_MODULE" >>"$GITHUB_ENV"
