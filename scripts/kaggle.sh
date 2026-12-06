#!/usr/bin/env bash
# SafeSiteAI: Kaggle helper. Pushes the notebooks of kaggle/<module>/ under YOUR Kaggle account.
# The repo keeps "<kaggle-username>" in kernel-metadata.json; this script fills it in a temp copy.
#
#   bash scripts/kaggle.sh whoami                     check the Kaggle credentials
#   bash scripts/kaggle.sh push    <module>           push + run the notebook   (module: ppe, ppe/train, vehicle, person, fire, behavior)
#   bash scripts/kaggle.sh status  <module>           queued / running / complete / error
#   bash scripts/kaggle.sh output  <module> [dir]     download the outputs (default: ../kaggle-out/<kernel>, outside the repo)
#   bash scripts/kaggle.sh publish <dataset-dir>      create (or new version of) the PRIVATE Kaggle Dataset in <dataset-dir>
#
# Once per machine (never put tokens in the repo):  py -m kaggle auth login   (opens the browser)
# Once per clone, your Kaggle username:             git config safesiteai.kaggleUser <your-kaggle-username>
set -euo pipefail

die() { printf '\033[31mERROR:\033[0m %s\n' "$*" >&2; exit 1; }
cd "$(git rev-parse --show-toplevel 2>/dev/null)" || die "run this inside the git repo"

# Kaggle CLI: "kaggle" on PATH, else the Python module.
if command -v kaggle >/dev/null 2>&1; then KAGGLE=(kaggle)
elif command -v py >/dev/null 2>&1 && py -m kaggle --version >/dev/null 2>&1; then KAGGLE=(py -m kaggle)
elif python -m kaggle --version >/dev/null 2>&1; then KAGGLE=(python -m kaggle)
else die "Kaggle CLI not found: pip install --user kaggle"; fi

username() {
  # 1. env  2. kaggle.json (legacy token)  3. local git setting  4. kaggle config view
  if [[ -n "${KAGGLE_USERNAME:-}" ]]; then echo "$KAGGLE_USERNAME"; return; fi
  local f u
  for f in "${KAGGLE_CONFIG_DIR:-$HOME/.kaggle}/kaggle.json" "${USERPROFILE:-}/.kaggle/kaggle.json"; do
    if [[ -f "$f" ]]; then
      u="$(sed -n 's/.*"username"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' "$f" | head -n1)"
      [[ -n "$u" ]] && { echo "$u"; return; }
    fi
  done
  u="$(git config --get safesiteai.kaggleUser || true)"
  [[ -n "$u" ]] && { echo "$u"; return; }
  u="$("${KAGGLE[@]}" config view 2>/dev/null \
      | sed -n 's/^[[:space:]-]*username:[[:space:]]*\([^[:space:]]*\).*/\1/p' | grep -v '^None$' | head -n1 || true)"
  [[ -n "$u" ]] && { echo "$u"; return; }
  die "Kaggle username unknown. Run once: git config safesiteai.kaggleUser <your-kaggle-username>"
}

module_dir() {
  local d="kaggle/${1:?module missing (ppe, ppe/train, vehicle, person, fire, behavior)}"
  [[ -f "$d/kernel-metadata.json" ]] || die "$d/kernel-metadata.json not found"
  echo "$d"
}

kernel_id() {  # <user>/<slug> of a module
  local d u slug
  d="$(module_dir "$1")"; u="$(username)"   # separate assignments so errors stop the script
  slug="$(sed -n 's/.*"id"[[:space:]]*:[[:space:]]*"[^/]*\/\([^"]*\)".*/\1/p' "$d/kernel-metadata.json")"
  echo "$u/$slug"
}

cmd="${1:-}"; shift || true
case "$cmd" in
  whoami)
    u="$(username)"
    "${KAGGLE[@]}" kernels list --mine --page-size 1 >/dev/null && echo "OK: authenticated as $u" ;;

  push)
    d="$(module_dir "${1:-}")"; u="$(username)"
    tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
    code_file="$(sed -n 's/.*"code_file"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' "$d/kernel-metadata.json")"
    cp "$d/$code_file" "$tmp/"
    sed "s#<kaggle-username>#$u#g" "$d/kernel-metadata.json" > "$tmp/kernel-metadata.json"
    "${KAGGLE[@]}" kernels push -p "$tmp"
    echo "Follow: bash scripts/kaggle.sh status ${1}   |   https://www.kaggle.com/code/$(kernel_id "$1")" ;;

  status)
    "${KAGGLE[@]}" kernels status "$(kernel_id "${1:-}")" ;;

  output)
    id="$(kernel_id "${1:-}")"; dest="${2:-../kaggle-out/${id#*/}}"
    mkdir -p "$dest"
    "${KAGGLE[@]}" kernels output "$id" -p "$dest"
    echo "Downloaded to $dest" ;;

  publish)
    dir="${1:?dataset directory missing}"; meta="$dir/dataset-metadata.json"
    [[ -f "$meta" ]] || die "$meta not found"
    u="$(username)"
    sed -i "s#\"id\"[[:space:]]*:[[:space:]]*\"[^/\"]*/#\"id\": \"$u/#" "$meta"
    id="$(sed -n 's/.*"id"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' "$meta")"
    # --dir-mode zip: otherwise the CLI skips sub-folders (images/). Datasets are private unless --public.
    # Run from the parent folder with a bare folder name: on Windows the CLI breaks on paths with separators.
    parent="$(cd "$(dirname "$dir")" && pwd)"; name="$(basename "$dir")"
    if "${KAGGLE[@]}" datasets status "$id" >/dev/null 2>&1; then
      (cd "$parent" && "${KAGGLE[@]}" datasets version -p "$name" -m "${2:-update}" --dir-mode zip)
    else
      (cd "$parent" && "${KAGGLE[@]}" datasets create -p "$name" --dir-mode zip)
    fi
    echo "Private dataset: https://www.kaggle.com/datasets/$id  (share it: Settings > Sharing)" ;;

  *) sed -n '2,12p' "$0"; [[ -z "$cmd" ]] || exit 1 ;;
esac
