param([switch]$Merge)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$safeRoot = $root.Replace('\', '/')
$credentialLines = "protocol=https`nhost=github.com`n`n" | git -c "safe.directory=$safeRoot" credential fill
if ($LASTEXITCODE -ne 0) { throw 'GitHub authentication unavailable; authenticate securely with Git Credential Manager' }
$credentials = @{}
foreach ($line in $credentialLines) {
    if ($line -match '^([^=]+)=(.*)$') { $credentials[$Matches[1]] = $Matches[2] }
}
if (-not $credentials['password']) { throw 'No GitHub credential found; never send a token in chat' }
$headers = @{Authorization=('Bearer ' + $credentials['password']); Accept='application/vnd.github+json'; 'X-GitHub-Api-Version'='2022-11-28'}
$endpoint = 'https://api.github.com/repos/ima-cs/shipping-microservice'
$existing = @(Invoke-RestMethod -Uri ($endpoint + '/pulls?state=open&head=ima-cs:feat/lab9-shipping&base=main') -Headers $headers)
if ($existing.Count -gt 0) {
    $pull = $existing[0]
} else {
    $description = Get-Content -Raw -LiteralPath (Join-Path $root 'docs/lab9-pr.md')
    $body = @{title='Shipping LAB 9: HPA, JWT authorization and Orders mTLS'; head='feat/lab9-shipping'; base='main'; body=$description} | ConvertTo-Json
    $pull = Invoke-RestMethod -Method Post -Uri ($endpoint + '/pulls') -Headers $headers -ContentType 'application/json' -Body ([Text.Encoding]::UTF8.GetBytes($body))
}
$result = @{number=$pull.number; url=$pull.html_url; head=$pull.head.sha}
Write-Output ('PR: ' + $pull.html_url)
if ($Merge) {
    $body = @{sha=$pull.head.sha; merge_method='merge'; commit_title='Merge validated Shipping LAB 9 contribution'} | ConvertTo-Json
    $merged = Invoke-RestMethod -Method Put -Uri ($endpoint + '/pulls/' + $pull.number + '/merge') -Headers $headers -ContentType 'application/json' -Body $body
    if (-not $merged.merged) { throw 'GitHub did not merge the validated PR' }
    $result['mergeCommit'] = $merged.sha
    Write-Output ('Merged preserving individual commits: ' + $merged.sha)
}
$result | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $root '.tools/pr-lab9.json')
