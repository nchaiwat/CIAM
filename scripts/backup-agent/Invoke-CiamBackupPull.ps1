<#
.SYNOPSIS
    Window Asia Central IAM - Off-Site Backup Pull Agent for Windows (PowerShell 5.1+)
    Security: Never hardcodes secrets. Pass API key via -ApiKey parameter.

.EXAMPLE
    .\Invoke-CiamBackupPull.ps1 -CiamUrl "https://ciam.windowasia.com" -ApiKey "<YOUR_BACKUP_API_KEY>" -DestDir "D:\CIAM_Backups" -RetentionDays 30

.EXAMPLE
    # Windows Task Scheduler (Daily at 03:00 AM after 02:30 AM VPS backup):
    schtasks /create /tn "CIAM_Backup_Offsite_Pull" /tr "powershell.exe -NoProfile -ExecutionPolicy Bypass -File C:\CIAMBackup\Invoke-CiamBackupPull.ps1 -CiamUrl https://ciam.windowasia.com -ApiKey <YOUR_BACKUP_API_KEY> -DestDir D:\CIAM_Backups -RetentionDays 30" /sc daily /st 03:00 /ru SYSTEM
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $false)][string]$CiamUrl = "https://ciam.windowasia.com",
    [Parameter(Mandatory = $true)][string]$ApiKey,
    [Parameter(Mandatory = $false)][string]$DestDir = "D:\CIAM_Backups",
    [Parameter(Mandatory = $false)][int]$RetentionDays = 30
)

$ErrorActionPreference = "Stop"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

if (-not (Test-Path -LiteralPath $DestDir)) {
    New-Item -ItemType Directory -Path $DestDir -Force | Out-Null
}

$base = $CiamUrl.TrimEnd("/")
$headers = @{ "X-Backup-API-Key" = $ApiKey }

Write-Host "[1/3] Checking latest backup metadata from $base ..." -ForegroundColor Cyan
$meta = Invoke-RestMethod -Uri "$base/api/v1/backups/pull/latest" -Method Get -Headers $headers -TimeoutSec 30
$fileName = [string]$meta.filename
$expectedSha = ([string]$meta.sha256).ToLower()
$targetPath = Join-Path $DestDir $fileName
$shaSidecar = "$targetPath.sha256"

if ((Test-Path -LiteralPath $targetPath) -and $expectedSha) {
    $existingHash = (Get-FileHash -LiteralPath $targetPath -Algorithm SHA256).Hash.ToLower()
    if ($existingHash -eq $expectedSha) {
        Write-Host "[OK] Already have verified copy: $fileName (SHA-256 matches)." -ForegroundColor Green
        exit 0
    }
}

$tmpPath = "$targetPath.tmp"
Write-Host "[2/3] Downloading $fileName ($([Math]::Round(($meta.size_bytes / 1MB), 2)) MB) ..." -ForegroundColor Cyan
$response = Invoke-WebRequest -Uri "$base/api/v1/backups/pull/latest/download" -Method Get -Headers $headers -OutFile $tmpPath -PassThru -TimeoutSec 300

$actualHash = (Get-FileHash -LiteralPath $tmpPath -Algorithm SHA256).Hash.ToLower()
$headerHash = ([string]$response.Headers["X-Backup-SHA256"]).ToLower()

if ($expectedSha -and ($actualHash -ne $expectedSha)) {
    Remove-Item -LiteralPath $tmpPath -Force -ErrorAction SilentlyContinue
    throw "SHA-256 mismatch against metadata! Expected=$expectedSha Actual=$actualHash"
}
if ($headerHash -and ($actualHash -ne $headerHash)) {
    Remove-Item -LiteralPath $tmpPath -Force -ErrorAction SilentlyContinue
    throw "SHA-256 mismatch against response header! Header=$headerHash Actual=$actualHash"
}

Move-Item -LiteralPath $tmpPath -Destination $targetPath -Force
"$actualHash  $fileName" | Out-File -FilePath $shaSidecar -Encoding ascii -Force
Write-Host "[OK] Saved & verified: $targetPath" -ForegroundColor Green

if ($RetentionDays -gt 0) {
    Write-Host "[3/3] Pruning local backups older than $RetentionDays days ..." -ForegroundColor Cyan
    $cutoff = (Get-Date).AddDays(-$RetentionDays)
    Get-ChildItem -LiteralPath $DestDir -File | Where-Object {
        ($_.Name -like "ciam_backup_*.tar.gz*") -and ($_.LastWriteTime -lt $cutoff)
    } | ForEach-Object {
        Remove-Item -LiteralPath $_.FullName -Force
        Write-Host "  Removed old file: $($_.Name)" -ForegroundColor DarkGray
    }
}
Write-Host "[DONE] Off-site backup pull completed." -ForegroundColor Green
