#!/usr/bin/env bash
# Push the current commit to a Hugging Face Docker Space.
# Usage: scripts/deploy_hf.sh <hf-username>/<space-name>
# Git asks for a username and a password: use your HF username and a write-access token (not your password).
# The Space needs a README with YAML front matter, so this builds a throwaway branch with
# deploy/huggingface/header.md prepended to README.md and force-pushes it to the Space.
# Your master branch and the GitHub README are not changed.
set -euo pipefail
SPACE="${1:?usage: scripts/deploy_hf.sh <hf-username>/<space-name>}"
if ! git diff --quiet || ! git diff --cached --quiet; then
  echo "Commit or stash your tracked changes first." >&2; exit 1
fi
orig=$(git rev-parse --abbrev-ref HEAD)
trap 'git checkout -q "$orig" 2>/dev/null || true; git branch -D hf-deploy -q 2>/dev/null || true' EXIT
git checkout -q -B hf-deploy
{ cat deploy/huggingface/header.md; cat README.md; } > README.tmp && mv README.tmp README.md
git add README.md
git commit -q -m "Hugging Face Space config"
git push --force "https://huggingface.co/spaces/${SPACE}" hf-deploy:main
echo "Pushed. Watch the build at https://huggingface.co/spaces/${SPACE}"
