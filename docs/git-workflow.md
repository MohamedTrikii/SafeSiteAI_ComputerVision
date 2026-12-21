# SafeSiteAI git workflow

## Branches

| Branch | Owner | Scope |
|---|---|---|
| `main` | everyone, via PR from `develop` only | finished modules only: receives `develop` at the end of each module |
| `develop` | everyone, via PR | the working branch: every feature PR targets it |
| `feature/ppe` | Mohamed Triki | `services/ppe-service/`, `kaggle/ppe/` |
| `feature/vehicle` | Ibrahim Ben Abdallah | `services/vehicle-service/`, `kaggle/vehicle/` |
| `feature/person` | Skandar Souissi | `services/person-service/`, `kaggle/person/` |

One branch per member. Innovation tasks get a short-lived branch (`feature/fire`, `feature/behavior`,
`feature/face-id`) created by whoever takes the issue.

`main` is protected: pull request required, 1 approval, no direct push.

Flow (since 2026-12-21):

```
feature/<module>  --PR-->  develop  --PR at the end of a module-->  main
```

* Every pull request targets **`develop`**, never `main`.
* When a module is finished (tested, `docker compose up` works), its owner opens a PR **`develop` → `main`**.
* `main` was reset to the initial skeleton (commit `1ebdde2`) on 2026-12-21; all earlier work is in `develop`. The
  previous `main` is kept as the tag `backup/main-2026-12-21`.

## Every day

```bash
git checkout feature/ppe
git pull origin develop       # bring develop into your branch every day
# work, commit
git push origin feature/ppe
```

Resolve conflicts on your branch, never on `develop` or `main`.

## Commits

[Conventional commits](https://www.conventionalcommits.org/) with the area as scope, and the issue number:

```
feat(ppe): PPE-to-person association rule, closes #12
fix(orchestrator): timeout when vehicle-service is down (#20)
docs: datasets for fire detection
chore(infra): health checks in docker-compose
test(ppe): association edge cases
```

Types: `feat`, `fix`, `docs`, `test`, `refactor`, `chore`. Scopes: `ppe`, `vehicle`, `person`, `orchestrator`,
`dashboard`, `infra`, `fire`, `behavior`, `face-id`.

## Pull requests and the board

* Each PR references its issue with **`Closes #N`** in the description (one line per issue). When the PR is merged
  the issue closes and its card moves to **Done** on the *SafeSiteAI Board* automatically.
* Move your card to **In Progress** when you start, **In Review** when the PR is open.
* Fill the PR template: what changed, how it was tested, metrics / screenshots for model work.
* 1 approval from another member. The author merges (squash) after approval and green checks.

## Never commit

* Weights (`*.pt`, `*.pth`, `*.onnx`, `weights/`), datasets (`data/`, `datasets/`, `runs/`), images of the team.
* Secrets: `.env`, `kaggle.json`, API keys. Notebook secrets live in **Kaggle Secrets**.
* Check before committing: `git status --ignored`.

Share models through the Kaggle notebook version / output, and data through the private Kaggle Dataset.

## Contract changes

`shared/schemas.py` is the contract between services. **Any change needs the approval of all 3 members**
and must update `docs/api-contracts.md` in the same PR. CODEOWNERS enforces the review request.
