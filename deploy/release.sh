#!/usr/bin/env bash
# Deploy main to the server, but only what Cole merged. Run from your Mac, in the repo:
#
#   deploy/release.sh            # check, show what would go up, ask, then deploy
#   deploy/release.sh --check    # check only, deploy nothing
#
# GitHub's free plan can't protect `main` on a private repo, so anyone with write access
# could push to it directly. This script deploys only if every commit the server doesn't have
# yet is the squash-merge commit of a pull request merged by Cole (asked of GitHub with `gh`).
# Anything else (a direct push, a rewritten main) is listed and the deploy is refused. The
# server is then moved to exactly the checked commit, not to whatever main is a moment later.
set -euo pipefail

REPO="ColeDiGregorio/jongstocken"
APPROVER="ColeDiGregorio"
HOST="${DEPLOY_HOST:-homelab}"
DIR="docker/jongstocken"   # relative to the server user's home

check_only=false
[ "${1:-}" = "--check" ] && check_only=true

command -v gh >/dev/null || { echo "needs the GitHub CLI (brew install gh; gh auth login)"; exit 2; }

git fetch -q origin main
target=$(git rev-parse origin/main)
live=${RELEASE_LIVE:-$(ssh "$HOST" "cd $DIR && git rev-parse HEAD")}  # RELEASE_LIVE: for testing
target=${RELEASE_TARGET:-$target}

if [ "$live" = "$target" ]; then
  echo "The server already runs main ($(git log -1 --format='%h %s' "$target"))."
  exit 0
fi
if ! git cat-file -e "$live^{commit}" 2>/dev/null || ! git merge-base --is-ancestor "$live" "$target"; then
  echo "REFUSED: the server's commit ${live:0:7} isn't in main's history. Main was rewritten"
  echo "(force-push) or the server has local commits. Look before deploying anything."
  exit 1
fi

echo "Commits on main the server doesn't have yet:"
bad=0
for sha in $(git rev-list --reverse "$live..$target"); do
  subject=$(git log -1 --format='%s' "$sha")
  pr=$(gh api "repos/$REPO/commits/$sha/pulls" \
    --jq "[.[] | select(.merge_commit_sha == \"$sha\" and .base.ref == \"main\" and .merged_at != null)][0].number // empty" \
    2>/dev/null || true)
  [[ "$pr" =~ ^[0-9]+$ ]] || pr=""  # gh prints GitHub's error body on failure
  if [ -z "$pr" ]; then
    echo "  NOT OK  ${sha:0:7} $subject"
    echo "          not the merge of a pull request: pushed to main directly"
    bad=$((bad + 1))
    continue
  fi
  by=$(gh api "repos/$REPO/pulls/$pr" --jq '.merged_by.login // empty' 2>/dev/null || true)
  if [ "$by" = "$APPROVER" ]; then
    echo "  ok      ${sha:0:7} $subject (PR #$pr, merged by $by)"
  else
    echo "  NOT OK  ${sha:0:7} $subject"
    echo "          PR #$pr was merged by ${by:-unknown}, not $APPROVER"
    bad=$((bad + 1))
  fi
done

if [ "$bad" -gt 0 ]; then
  echo
  echo "REFUSED: $bad commit(s) above weren't merged by $APPROVER. Nothing was deployed."
  echo "Review them (git show <sha>), then revert them on main or merge them properly."
  exit 1
fi

if $check_only; then
  echo "All checked. Run deploy/release.sh (without --check) to deploy ${target:0:7}."
  exit 0
fi

read -r -p "Deploy ${target:0:7} to $HOST? [y/N] " answer
[ "$answer" = "y" ] || { echo "Nothing deployed."; exit 0; }

ssh "$HOST" "cd $DIR && git fetch -q origin && git merge -q --ff-only $target \
  && docker compose up -d --build && docker compose ps \
  && for i in \$(seq 1 30); do curl -sf http://127.0.0.1:8000/health && echo && exit 0; sleep 2; done; \
  echo 'api not healthy after a minute: docker compose logs api'; exit 1"
