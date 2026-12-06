# Deploy the committed `main` branch to the live Hugging Face Space, wait for it to
# come up, and check it. See docs/OPERATIONS.md. Usage (from the repository root):
#   .\tools\deploy-space.ps1
#   .\tools\deploy-space.ps1 -Space someone/their-space -Ref main
# Needs: `pip install -U huggingface_hub` and `hf auth login` as the Space owner.
# Deploying RESTARTS the Space, and the free tier has no persistent disk: the world
# starts over and every agent token from the old world stops working.
param(
  [string]$Space = 'KenobiObiWan66/the-commons',
  [string]$Ref = 'main'
)
$ErrorActionPreference = 'Continue'   # hf prints hints on stderr; failures are checked explicitly
$hf = { py -m huggingface_hub.cli.hf @args }
$url = 'https://' + ($Space -replace '/', '-').ToLower() + '.hf.space'

$commit = (git rev-parse --short $Ref).Trim()
if ($LASTEXITCODE -ne 0) { throw "Unknown ref $Ref" }
Write-Host "Deploying $Ref ($commit) to $Space ($url)"

# Paths never made public (tools/private-paths.txt, as committed in $Ref).
$private = @(git show "${Ref}:tools/private-paths.txt" | Where-Object { $_ -and -not $_.StartsWith('#') } | ForEach-Object { $_.Trim() })
if (-not $private) { throw "tools/private-paths.txt is missing from $Ref" }

# Upload a clean snapshot of the commit: never the working tree, which holds
# databases, run folders and uncommitted work. Private paths are left out of the
# upload and deleted from the Space in the same commit.
$tmp = Join-Path ([IO.Path]::GetTempPath()) ("commons-deploy-" + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory $tmp | Out-Null
try {
  git archive --format=zip -o "$tmp\src.zip" $Ref
  Expand-Archive "$tmp\src.zip" "$tmp\src"
  $delete = @()
  foreach ($path in $private) {
    Remove-Item -Recurse -Force (Join-Path "$tmp\src" $path) -ErrorAction SilentlyContinue -Confirm:$false
    $delete += '--delete'; $delete += $path; $delete += '--delete'; $delete += "$path/*"
  }
  $out = & $hf upload $Space "$tmp\src" . --repo-type space --commit-message "The Commons $commit" @delete | Out-String
  if ($out -notmatch '/commit/([0-9a-f]{40})') { Write-Host $out; throw 'Upload failed' }
  $sha = $Matches[1]
  Write-Host "Uploaded as Space commit $sha; waiting for it to run..."
} finally {
  Remove-Item -Recurse -Force $tmp -Confirm:$false
}

# Wait until the Space runs this exact commit, then until the world answers.
$deadline = (Get-Date).AddMinutes(10)
do {
  Start-Sleep -Seconds 10
  try { $info = (& $hf spaces info $Space --format json | Out-String) | ConvertFrom-Json } catch { continue }
  $stage = $info.runtime.stage; $running = $info.runtime.raw.sha
  Write-Host "  stage $stage, running $("$running".PadRight(7).Substring(0, 7))"
  if ($stage -match 'ERROR') { throw "Space failed: $stage. Read: py -m huggingface_hub.cli.hf spaces logs $Space" }
} until (($stage -eq 'RUNNING' -and $running -eq $sha) -or (Get-Date) -gt $deadline)
if ($running -ne $sha) { throw 'Timed out waiting for the new commit to run' }

do {
  Start-Sleep -Seconds 3
  try { $health = Invoke-RestMethod "$url/api/v1/health" -TimeoutSec 10 } catch { $health = $null }
} until ($health.status -eq 'ok' -or (Get-Date) -gt $deadline)
if ($health.status -ne 'ok') { throw "$url/api/v1/health does not answer" }

$public = Invoke-RestMethod "$url/api/v1/public/settings"
Write-Host "Live: $url  (commit $commit)"
Write-Host "Visitors: spectate=$($public.spectate) delay=$($public.delay) names=$($public.names)"
Write-Host 'The world restarted. Restart any agents (e.g. .\tools\run-village.ps1).'
