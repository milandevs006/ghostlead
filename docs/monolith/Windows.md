# Windows PowerShell · install and review

Use the bundle to bring the three commits into your existing checkout. It carries only the feature changes and requires the verified v0.3.0 base. The source directory in the same ZIP is a complete alternative for reading the code. Keep the existing SQLite database in its original workspace.

## Import the delivered branch

Extract the delivery ZIP, then run this from PowerShell. Select the delivered `.bundle` file path when prompted. This creates an adjacent review worktree, preserving any existing local work in D:\ghostlead.

```powershell
Set-Location -LiteralPath 'D:\ghostlead'
$bundle = (Resolve-Path -LiteralPath (Read-Host 'Path to GhostLead-MONOLITH.bundle')).Path
git status --short --branch
git fetch origin develop
git bundle verify "$bundle"
git fetch "$bundle" 'refs/heads/feature/project-monolith:refs/remotes/monolith-review/precision'
git log --oneline fc0cff32e9e07cb4bcc391e3f462816e2d4458d6..refs/remotes/monolith-review/precision
git diff --stat fc0cff32e9e07cb4bcc391e3f462816e2d4458d6 refs/remotes/monolith-review/precision
git worktree add -b feature/project-monolith 'D:\ghostlead-monolith' refs/remotes/monolith-review/precision
Set-Location -LiteralPath 'D:\ghostlead-monolith'
git status --short --branch
git log -1 --oneline --decorate
```

If `feature/project-monolith` already exists locally, inspect it with `git worktree list` and `git log --left-right --oneline feature/project-monolith...refs/remotes/monolith-review/precision`. From its existing clean worktree use `git merge --ff-only refs/remotes/monolith-review/precision`. A divergent branch requires review.

## Install and start

The separate worktree uses its own empty database by default. To review your own records, stop the servers first and make an SQLite backup using the repository's existing backup procedure. Set `GHOSTLEAD_DATABASE_URL` to the **backup copy** in the backend terminal. The owner account, verification history, journeys and workspace records in that copy remain available.

```powershell
Set-Location -LiteralPath 'D:\ghostlead-monolith'
python -m pip install -r requirements-dev.txt
Set-Location frontend
npm ci
npm run build
```

**Backend terminal**

```powershell
Set-Location -LiteralPath 'D:\ghostlead-monolith'
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

**Frontend terminal**

```powershell
Set-Location -LiteralPath 'D:\ghostlead-monolith\frontend'
npm run start -- -H 127.0.0.1 -p 3000
```

Open [the workspace](http://127.0.0.1:3000). Use `npm run dev -- -H 127.0.0.1 -p 3000` for development. Stage 3.7 and external services are unnecessary for the workspace.

## Re-run the checks

```powershell
Set-Location -LiteralPath 'D:\ghostlead-monolith'
python -m pytest -q
Set-Location frontend
npm run lint
npx --no-install tsc --noEmit
npm run build
$modelOut = Join-Path $env:TEMP ('ghostlead-model-' + [guid]::NewGuid())
npx --no-install tsc src/app/analytics-model.ts --target ES2022 --module commonjs --skipLibCheck --outDir "$modelOut"
node tests/analytics-model.test.cjs (Join-Path $modelOut 'analytics-model.js')
```

The optional browser checks require Chromium, Python Playwright and axe-core. The following commands keep the browser test dependency outside the frontend lockfile. Stop the running frontend and backend first to free ports 3000 and 8000.

```powershell
Set-Location -LiteralPath 'D:\ghostlead-monolith'
python -m pip install playwright
python -m playwright install chromium
$qaDir = Join-Path $env:TEMP 'ghostlead-monolith-browser-tools'
npm install --prefix "$qaDir" --no-save --package-lock=false axe-core@4.14.1
$runDir = Join-Path $env:TEMP ('ghostlead-review-' + [guid]::NewGuid())
python tests/ui/workspace_review.py --axe (Join-Path $qaDir 'node_modules\axe-core\axe.min.js') --out "$runDir"
```

## Push the reviewed branch

```powershell
Set-Location -LiteralPath 'D:\ghostlead-monolith'
git status --short --branch
git diff --check fc0cff32e9e07cb4bcc391e3f462816e2d4458d6 HEAD
git log --oneline fc0cff32e9e07cb4bcc391e3f462816e2d4458d6..HEAD
git push -u origin HEAD:refs/heads/feature/project-monolith
git ls-remote --heads origin feature/project-monolith
git rev-parse HEAD
git status --short --branch
```

Compare the two commit IDs. The push targets only the named feature branch. Opening or merging a pull request is a separate action.

## Per-phase staging and inspection

The bundle already includes the implementation, regression and documentation commits. For a manual reconstruction from the delivered source tree, the following helper stages only the exact paths in each supplied commit, inspects their diffs, then commits and pushes. Use it **as an alternative** to importing the completed branch. Start in a clean new worktree at the verified base after fetching the bundle ref above. The helper stops after a failing Git command.

```powershell
Set-Location -LiteralPath 'D:\ghostlead'
git worktree add -b feature/project-monolith 'D:\ghostlead-monolith' fc0cff32e9e07cb4bcc391e3f462816e2d4458d6
Set-Location -LiteralPath 'D:\ghostlead-monolith'
$phases = @(git rev-list --reverse fc0cff32e9e07cb4bcc391e3f462816e2d4458d6..refs/remotes/monolith-review/precision)
function Publish-Phase([string]$revision) {
    $files = @(git diff-tree --no-commit-id --name-only -r $revision)
    git restore --source=$revision --worktree -- $files
    if ($LASTEXITCODE) { throw 'Restoring phase files failed.' }
    git add -- $files
    if ($LASTEXITCODE) { throw 'Staging failed.' }
    git diff --cached --stat
    git diff --cached --check
    if ($LASTEXITCODE) { throw 'Staged checks failed.' }
    git diff --cached
    git commit -C $revision
    if ($LASTEXITCODE) { throw 'Commit failed.' }
    git push -u origin HEAD:refs/heads/feature/project-monolith
    if ($LASTEXITCODE) { throw 'Feature push failed.' }
    git status --short --branch
    git ls-remote --heads origin feature/project-monolith
}
Publish-Phase $phases[0]  # 05 application and design system
Publish-Phase $phases[1]  # 06 regression tests and verification
Publish-Phase $phases[2]  # 07 documentation and review assets
```

## Roll back safely

Stop both review servers with Ctrl+C. Start the original backend and frontend from D:\ghostlead using its existing database configuration. The separate review worktree can stay in place. There are no database migrations to reverse. A feature branch push alone does not deploy the application or change either long-lived branch. If you later merge this branch through a pull request, use that pull request's revert workflow and inspect the resulting code diff before deployment.
