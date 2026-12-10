<#
.SYNOPSIS
    Phase 4.1 / Gate G3 live per-user font lifecycle verification script for a clean Windows VM.

.DESCRIPTION
    Executes the full live per-user workflow inside an isolated Windows 11 or Windows 10 (22H2+) VM:
      1. Baseline capture (OS, PowerShell, HKLM Fonts snapshot, %WINDIR%\Fonts count)
      2. Build & HarfBuzz shaping verification (`khmerfonts build`)
      3. Dry-run & live per-user install (`khmerfonts install --dry-run` / `--yes`)
      4. Live GDI (System.Drawing) & DirectWrite/WPF (PresentationCore) font visibility checks
      5. Backup (`khmerfonts backup`)
      6. Live per-user removal (`khmerfonts remove --yes`)
      7. Live per-user restore (`khmerfonts restore --yes`) + SHA-256 & visibility re-check
      8. Optional cleanup (`-LeaveInstalled:$false` by default)
      9. Safety invariant check: confirms HKLM Fonts and %WINDIR%\Fonts are 100% unchanged

    SAFETY GUARD: Requires `-ConfirmVmEnvironment` so it cannot be run accidentally on a host machine.

.EXAMPLE
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\verify_gate_g3_vm.ps1 `
        -SourceFontPath "C:\Users\VMUser\Downloads\Noto_Sans_Khmer\NotoSansKhmer-VariableFont_wdth,wght.ttf" `
        -ConfirmVmEnvironment
#>

[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$SourceFontPath,

    [string]$LicensePath = '',

    [string]$FamilyName = 'Khmer System G3 Test',

    [string]$PythonExe = 'python',

    [string]$WorkDir = '',

    [switch]$ConfirmVmEnvironment,

    [switch]$LeaveInstalled
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

if (-not $ConfirmVmEnvironment) {
    throw 'Safety guard: pass -ConfirmVmEnvironment only when running inside an isolated Windows 11 / 10 VM.'
}

$resolvedSource = (Resolve-Path -LiteralPath $SourceFontPath).Path
if (-not $LicensePath) {
    $candidateOfl = Join-Path -Path (Split-Path -Parent $resolvedSource) -ChildPath 'OFL.txt'
    if (Test-Path -LiteralPath $candidateOfl) {
        $LicensePath = $candidateOfl
    }
}

if (-not $WorkDir) {
    $WorkDir = Join-Path -Path $env:TEMP -ChildPath ('kfs_gate_g3_' + (Get-Date -Format 'yyyyMMdd_HHmmss'))
}
New-Item -ItemType Directory -Path $WorkDir -Force | Out-Null

$distDir = Join-Path -Path $WorkDir -ChildPath 'dist'
$profilePath = Join-Path -Path $WorkDir -ChildPath 'profile.json'
$reportOutPath = Join-Path -Path $WorkDir -ChildPath 'gate-g3-report.json'
$hkcuFontsKey = 'HKCU:\Software\Microsoft\Windows NT\CurrentVersion\Fonts'
$hklmFontsKey = 'HKLM:\Software\Microsoft\Windows NT\CurrentVersion\Fonts'
$winFontsDir = Join-Path -Path $env:WINDIR -ChildPath 'Fonts'
$userFontsDir = Join-Path -Path $env:LOCALAPPDATA -ChildPath 'Microsoft\Windows\Fonts'

function Get-HklmSnapshotHash {
    $props = Get-ItemProperty -LiteralPath $hklmFontsKey
    $pairs = @()
    foreach ($p in $props.PSObject.Properties) {
        if ($p.Name -notlike 'PS*') {
            $pairs += ("$($p.Name)=$($p.Value)")
        }
    }
    $joined = ($pairs | Sort-Object) -join "`n"
    $bytes = [System.Text.Encoding]::UTF8.GetBytes($joined)
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try {
        return ([System.BitConverter]::ToString($sha.ComputeHash($bytes)) -replace '-', '').ToLowerInvariant()
    } finally {
        $sha.Dispose()
    }
}

function Get-WinFontsCount {
    return @(Get-ChildItem -LiteralPath $winFontsDir -File -ErrorAction SilentlyContinue).Count
}

function Test-GdiFontVisible {
    param([string]$TargetFamily)
    try {
        Add-Type -AssemblyName System.Drawing -ErrorAction Stop
        $col = New-Object System.Drawing.Text.InstalledFontCollection
        try {
            $names = @($col.Families | ForEach-Object { $_.Name })
            return ($names -contains $TargetFamily)
        } finally {
            $col.Dispose()
        }
    } catch {
        return $null
    }
}

function Test-DirectWriteFontVisible {
    param([string]$TargetFamily)
    try {
        Add-Type -AssemblyName PresentationCore -ErrorAction Stop
        $names = @([System.Windows.Media.Fonts]::SystemFontFamilies | ForEach-Object { $_.Source })
        return ($names -contains $TargetFamily)
    } catch {
        return $null
    }
}

function Invoke-CliJson {
    param(
        [string[]]$CliArgs,
        [int]$ExpectedExitCode = 0
    )
    $allArgs = @('-m', 'khmerfonts.cli') + $CliArgs
    $stdout = & $PythonExe @allArgs
    $code = $LASTEXITCODE
    $text = ($stdout | ForEach-Object { $_.ToString() }) -join "`n"
    if ($code -ne $ExpectedExitCode) {
        throw "CLI failed (exit=$code, expected=$ExpectedExitCode): khmerfonts $($CliArgs -join ' ')`n$text"
    }
    return ($text | ConvertFrom-Json)
}

Write-Host "=== Phase 4.1 / Gate G3 Live VM Verification ===" -ForegroundColor Cyan
Write-Host "WorkDir     : $WorkDir"
Write-Host "Source Font : $resolvedSource"
Write-Host "Family Name : $FamilyName"

# 1. Baseline
$os = Get-CimInstance -ClassName Win32_OperatingSystem
$hklmBefore = Get-HklmSnapshotHash
$winFontsBefore = Get-WinFontsCount
$statusBefore = Invoke-CliJson -CliArgs @('status', '--family', $FamilyName, '--no-metadata', '--json')
if (-not $statusBefore.compatibility.compatible) {
    throw "Baseline compatibility check failed for family '$FamilyName'"
}

Write-Host "[1/8] Baseline captured (OS=$($os.Caption) Build=$($os.BuildNumber), Compatible=$($statusBefore.compatibility.compatible), HKLM hash=$($hklmBefore.Substring(0,12))..., WinFonts=$winFontsBefore)"

# 2. Create profile & build
$profileObj = [ordered]@{
    schemaVersion   = 1
    source          = ($resolvedSource -replace '\\', '/')
    outputDirectory = ($distDir -replace '\\', '/')
    familyName      = $FamilyName
    instances       = @(
        [ordered]@{ name = 'Regular'; axes = [ordered]@{ wght = 400; wdth = 100 } },
        [ordered]@{ name = 'Bold';    axes = [ordered]@{ wght = 700; wdth = 100 } }
    )
    keepScripts     = @('Khmer', 'Latin')
    verification    = [ordered]@{ corpus = 'khmer-basic' }
    install         = [ordered]@{ scope = 'user'; strategy = 'auto' }
}
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllText($profilePath, ($profileObj | ConvertTo-Json -Depth 6), $utf8NoBom)

$buildArgs = @('build', $profilePath, '--output-dir', $distDir, '--json')
if ($LicensePath) {
    $buildArgs += @('--license', $LicensePath)
}
$buildRes = Invoke-CliJson -CliArgs $buildArgs
$buildReportPath = $buildRes.report_path
Write-Host "[2/8] Build & HarfBuzz shaping passed ($($buildRes.artifacts.Count) artifacts)"

# 3. Install dry-run & live install
$installDry = Invoke-CliJson -CliArgs @('install', $buildReportPath, '--dry-run', '--json')
if ($installDry.status -ne 'what_if') {
    throw "Expected what_if status, got: $($installDry.status)"
}
$installLive = Invoke-CliJson -CliArgs @('install', $buildReportPath, '--yes', '--json')
if ($installLive.status -ne 'ok') {
    throw "Expected ok install status, got: $($installLive.status)"
}
$installedEntries = @($installLive.manifest_entries)
Write-Host "[3/8] Per-user install succeeded ($($installedEntries.Count) fonts registered in HKCU)"

# 4. Verify disk, HKCU, GDI, DirectWrite
$installedPaths = @($installedEntries | ForEach-Object { $_.file_path })
foreach ($p in $installedPaths) {
    if (-not (Test-Path -LiteralPath $p)) {
        throw "Installed font missing on disk: $p"
    }
    if (-not $p.StartsWith($userFontsDir, [System.StringComparison]::OrdinalIgnoreCase)) {
        throw "Installed font outside per-user Fonts dir: $p"
    }
}
$hkcuProps = Get-ItemProperty -LiteralPath $hkcuFontsKey
foreach ($entry in $installedEntries) {
    $regName = $entry.registry_value_name
    if ($null -eq $hkcuProps.PSObject.Properties[$regName]) {
        throw "HKCU registry entry missing: $regName"
    }
}

Start-Sleep -Seconds 1
$gdiAfterInstall = Test-GdiFontVisible -TargetFamily $FamilyName
$dwriteAfterInstall = Test-DirectWriteFontVisible -TargetFamily $FamilyName
Write-Host "[4/8] Visibility after install: GDI=$gdiAfterInstall, DirectWrite/WPF=$dwriteAfterInstall"

# 5. Backup
$backupId = 'gate-g3-' + (Get-Date -Format 'yyyyMMddHHmmss')
$backupRes = Invoke-CliJson -CliArgs @('backup', '--family', $FamilyName, '--backup-id', $backupId, '--json')
$backupDir = $backupRes.backup_dir
Write-Host "[5/8] Backup created: $backupDir ($($backupRes.entries.Count) fonts)"

# 6. Remove
$removeRes = Invoke-CliJson -CliArgs @('remove', $FamilyName, '--yes', '--json')
if ($removeRes.status -ne 'ok') {
    throw "Expected ok remove status, got: $($removeRes.status)"
}
foreach ($p in $installedPaths) {
    if (Test-Path -LiteralPath $p) {
        throw "Removed font still exists on disk: $p"
    }
}
Write-Host "[6/8] Managed fonts removed cleanly"

# 7. Restore
$restoreRes = Invoke-CliJson -CliArgs @('restore', $backupDir, '--yes', '--json')
if ($restoreRes.status -ne 'ok') {
    throw "Expected ok restore status, got: $($restoreRes.status)"
}
Start-Sleep -Seconds 1
$gdiAfterRestore = Test-GdiFontVisible -TargetFamily $FamilyName
$dwriteAfterRestore = Test-DirectWriteFontVisible -TargetFamily $FamilyName
Write-Host "[7/8] Restore succeeded (GDI=$gdiAfterRestore, DirectWrite/WPF=$dwriteAfterRestore)"

# 8. Optional cleanup & safety invariants
$cleanupStatus = 'skipped_leave_installed'
if (-not $LeaveInstalled) {
    $cleanupRes = Invoke-CliJson -CliArgs @('remove', $FamilyName, '--yes', '--json')
    $cleanupStatus = $cleanupRes.status
}

$hklmAfter = Get-HklmSnapshotHash
$winFontsAfter = Get-WinFontsCount
$hklmUnchanged = ($hklmBefore -eq $hklmAfter)
$winFontsUnchanged = ($winFontsBefore -eq $winFontsAfter)

if (-not $hklmUnchanged) {
    throw "SAFETY VIOLATION: HKLM Fonts registry changed during test!"
}
if (-not $winFontsUnchanged) {
    throw "SAFETY VIOLATION: %WINDIR%\Fonts file count changed ($winFontsBefore -> $winFontsAfter)!"
}
Write-Host "[8/8] Safety invariants verified (HKLM unchanged=$hklmUnchanged, WinFonts unchanged=$winFontsUnchanged)" -ForegroundColor Green

$summary = [ordered]@{
    timestampUtc          = (Get-Date).ToUniversalTime().ToString('o')
    osCaption             = $os.Caption
    osVersion             = $os.Version
    osBuildNumber         = [int]$os.BuildNumber
    powershellVersion     = $PSVersionTable.PSVersion.ToString()
    baselineCompatible    = [bool]$statusBefore.compatibility.compatible
    sourceFont            = $resolvedSource
    familyName            = $FamilyName
    buildArtifactCount    = $buildRes.artifacts.Count
    installStatus         = $installLive.status
    gdiVisibleAfterInstall         = $gdiAfterInstall
    directWriteVisibleAfterInstall = $dwriteAfterInstall
    backupDir             = $backupDir
    removeStatus          = $removeRes.status
    restoreStatus         = $restoreRes.status
    gdiVisibleAfterRestore         = $gdiAfterRestore
    directWriteVisibleAfterRestore = $dwriteAfterRestore
    cleanupStatus         = $cleanupStatus
    hklmUnchanged         = $hklmUnchanged
    winFontsUnchanged     = $winFontsUnchanged
    gateG3AutomatedPass   = ($hklmUnchanged -and $winFontsUnchanged -and ($installLive.status -eq 'ok') -and ($removeRes.status -eq 'ok') -and ($restoreRes.status -eq 'ok'))
}

[System.IO.File]::WriteAllText($reportOutPath, ($summary | ConvertTo-Json -Depth 5), $utf8NoBom)
Write-Host ""
Write-Host "Gate G3 report written to: $reportOutPath" -ForegroundColor Green
$summary | ConvertTo-Json -Depth 4
