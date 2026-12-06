#!/usr/bin/env bash
# SafeSiteAI: one-time GitHub setup (repo, branches, labels, milestones, Project board, issues, branch protection).
# Safe to re-run: every step skips or updates what already exists.
#
# Usage (from the repo root, Git Bash on Windows or any bash):
#   1. Fill the variables below.
#   2. gh auth login                       (once)
#      gh auth refresh -s project          (Projects v2 needs the "project" scope)
#   3. bash scripts/setup_github.sh
set -euo pipefail

# ---------------------------------------------------------------------------
# Variables: replace the placeholders with real GitHub usernames
# ---------------------------------------------------------------------------
MOHAMED_GH="<MOHAMED_GH>"     # lead, owns the repo and the project
IBRAHIM_GH="<IBRAHIM_GH>"
SKANDAR_GH="<SKANDAR_GH>"

REPO_NAME="safesiteai"
OWNER="$MOHAMED_GH"
REPO="$OWNER/$REPO_NAME"
PROJECT_TITLE="SafeSiteAI Board"
BRANCHES=(feature/ppe feature/vehicle feature/person)

MS1="Sprint 1 — Setup & Data (J1–J4)"
MS2="Sprint 2 — Models & Services (J5–J9)"
MS3="Sprint 3 — Innovations & Integration (J10–J14)"

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
info() { printf '\033[1;34m==>\033[0m %s\n' "$*"; }
ok()   { printf '    \033[32m✓\033[0m %s\n' "$*"; }
skip() { printf '    \033[90m- %s (exists, skipped)\033[0m\n' "$*"; }
warn() { printf '    \033[33m! %s\033[0m\n' "$*" >&2; }
die()  { printf '\033[31mERROR:\033[0m %s\n' "$*" >&2; exit 1; }

# ---------------------------------------------------------------------------
# 0. Checks
# ---------------------------------------------------------------------------
info "Checks"
command -v gh  >/dev/null || die "gh not found: https://cli.github.com"
command -v git >/dev/null || die "git not found"
for v in MOHAMED_GH IBRAHIM_GH SKANDAR_GH; do
  [[ "${!v}" == *"<"* || -z "${!v}" ]] && die "set $v at the top of $0"
done
gh auth status >/dev/null 2>&1 || die "run: gh auth login"
cd "$(git rev-parse --show-toplevel 2>/dev/null)" || die "run this inside the git repo"
[[ -f docker-compose.yml && -d services ]] || die "not the SafeSiteAI repo root"
if ! gh auth status 2>&1 | grep -q "'project'"; then
  warn "token may lack the 'project' scope. If the project step fails: gh auth refresh -s project"
fi
if [[ -n "$(git status --porcelain)" ]]; then
  die "working tree not clean: commit or stash first"
fi
ORIG_BRANCH="$(git rev-parse --abbrev-ref HEAD)"
git checkout -q main
trap 'git checkout -q "$ORIG_BRANCH" 2>/dev/null || true' EXIT
ok "gh authenticated, on main, tree clean"

# ---------------------------------------------------------------------------
# 1. Repository, main, feature branches
# ---------------------------------------------------------------------------
info "1. Repository $REPO (private)"
if gh repo view "$REPO" >/dev/null 2>&1; then
  skip "repo $REPO"
else
  gh repo create "$REPO" --private \
    --description "SafeSiteAI: AI safety monitoring for factories and construction sites (CV microservices)"
  ok "created $REPO"
fi
REPO_URL="https://github.com/$REPO"
if git remote get-url origin >/dev/null 2>&1; then
  git remote set-url origin "$REPO_URL.git"
else
  git remote add origin "$REPO_URL.git"
fi
git push -u origin main
ok "main pushed"

info "Collaborators (invitations; they must accept before they can be assigned)"
for u in "$IBRAHIM_GH" "$SKANDAR_GH"; do
  if gh api "repos/$REPO/collaborators/$u" >/dev/null 2>&1; then
    skip "$u is a collaborator"
  else
    gh api -X PUT "repos/$REPO/collaborators/$u" -f permission=push >/dev/null && ok "invited $u (push)" \
      || warn "could not invite $u"
  fi
done

# ---------------------------------------------------------------------------
# 2. Labels (--force creates or updates: idempotent)
# ---------------------------------------------------------------------------
info "2. Labels"
while IFS='|' read -r name color desc; do
  [[ -z "$name" ]] && continue
  gh label create "$name" --repo "$REPO" --color "$color" --description "$desc" --force >/dev/null
  ok "$name"
done <<'EOF'
area:ppe|1D76DB|PPE module (ppe-service, kaggle/ppe)
area:vehicle|0E8A16|Vehicle detection and proximity
area:person|5319E7|Person detection and tracking
area:orchestrator|006B75|Orchestrator, zones and capacity
area:dashboard|C5DEF5|Streamlit dashboard
area:infra|BFD4F2|Docker, CI, repo, GitHub setup
type:data|FBCA04|Dataset download, mapping, publishing
type:model|D93F0B|Model training
type:eval|F9D0C4|Metrics and error analysis
type:service|0052CC|FastAPI microservice
type:test|BFDADC|Tests
type:docs|0075CA|Documentation and report
innovation|FF69B4|Innovation task (open, unassigned)
priority:high|B60205|Do first
priority:medium|E99695|Normal priority
blocked|000000|Waiting on something else
EOF

# ---------------------------------------------------------------------------
# 3. Milestones
# ---------------------------------------------------------------------------
info "3. Milestones"
existing_ms="$(gh api "repos/$REPO/milestones?state=all&per_page=100" --jq '.[].title')"
for ms in "$MS1" "$MS2" "$MS3"; do
  if grep -Fxq "$ms" <<<"$existing_ms"; then
    skip "$ms"
  else
    gh api -X POST "repos/$REPO/milestones" -f title="$ms" >/dev/null
    ok "$ms"
  fi
done

# ---------------------------------------------------------------------------
# 4. GitHub Project (v2), owned by the user, linked to the repo
# ---------------------------------------------------------------------------
info "4. Project \"$PROJECT_TITLE\""
PROJECT_NUMBER="$(gh project list --owner "$OWNER" --limit 100 --format json \
  --jq ".projects[] | select(.title == \"$PROJECT_TITLE\") | .number" | head -n1)"
if [[ -n "$PROJECT_NUMBER" ]]; then
  skip "project #$PROJECT_NUMBER"
else
  PROJECT_NUMBER="$(gh project create --owner "$OWNER" --title "$PROJECT_TITLE" --format json --jq '.number')"
  ok "created project #$PROJECT_NUMBER"
fi
gh project link "$PROJECT_NUMBER" --owner "$OWNER" --repo "$REPO" >/dev/null 2>&1 \
  && ok "linked to $REPO" || skip "link to $REPO"
PROJECT_URL="$(gh project view "$PROJECT_NUMBER" --owner "$OWNER" --format json --jq '.url')"

# Fill the placeholders committed in the skeleton (CODEOWNERS, README), once.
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
  if git show-ref --verify --quiet "refs/heads/$b"; then
    skip "local $b"
  else
    git branch "$b" main && ok "created $b from main"
  fi
  git push -q -u origin "$b" && ok "pushed $b" || warn "push of $b failed (diverged from origin?)"
done

# ---------------------------------------------------------------------------
# 5. Issues (matched by exact title) + added to the project
# ---------------------------------------------------------------------------
info "5. Issues"
declare -a ISSUE_SUMMARY=()

# issue KEY "TITLE" "label1,label2" "MILESTONE" "ASSIGNEE or empty" <<'EOF' body EOF
issue() {
  local key="$1" title="$2" labels="$3" milestone="$4" assignee="$5" body url
  body="$(cat)"
  url="$(gh issue list --repo "$REPO" --state all --limit 500 --json title,url \
    --jq ".[] | select(.title == \"$title\") | .url" | head -n1)"
  if [[ -n "$url" ]]; then
    skip "$key $title"
  else
    url="$(gh issue create --repo "$REPO" --title "$title" --body "$body" \
      --label "$labels" --milestone "$milestone")"
    ok "$key $title"
  fi
  if [[ -n "$assignee" ]]; then
    gh issue edit "$url" --add-assignee "$assignee" >/dev/null 2>&1 \
      || warn "$key: could not assign $assignee (invitation not accepted yet? re-run later)"
  fi
  gh project item-add "$PROJECT_NUMBER" --owner "$OWNER" --url "$url" >/dev/null 2>&1 \
    || warn "$key: could not add to project"
  ISSUE_SUMMARY+=("$key  #${url##*/}  $title")
}

DOD='### Definition of done
- [ ] Merged into `main` through a PR that says `Closes #<this issue>`
- [ ] `docker compose up` still works, `/health` OK on every service
- [ ] Docs updated, no weights / data / secrets committed'

# ---- Setup (Mohamed, Sprint 1) ----------------------------------------------
issue S1 "[Setup] Initialize monorepo and service stubs" "area:infra,type:service,priority:high" "$MS1" "$MOHAMED_GH" <<EOF
### Context
Monorepo skeleton so every member can work in parallel against stable stubs.

### Acceptance criteria
- [ ] services/{person,ppe,vehicle,orchestrator,face-id,behavior,fire} each with main.py (FastAPI, GET /health, stub POST /v1/...), requirements.txt, Dockerfile (python:3.11-slim), README.md
- [ ] dashboard/ Streamlit stub calling the orchestrator
- [ ] kaggle/{ppe,vehicle,person,fire,behavior}/ README.md + kernel-metadata.json (enable_gpu true)
- [ ] .gitignore covers weights, data, secrets

$DOD
EOF

issue S2 "[Setup] Define and freeze API contracts in shared/schemas.py + docs/api-contracts.md" "area:infra,type:docs,priority:high" "$MS1" "$MOHAMED_GH" <<EOF
### Context
Services communicate only through the Pydantic v2 models in shared/schemas.py. Freezing them early lets each member mock the others.

### Acceptance criteria
- [ ] Models: Person, Identity, PPEResult, Behavior, Vehicle, Proximity, Hazard, ZoneStatus, AnalyzeResponse
- [ ] Box = [xmin, ymin, xmax, ymax] in pixels, documented
- [ ] docs/api-contracts.md: every route with request / response example
- [ ] Reviewed and approved by all 3 members, then frozen (changes need all 3)

$DOD
EOF

issue S3 "[Setup] docker-compose with health checks for all services" "area:infra,priority:high" "$MS1" "$MOHAMED_GH" <<EOF
### Context
Everything must start with \`docker compose up\`.

### Acceptance criteria
- [ ] Ports: orchestrator 8000, person 8001, ppe 8002, vehicle 8003, face-id 8004, behavior 8005, fire 8006, dashboard 8501
- [ ] HEALTHCHECK on every container; orchestrator waits for healthy dependencies
- [ ] Weights mounted read-only from git-ignored folders
- [ ] \`curl -F image=@x.jpg localhost:8000/v1/analyze\` returns a valid AnalyzeResponse

$DOD
EOF

issue S4 "[Setup] GitHub Project, labels, milestones, templates, branch protection on main" "area:infra,type:docs,priority:medium" "$MS1" "$MOHAMED_GH" <<EOF
### Context
Shared tracking and review rules for the 3-week project.

### Acceptance criteria
- [ ] scripts/setup_github.sh run successfully
- [ ] SafeSiteAI Board in Board layout, Status = Backlog, Todo, In Progress, In Review, Done
- [ ] Issue templates (task, bug), PR template, CODEOWNERS
- [ ] main protected: PR required, 1 approval
- [ ] docs/git-workflow.md explained to the team

$DOD
EOF

# ---- PPE module (Mohamed) ----------------------------------------------------
issue P1 "[PPE][Data] Download and inspect Construction Site Safety (+ SHWD)" "area:ppe,type:data,priority:high" "$MS1" "$MOHAMED_GH" <<EOF
### Context
Source data for the PPE / No-PPE detector. See docs/datasets.md.

### Acceptance criteria
- [ ] Roboflow Construction Site Safety / Construction-Hazard-Detection downloaded in COCO format in a Kaggle notebook (API key in Kaggle Secrets)
- [ ] SHWD (VOC) optionally read from /kaggle/input
- [ ] Original classes and instance counts printed
- [ ] 6 random annotated images displayed and checked by eye

$DOD
EOF

issue P2 "[PPE][Data] Map classes to PPE / No-PPE, split, stats, publish private Kaggle Dataset safesiteai-ppe-data" "area:ppe,type:data,priority:high" "$MS1" "$MOHAMED_GH" <<EOF
### Context
One prepared dataset, published once, used by every PPE training run.

### Acceptance criteria
- [ ] CLASS_MAP: Hardhat, Safety Vest, SHWD hat -> PPE; NO-Hardhat, NO-Safety Vest, SHWD person -> No-PPE; Person -> persons.json; others dropped
- [ ] Empty, duplicate and unreadable images removed
- [ ] Split 70/15/15 by image (existing split kept), no leakage
- [ ] COCO files ppe_{train,val,test}.json, categories 1=PPE, 2=No-PPE (0 = background)
- [ ] stats.json per split and class; warning if No-PPE < 20%
- [ ] Published as private Kaggle Dataset safesiteai-ppe-data, shared with the team
- [ ] docs/datasets.md updated with the final counts

$DOD
EOF

issue P3 "[PPE][Model] Kaggle notebook: Faster R-CNN ResNet50-FPN v2 fine-tuning (2 classes)" "area:ppe,type:model,priority:high" "$MS2" "$MOHAMED_GH" <<EOF
### Context
torchvision fasterrcnn_resnet50_fpn_v2, COCO-pretrained, new head with 3 outputs (background, PPE, No-PPE).

### Acceptance criteria
- [ ] Reads safesiteai-ppe-data from /kaggle/input, GPU enabled
- [ ] Best checkpoint by val mAP@50 saved as ppe_fasterrcnn_best.pth (+ classes + config)
- [ ] Loss and mAP curves saved
- [ ] Kaggle notebook version noted in the PR

$DOD
EOF

issue P4 "[PPE][Eval] mAP@50, mAP@50:95, per-class precision/recall, error analysis" "area:ppe,type:eval,priority:high" "$MS2" "$MOHAMED_GH" <<EOF
### Context
For safety, a missed No-PPE is worse than a false alarm: No-PPE recall first.

### Acceptance criteria
- [ ] Test mAP@50 and mAP@50:95 in metrics.json
- [ ] Per-class precision / recall at the operating threshold
- [ ] No-PPE recall vs score threshold; threshold chosen for ppe-service
- [ ] Error analysis: false negatives grouped (small heads, occlusion, lighting...) with examples

$DOD
EOF

issue P5 "[PPE][Service] ppe-service: load weights, POST /v1/ppe, PPE-to-person association, status" "area:ppe,type:service,priority:high" "$MS2" "$MOHAMED_GH" <<EOF
### Context
Replace the stub in services/ppe-service with the trained model.

### Acceptance criteria
- [ ] Weights loaded once at startup from /app/weights (mounted, git-ignored)
- [ ] POST /v1/ppe/detect returns PPEDetectResponse (contract unchanged)
- [ ] Each PPE / No-PPE box associated to a person box
- [ ] Status per person: compliant / non_compliant / to_verify, thresholds configurable by env vars
- [ ] Service still starts (degraded stub mode + log) when weights are missing

$DOD
EOF

issue P6 "[PPE][Test] Unit tests for the association rule (pytest)" "area:ppe,type:test,priority:medium" "$MS2" "$MOHAMED_GH" <<EOF
### Context
The association rule decides compliance: it must be tested.

### Acceptance criteria
- [ ] pytest cases: PPE inside person, outside every person, overlapping two persons, No-PPE + PPE on the same person, no detection -> to_verify
- [ ] Tests run without weights or GPU
- [ ] Command documented in the service README

$DOD
EOF

issue P7 "[Dashboard] Streamlit dashboard calling the orchestrator" "area:dashboard,type:service,priority:medium" "$MS3" "$MOHAMED_GH" <<EOF
### Context
Demo UI for the final presentation.

### Acceptance criteria
- [ ] Upload image, call /v1/analyze, draw persons / PPE / vehicles / zones / hazards
- [ ] Counters: persons, no PPE, danger proximity, zone alerts
- [ ] Alerts list, raw JSON expander, readable errors when a service is down

$DOD
EOF

issue P8 "[Docs] Report sections: architecture and PPE module" "area:ppe,type:docs,priority:medium" "$MS3" "$MOHAMED_GH" <<EOF
### Acceptance criteria
- [ ] Architecture: services, contracts, sequence of /v1/analyze, deployment with docker compose
- [ ] PPE: data (sources, mapping, counts), model, training setup, metrics, error analysis, limits

$DOD
EOF

# ---- Epics for teammates -----------------------------------------------------
issue E1 "[Epic] Vehicle Detection & Proximity Alert" "area:vehicle,priority:high" "$MS2" "$IBRAHIM_GH" <<EOF
### Context
Owner splits this epic into task issues (use the Task template, label area:vehicle, link them here).

### Scope
- [ ] Data: Roboflow forklift + Construction-Hazard-Detection machinery/vehicle, private Kaggle Dataset safesiteai-vehicle-data
- [ ] Model: training notebook in kaggle/vehicle, metrics.json
- [ ] Service: vehicle-service with real detector, POST /v1/vehicles/detect unchanged
- [ ] Proximity: person foot point to vehicle distance, calibration, safe / warning / danger
- [ ] Tests for the proximity computation
- [ ] Report section
EOF

issue E2 "[Epic] Person Detection & Tracking" "area:person,priority:high" "$MS2" "$SKANDAR_GH" <<EOF
### Context
Owner splits this epic into task issues (use the Task template, label area:person, link them here).

### Scope
- [ ] Baseline: COCO-pretrained detector, class person
- [ ] Data: SH17 Person class, private Kaggle Dataset safesiteai-person-data
- [ ] Fine-tuning notebook in kaggle/person, metrics.json
- [ ] Service: person-service with real detector, POST /v1/persons/detect unchanged
- [ ] Tracking (track_id) for video
- [ ] Report section
EOF

issue E3 "[Epic] Orchestrator: Zone & Capacity Monitoring" "area:orchestrator,priority:medium" "$MS3" "" <<EOF
### Context
Unassigned: take it on the board. Split into task issues.

### Scope
- [ ] Zone configuration per camera (polygons in pixels), validation
- [ ] Forbidden zones and capacity limits on person foot points
- [ ] Capacity over time with tracking
- [ ] Alerts aggregated in AnalyzeResponse and shown in the dashboard
- [ ] Tests for the zone rules
EOF

# ---- Innovation tasks (no assignee) -----------------------------------------
issue I1 "[Innovation] Fire & smoke detection (D-Fire) — fire-service" "innovation,type:model,type:service" "$MS3" "" <<EOF
### Context
Open innovation task. fire-service stub exists (port 8006, POST /v1/fire/detect).

### Acceptance criteria
- [ ] D-Fire prepared and published as private Kaggle Dataset safesiteai-fire-data
- [ ] Detector trained in kaggle/fire, mAP@50 per class (fire, smoke)
- [ ] fire-service returns Hazard list, level danger for fire, warning for smoke
- [ ] Shown in the dashboard

$DOD
EOF

issue I2 "[Innovation] Phone & cigarette detection — behavior-service" "innovation,type:model,type:service" "$MS3" "" <<EOF
### Context
Open innovation task. behavior-service stub exists (port 8005, POST /v1/behaviors/detect).

### Acceptance criteria
- [ ] Roboflow dataset with phone + cigarette classes chosen and documented in docs/datasets.md
- [ ] Detector trained in kaggle/behavior, per-class precision / recall
- [ ] Each detection associated to a person (person_id or null)
- [ ] Shown in the dashboard

$DOD
EOF

issue I3 "[Innovation] Multi-view face recognition — face-id-service" "innovation,type:model,type:service" "$MS3" "" <<EOF
### Context
Open innovation task. face-id-service stub exists (port 8004, POST /v1/faces/identify).

### Acceptance criteria
- [ ] FaceNet (facenet-pytorch, pretrained, frozen) embeddings
- [ ] Enrollment: 4 views per team member, with written consent; photos never committed
- [ ] Head pose yaw / pitch / roll used to pick the closest enrolled view
- [ ] Cosine similarity; threshold calibrated with FAR / FRR on a held-out set, curve in the report
- [ ] Unknown faces returned with matched = false

$DOD
EOF

# ---------------------------------------------------------------------------
# 6. Branch protection on main: PR + 1 approval
# ---------------------------------------------------------------------------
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
  warn "or make the repo public. Then re-run this script."
fi

# ---------------------------------------------------------------------------
# 7. Summary
# ---------------------------------------------------------------------------
info "Issues"
printf '    %s\n' "${ISSUE_SUMMARY[@]}"
cat <<EOF

Repository : $REPO_URL
Project    : $PROJECT_URL

Next manual steps
  1. Open the project > View 1 > Layout: Board (group by Status).
  2. Status field > edit options (gh cannot do it) so they are exactly:
       Backlog, Todo, In Progress, In Review, Done
     then put Sprint 1 issues in Todo and the rest in Backlog.
  3. Project > Workflows: check "Item closed" -> Done and "Pull request merged" -> Done are enabled.
  4. $IBRAHIM_GH and $SKANDAR_GH accept the repo invitation, then re-run this script to assign their epics.
  5. Share the project with them: Project > Settings > Manage access > add both as Write.
  6. Everyone: git clone $REPO_URL && git checkout feature/<module> && docker compose up --build
EOF
