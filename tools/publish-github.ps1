# Publish the core game (main without brains/) to the public GitHub repository.
# See docs/OPERATIONS.md. Usage (from the repository root):
#   .\tools\publish-github.ps1
#   .\tools\publish-github.ps1 -Ref main -Message "What changed"
# Builds a commit whose tree is `Ref` minus the private paths below, on top of the
# local `github` branch (which mirrors GitHub's main), and pushes it. main's own
# history is never pushed. Needs push access to the `origin` remote (gh auth login).
param(
  [string]$Ref = 'main',
  [string]$Message = ''
)
$ErrorActionPreference = 'Continue'
# brains/ is developed separately; these files need it to run.
$private = @('brains', 'tests/test_brains.py', 'tests/test_water_learning.py',
             'tools/lineage_trial.py', 'tools/run-village.ps1')

Set-Location (Split-Path $PSScriptRoot -Parent)
if (-not (git remote get-url origin 2>$null)) {
  git remote add origin https://github.com/Aradhya2708/the-commons.git
}
git fetch -q origin main
$parent = (git rev-parse origin/main).Trim()
$source = (git rev-parse --short $Ref).Trim()

# Build the tree in a throwaway index, so neither the working tree nor the real index changes.
$env:GIT_INDEX_FILE = Join-Path ([IO.Path]::GetTempPath()) ("commons-publish-" + [guid]::NewGuid().ToString('N'))
try {
  git read-tree $Ref
  git rm -r -q --cached --ignore-unmatch -- @private | Out-Null
  $tree = (git write-tree).Trim()
} finally {
  Remove-Item $env:GIT_INDEX_FILE -ErrorAction SilentlyContinue
  Remove-Item Env:GIT_INDEX_FILE
}

if ($tree -eq (git rev-parse "$parent^{tree}").Trim()) {
  Write-Host "GitHub already matches $Ref ($source) without brains/. Nothing to publish."
  exit 0
}
if (-not $Message) { $Message = "Update from main $source" }
$body = "$Message`n`nCore game as of main $source (brains/ not included)."
$commit = ($body | git commit-tree $tree -p $parent).Trim()
git update-ref refs/heads/github $commit
git push origin "${commit}:refs/heads/main"
if ($LASTEXITCODE -ne 0) { throw 'Push failed' }
Write-Host "Published $source as $($commit.Substring(0, 7)): https://github.com/Aradhya2708/the-commons"
