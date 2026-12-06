#!/usr/bin/env bash
# SafeSiteAI: GitHub setup (repo, branches, labels, milestones, Project board, issues, branch protection).
# Safe to re-run: every step skips or updates what already exists.
#
# Issues, labels and milestones are NOT in this script: they live in .github/backlog/ (one Markdown file per
# issue). See .github/backlog/README.md.
#
# Usage (repo root, Git Bash on Windows or any bash):
#   bash scripts/setup_github.sh                        full setup (first time), then sync the backlog
#   bash scripts/setup_github.sh --issues-only          only labels, milestones and backlog issues
#   bash scripts/setup_github.sh --issues-only --update also push file edits to issues that already exist
#   bash scripts/setup_github.sh --dry-run              parse the backlog and print the plan, no GitHub call
#
# Once: gh auth login && gh auth refresh -s project
set -euo pipefail

# ---------------------------------------------------------------------------
# Team (GitHub usernames). In backlog files, "assignee: MOHAMED" means $MOHAMED_GH, etc.
# ---------------------------------------------------------------------------
MOHAMED_GH="MohamedTrikii"     # lead, owns the repo and the project
IBRAHIM_GH="Ibrahim5501"
SKANDAR_GH="skandarsouissi"

REPO_NAME="safesiteai"
OWNER="$MOHAMED_GH"
REPO="$OWNER/$REPO_NAME"
PROJECT_TITLE="SafeSiteAI Board"
BRANCHES=(feature/ppe feature/vehicle feature/person)
BACKLOG_DIR=".github/backlog"

# ---------------------------------------------------------------------------
# Options
# ---------------------------------------------------------------------------
ISSUES_ONLY=0; UPDATE=0; DRY_RUN=0
for arg in "$@"; do
  case "$arg" in
    --issues-only) ISSUES_ONLY=1 ;;
    --update)      UPDATE=1 ;;
    --dry-run)     DRY_RUN=1 ;;
    -h|--help)     sed -n '2,15p' "$0"; exit 0 ;;
    *) echo "unknown option: $arg (see --help)" >&2; exit 1 ;;
  esac
done

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
info() { printf '\033[1;34m==>\033[0m %s\n' "$*"; }
ok()   { printf '    \033[32m✓\033[0m %s\n' "$*"; }
skip() { printf '    \033[90m- %s\033[0m\n' "$*"; }
warn() { printf '    \033[33m! %s\033[0m\n' "$*" >&2; }
die()  { printf '\033[31mERROR:\033[0m %s\n' "$*" >&2; exit 1; }

cd "$(git rev-parse --show-toplevel 2>/dev/null)" || die "run this inside the git repo"
[[ -d "$BACKLOG_DIR" ]] || die "$BACKLOG_DIR not found"

# Front-matter field of a backlog file (between the first two '---' lines).
field() { awk -v k="$2" 'NR==1&&/^---$/{f=1;next} f&&/^---$/{exit} f{i=index($0,":"); if(substr($0,1,i-1)==k){v=substr($0,i+1); gsub(/^[ \t]+|[ \t\r]+$/,"",v); print v; exit}}' "$1"; }
# Body of a backlog file, with {{DOD}} replaced.
body_of() {
  local dod; dod="$(cat "$BACKLOG_DIR/_definition-of-done.md" 2>/dev/null || true)"
  awk 'c>=2{print;next} /^---$/{c++}' "$1" | awk -v dod="$dod" '{ if ($0 == "{{DOD}}") print dod; else print }'
}
# "MOHAMED" -> $MOHAMED_GH ; a raw username stays as is ; empty stays empty.
resolve_user() { local v="$1"; [[ -z "$v" ]] && return 0; local var="${v^^}_GH"; [[ -n "${!var:-}" ]] && echo "${!var}" || echo "$v"; }
milestone_title() { [[ -z "$1" ]] && return 0; grep -v '^\s*#' "$BACKLOG_DIR/_milestones.txt" | sed '/^\s*$/d' | sed -n "${1}p"; }
issue_files() { find "$BACKLOG_DIR" -maxdepth 1 -name '*.md' ! -name '_*' ! -name 'README.md' | sort; }

# ---------------------------------------------------------------------------
# Backlog validation (always), dry run
# ---------------------------------------------------------------------------
info "Backlog ($BACKLOG_DIR)"
declare -A SEEN=()
known_labels="$(grep -v '^\s*#' "$BACKLOG_DIR/_labels.txt" | cut -d'|' -f1 | sed '/^\s*$/d')"
errors=0
while IFS= read -r f; do
  key="$(field "$f" key)"; title="$(field "$f" title)"; status="$(field "$f" status)"; ms="$(field "$f" milestone)"
  [[ -z "$key" ]]   && { warn "$f: missing key"; errors=$((errors+1)); continue; }
  [[ -n "${SEEN[$key]:-}" ]] && { warn "$f: key $key already used by ${SEEN[$key]}"; errors=$((errors+1)); }
  SEEN[$key]="$f"
  [[ -z "$title" ]] && { warn "$f: missing title"; errors=$((errors+1)); }
  [[ "$status" == ready || "$status" == draft ]] || { warn "$f: status must be ready or draft"; errors=$((errors+1)); }
  [[ -n "$ms" && -z "$(milestone_title "$ms")" ]] && { warn "$f: milestone $ms not in _milestones.txt"; errors=$((errors+1)); }
  IFS=',' read -ra labs <<<"$(field "$f" labels)"
  for l in "${labs[@]}"; do
    l="$(echo "$l" | xargs)"; [[ -z "$l" ]] && continue
    grep -Fxq "$l" <<<"$known_labels" || { warn "$f: label '$l' not in _labels.txt"; errors=$((errors+1)); }
  done
  if (( DRY_RUN )); then
    printf '    %-6s %-5s %-15s M%-2s %s\n' "$status" "$key" "$(resolve_user "$(field "$f" assignee)")" "${ms:--}" "$title"
  fi
done < <(issue_files)
(( errors )) && die "$errors problem(s) in $BACKLOG_DIR"
ok "$(issue_files | wc -l | xargs) issue files valid"
(( DRY_RUN )) && { echo; echo "Dry run: nothing sent to GitHub."; exit 0; }

# ---------------------------------------------------------------------------
# 0. Checks
# ---------------------------------------------------------------------------
info "Checks"
command -v gh >/dev/null || die "gh not found: https://cli.github.com"
gh auth status >/dev/null 2>&1 || die "run: gh auth login"
if ! gh auth status 2>&1 | grep -q "'project'"; then
  warn "token may lack the 'project' scope. If the project step fails: gh auth refresh -s project"
fi
REPO_URL="https://github.com/$REPO"

if (( ! ISSUES_ONLY )); then
  [[ -z "$(git status --porcelain)" ]] || die "working tree not clean: commit or stash first"
  ORIG_BRANCH="$(git rev-parse --abbrev-ref HEAD)"
  git checkout -q main
  trap 'git checkout -q "$ORIG_BRANCH" 2>/dev/null || true' EXIT
  ok "gh authenticated, on main, tree clean"

  # -------------------------------------------------------------------------
  # 1. Repository, main, collaborators
  # -------------------------------------------------------------------------
  info "1. Repository $REPO (private)"
  if gh repo view "$REPO" >/dev/null 2>&1; then
    skip "repo $REPO exists"
  else
    gh repo create "$REPO" --private \
      --description "SafeSiteAI: AI safety monitoring for factories and construction sites (CV microservices)"
    ok "created $REPO"
  fi
  if git remote get-url origin >/dev/null 2>&1; then
    git remote set-url origin "$REPO_URL.git"
  else
    git remote add origin "$REPO_URL.git"
  fi
  git push -q -u origin main && ok "main pushed"

  info "Collaborators (they must accept the invitation before they can be assigned)"
  for u in "$IBRAHIM_GH" "$SKANDAR_GH"; do
    if gh api "repos/$REPO/collaborators/$u" >/dev/null 2>&1; then
      skip "$u is a collaborator"
    else
      gh api -X PUT "repos/$REPO/collaborators/$u" -f permission=push >/dev/null && ok "invited $u (write)" \
        || warn "could not invite $u"
    fi
  done
else
  gh repo view "$REPO" >/dev/null 2>&1 || die "$REPO does not exist yet: run without --issues-only first"
fi

# ---------------------------------------------------------------------------
# 2. Labels (--force creates or updates)
# ---------------------------------------------------------------------------
info "2. Labels"
while IFS='|' read -r name color desc; do
  [[ -z "$name" || "$name" == \#* ]] && continue
  gh label create "$name" --repo "$REPO" --color "$color" --description "$desc" --force >/dev/null
done < "$BACKLOG_DIR/_labels.txt"
ok "$(grep -vc '^\s*#\|^\s*$' "$BACKLOG_DIR/_labels.txt") labels created / updated"

# ---------------------------------------------------------------------------
# 3. Milestones
# ---------------------------------------------------------------------------
info "3. Milestones"
existing_ms="$(gh api "repos/$REPO/milestones?state=all&per_page=100" --jq '.[].title')"
while IFS= read -r ms; do
  [[ -z "$ms" || "$ms" == \#* ]] && continue
  if grep -Fxq "$ms" <<<"$existing_ms"; then
    skip "$ms"
  else
    gh api -X POST "repos/$REPO/milestones" -f title="$ms" >/dev/null && ok "$ms"
  fi
done < "$BACKLOG_DIR/_milestones.txt"

# ---------------------------------------------------------------------------
# 4. GitHub Project (v2), owned by the user, linked to the repo
# ---------------------------------------------------------------------------
info "4. Project \"$PROJECT_TITLE\""
PROJECT_NUMBER="$(gh project list --owner "$OWNER" --limit 100 --format json \
  --jq ".projects[] | select(.title == \"$PROJECT_TITLE\") | .number" | head -n1)"
if [[ -n "$PROJECT_NUMBER" ]]; then
  skip "project #$PROJECT_NUMBER exists"
else
  PROJECT_NUMBER="$(gh project create --owner "$OWNER" --title "$PROJECT_TITLE" --format json --jq '.number')"
  ok "created project #$PROJECT_NUMBER"
fi
gh project link "$PROJECT_NUMBER" --owner "$OWNER" --repo "$REPO" >/dev/null 2>&1 \
  && ok "linked to $REPO" || skip "already linked to $REPO"
PROJECT_URL="$(gh project view "$PROJECT_NUMBER" --owner "$OWNER" --format json --jq '.url')"

if (( ! ISSUES_ONLY )); then
  info "Filling usernames and board link in CODEOWNERS / README"
  sed -i \
    -e "s#@MOHAMED_GH#@$MOHAMED_GH#g" -e "s#@IBRAHIM_GH#@$IBRAHIM_GH#g" -e "s#@SKANDAR_GH#@$SKANDAR_GH#g" \
    -e "s#PROJECT_BOARD_URL#$PROJECT_URL#g" \
    .github/CODEOWNERS README.md
  if [[ -n "$(git status --porcelain)" ]]; then
    git add .github/CODEOWNERS README.md
    git commit -q -m "chore: fill team GitHub handles and project board link"
    git push -q origin main
    ok "committed and pushed"
  else
    skip "placeholders already filled"
  fi

  info "Feature branches"
  for b in "${BRANCHES[@]}"; do
    git show-ref --verify --quiet "refs/heads/$b" || { git branch "$b" main && ok "created $b from main"; }
    git push -q -u origin "$b" && ok "pushed $b" || warn "push of $b failed (diverged from origin?)"
  done
fi

# ---------------------------------------------------------------------------
# 5. Issues from the backlog (linked to their file by a hidden marker <!-- backlog:KEY -->)
# ---------------------------------------------------------------------------
info "5. Issues ($( ((UPDATE)) && echo 'create + update' || echo 'create only'))"
declare -A EXISTING=()
while read -r k url; do
  [[ -n "$k" ]] && EXISTING[$k]="$url"
done < <(gh issue list --repo "$REPO" --state all --limit 1000 --json url,body \
  --jq '.[] | (.body | capture("<!-- backlog:(?<k>[A-Za-z0-9_.-]+) -->").k) + " " + .url')

declare -a SUMMARY=() DRAFTS=()
while IFS= read -r f; do
  key="$(field "$f" key)"; title="$(field "$f" title)"; status="$(field "$f" status)"
  if [[ "$status" != ready ]]; then
    DRAFTS+=("$key  $title"); continue
  fi
  labels="$(field "$f" labels | sed 's/ *, */,/g')"
  ms="$(milestone_title "$(field "$f" milestone)")"
  assignee="$(resolve_user "$(field "$f" assignee)")"
  body="$(body_of "$f")"$'\n\n'"<!-- backlog:$key -->"
  url="${EXISTING[$key]:-}"

  if [[ -z "$url" ]]; then
    args=(--repo "$REPO" --title "$title" --body "$body")
    [[ -n "$labels" ]] && args+=(--label "$labels")
    [[ -n "$ms" ]] && args+=(--milestone "$ms")
    url="$(gh issue create "${args[@]}")"
    ok "$key created  ${url##*/}"
  elif (( UPDATE )); then
    args=(--title "$title" --body "$body")
    [[ -n "$labels" ]] && args+=(--add-label "$labels")
    [[ -n "$ms" ]] && args+=(--milestone "$ms")
    gh issue edit "$url" "${args[@]}" >/dev/null
    ok "$key updated  ${url##*/}"
  else
    skip "$key exists  ${url##*/}"
  fi
  if [[ -n "$assignee" ]]; then
    gh issue edit "$url" --add-assignee "$assignee" >/dev/null 2>&1 \
      || warn "$key: could not assign $assignee (invitation not accepted yet? re-run later)"
  fi
  gh project item-add "$PROJECT_NUMBER" --owner "$OWNER" --url "$url" >/dev/null 2>&1 \
    || warn "$key: could not add to the project"
  SUMMARY+=("$key  #${url##*/}  $title")
done < <(issue_files)

# ---------------------------------------------------------------------------
# 6. Branch protection on main: PR + 1 approval
# ---------------------------------------------------------------------------
if (( ! ISSUES_ONLY )); then
  info "6. Branch protection on main"
  if gh api -X PUT "repos/$REPO/branches/main/protection" --input - >/dev/null 2>&1 <<'EOF'
{
  "required_status_checks": null,
  "enforce_admins": false,
  "required_pull_request_reviews": {
    "required_approving_review_count": 1,
    "dismiss_stale_reviews": true,
    "require_code_owner_reviews": false
  },
  "restrictions": null,
  "allow_force_pushes": false,
  "allow_deletions": false
}
EOF
  then
    ok "main: pull request + 1 approval required"
  else
    warn "branch protection failed. Private repos need GitHub Pro / Team (free with GitHub Education),"
    warn "or a public repo. Then re-run this script."
  fi
fi

# ---------------------------------------------------------------------------
# 7. Summary
# ---------------------------------------------------------------------------
info "Issues on GitHub"
(( ${#SUMMARY[@]} )) && printf '    %s\n' "${SUMMARY[@]}"
if (( ${#DRAFTS[@]} )); then
  info "Drafts, not created (set status: ready, then re-run with --issues-only)"
  printf '    %s\n' "${DRAFTS[@]}"
fi
cat <<EOF

Repository : $REPO_URL
Project    : $PROJECT_URL

Next manual steps
  1. Project > View 1 > Layout: Board (group by Status).
  2. Status field > edit options (gh cannot do it): Backlog, Todo, In Progress, In Review, Done.
  3. Project > Workflows: enable "Item closed" -> Done and "Pull request merged" -> Done.
  4. $IBRAHIM_GH and $SKANDAR_GH accept the repo invitation; re-run with --issues-only to assign them.
  5. Project > Settings > Manage access: add $IBRAHIM_GH and $SKANDAR_GH as Write.
  6. Everyone: git clone $REPO_URL && git checkout feature/<module> && docker compose up --build
EOF
