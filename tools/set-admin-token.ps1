# Make a permanent researcher (admin) token for a Hugging Face Space and store it
# as the Space's COMMONS_ADMIN_TOKEN secret. The token is saved to a file in your
# user folder and never printed. Usage:
#   .\tools\set-admin-token.ps1 -Space YOUR-NAME/YOUR-SPACE
param([Parameter(Mandatory = $true)][string]$Space)

$bytes = New-Object byte[] 32
[System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
$token = [Convert]::ToBase64String($bytes).TrimEnd('=').Replace('+', '-').Replace('/', '_')

$file = Join-Path $HOME ('.commons-admin-token-' + ($Space -replace '[^A-Za-z0-9-]', '_') + '.txt')
Set-Content -Path $file -Value $token -NoNewline -Encoding ascii

$env:COMMONS_ADMIN_TOKEN = $token          # passed by name, so it stays out of command lines
py -m huggingface_hub.cli.hf spaces secrets add $Space --secrets COMMONS_ADMIN_TOKEN | Out-Null
Remove-Item Env:COMMONS_ADMIN_TOKEN
if ($LASTEXITCODE -ne 0) { Write-Host "Could not set the secret (is 'hf auth login' done?)."; exit 1 }

Write-Host "Done. The Space restarts with the new researcher token."
Write-Host "Your token is saved in: $file"
Write-Host "Open it with:  notepad `"$file`"   then paste it into /world -> Researcher."
