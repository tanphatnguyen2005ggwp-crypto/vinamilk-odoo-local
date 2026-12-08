[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
$outputDir = Join-Path $repoRoot 'output'
$configPath = Join-Path $outputDir 'api-local.env'
New-Item -ItemType Directory -Path $outputDir -Force | Out-Null

$projectConfig = @{}
foreach ($line in Get-Content -LiteralPath (Join-Path $repoRoot '.env')) {
    if ($line -match '^([A-Z_]+)=(.*)$') { $projectConfig[$Matches[1]] = $Matches[2].Trim().Trim('"').Trim("'") }
}
$database = $projectConfig['ODOO_DB_NAME']
if (-not $database) { $database = 'vinamilk_crm' }
$port = $projectConfig['ODOO_PORT']
if (-not $port) { $port = '18070' }
if ($database -notmatch '^[a-z][a-z0-9_]{0,62}$' -or $port -notmatch '^\d{1,5}$') { throw 'Sai database hoặc cổng trong .env.' }

$apiPassword = $null
if (Test-Path -LiteralPath $configPath) {
    foreach ($line in Get-Content -LiteralPath $configPath) {
        if ($line -match '^ODOO_API_PASSWORD=([A-Za-z0-9]{24,})$') { $apiPassword = $Matches[1] }
    }
}
if (-not $apiPassword) {
    $bytes = New-Object byte[] 24
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
    $apiPassword = -join ($bytes | ForEach-Object { $_.ToString('x2') })
}
# Persist first so a failed or interrupted setup can reuse the same credential.
$localConfig = @("ODOO_API_URL=http://127.0.0.1:$port", "ODOO_API_DB=$database", 'ODOO_API_LOGIN=api.crm', "ODOO_API_PASSWORD=$apiPassword")
[IO.File]::WriteAllLines($configPath, $localConfig, (New-Object Text.UTF8Encoding($false)))
$payloadText = @{ password = $apiPassword } | ConvertTo-Json -Compress
$payloadEncoded = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($payloadText))
Push-Location $repoRoot
try {
    $docker = Get-Command docker -ErrorAction SilentlyContinue
    if (-not $docker) {
        $dockerPath = Join-Path $env:LOCALAPPDATA 'Programs\DockerDesktop\resources\bin\docker.exe'
        if (Test-Path -LiteralPath $dockerPath) { $docker = Get-Command $dockerPath }
    }
    if (-not $docker) { throw 'Chua tim thay Docker CLI. Mo Docker Desktop va terminal moi.' }
    $stderrPath = Join-Path $outputDir 'api-setup-stderr.log'
    # Windows PowerShell 5.1 treats native stderr as an error record even when
    # Docker succeeds. Compose progress belongs in the log, not the success test.
    $savedPreference = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        $setupOutput = $payloadEncoded | & $docker.Source compose run --rm -T --no-deps --entrypoint python3 odoo /opt/vinamilk/scripts/setup_group_api.py 2> $stderrPath
        $setupExitCode = $LASTEXITCODE
    } finally { $ErrorActionPreference = $savedPreference }
    if ($setupExitCode -ne 0) { throw "Khong cau hinh duoc tai khoan API. Xem output/api-setup-stderr.log." }
    $resultLine = @($setupOutput | Where-Object { $_ -like 'VINAMILK_API_SETUP=*' })
    if ($resultLine.Count -ne 1) { throw 'Thieu ket qua xac nhan cau hinh API.' }
    $result = $resultLine[0].Substring('VINAMILK_API_SETUP='.Length) | ConvertFrom-Json
    Write-Host ("API ready: {0}, uid={1}; only own CRM leads." -f $result.login, $result.uid)
    Write-Host 'Local configuration: output/api-local.env'
    Write-Host 'Next: .\scripts\demo_group_api.ps1'
} finally { Pop-Location }
