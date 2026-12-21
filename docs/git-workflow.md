# SafeSiteAI git workflow

## Branches

| Branch | Owner | Scope |
|---|---|---|
| `main` | each member for their module, via PR from `develop` only | finished modules only, one numbered step each |
| `develop` | everyone, via PR | the working branch: every feature PR targets it |
| `feature/ppe` | Mohamed Triki | `services/ppe-service/`, `kaggle/ppe/` |
| `feature/vehicle` | Ibrahim Ben Abdallah | `services/vehicle-service/`, `kaggle/vehicle/` |
| `feature/person` | Skandar Souissi | `services/person-service/`, `kaggle/person/` |

One branch per member. Innovation tasks get a short-lived branch (`feature/fire`, `feature/behavior`,
`feature/face-id`) created by whoever takes the issue.

`main` is protected: pull request required, 1 approval, no direct push.

Flow (since 2026-12-21), three levels:

```
your branch (feature/<module>)  --PR at the end of each issue-->  develop  --PR "Étape N" at the end of the module-->  main
```

1. **Your branch**: all your work (tasks, changes, additions) is committed on your own branch, one commit per
   coherent change ([commits](#commits)).
2. **`develop`**: at the end of **each issue**, you open a PR from your branch to `develop` (`Closes #N`). Every PR
   targets `develop`, never `main`.
3. **`main`**: at the end of **your module** (all its issues merged into `develop`, tested, `docker compose up` works),
   **you** open the PR `develop` → `main` titled `Étape N — <module>` ([Steps on main](#steps-on-main)). Each member
   brings their own module to `main`.

* `main` was reset to the initial skeleton (commit `1ebdde2`) on 2026-12-21; all earlier work is in `develop`. The
  previous `main` is kept as the tag `backup/main-2026-12-21`.
* `develop` is the **default branch** on GitHub: new PRs target it, and `Closes #N` closes the issue when the PR is
  merged into `develop`.

## Steps on `main`

`main` holds the project as a numbered list of finished steps, one merge per step. Read it with
`git log --first-parent --oneline main`.

| Step | Content | Merged when |
|---|---|---|
| 0 | Project skeleton (`1ebdde2`) | done, tag `etape-0` |
| 1 | Setup: API contracts, docker-compose with health checks, board (#1–#4) | #2, #3, #4 closed |
| 2 | PPE module: model + ppe-service | final PPE model chosen and merged into `develop` |
| 3 | Vehicle module | module finished |
| 4 | Person module | module finished |
| 5 | Integration: orchestrator + dashboard | end to end `docker compose up` test passes |
| 6 | Innovations: fire, behavior, face-id | each finished innovation |

The order can change (a step is merged when it is finished), the number follows the merge order.

Merging a step:

1. Check on `develop`: tests pass, `docker compose up` works, `/health` OK on every service.
2. Open a PR **`develop` → `main`** titled `Étape N — <module>`, description:
   * **Livré** : what the step adds (services, models, docs);
   * **Résultats** : metrics, with a link to the doc (e.g. `docs/ppe-model.md`);
   * **Tester** : the commands to run;
   * **Issues** : the issues closed during the step.
3. 1 approval, then **Create a merge commit** (not squash: `main` keeps one merge commit per step, `develop` keeps the
   detail).
4. Tag the merge and publish it as a GitHub release:
   `git tag -a etape-N -m "Étape N — <module>" && git push origin etape-N`, then
   `gh release create etape-N --title "Étape N — <module>" --notes-from-tag`.

Feature PRs into `develop` are squashed (one commit per PR, as before). **Exception**: when another branch is
built on top of the PR's branch (e.g. `feature/ppe-v3` on `feature/ppe-v2`), merge it with **a merge commit**:
a squash would make the next PR conflict on every file both branches touch (PR #20 was merged this way).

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
* 1 approval from another member. The author merges (squash into `develop`) after approval and green checks.

## Never commit

* Weights (`*.pt`, `*.pth`, `*.onnx`, `weights/`), datasets (`data/`, `datasets/`, `runs/`), images of the team.
* Secrets: `.env`, `kaggle.json`, API keys. Notebook secrets live in **Kaggle Secrets**.
* Check before committing: `git status --ignored`.

Share models through the Kaggle notebook version / output, and data through the private Kaggle Dataset.

## Contract changes

`shared/schemas.py` is the contract between services. **Any change needs the approval of all 3 members**
and must update `docs/api-contracts.md` in the same PR. CODEOWNERS enforces the review request.
