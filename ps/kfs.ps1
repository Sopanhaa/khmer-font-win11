# kfs.ps1 — Fixed JSON entry script for khmerfonts PowerShell bridge (read-only operations).
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$RequestFile,

    [Parameter(Mandatory = $true)]
    [string]$ResponseFile
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$modulePath = Join-Path -Path $PSScriptRoot -ChildPath 'KhmerFontSystem.psm1'
Import-Module -Name $modulePath -Force

$operation = ''
$status = 'failed'
$data = $null
$errors = @()

try {
    if (-not (Test-Path -LiteralPath $RequestFile -PathType Leaf)) {
        throw "Request file not found: $RequestFile"
    }

    $rawJson = [System.IO.File]::ReadAllText($RequestFile, [System.Text.Encoding]::UTF8)
    $request = $rawJson | ConvertFrom-Json
    $operation = [string]$request.operation
    $params = $request.params

    switch ($operation) {
        'Get-Environment' {
            $data = Get-Environment
            $status = 'ok'
        }
        'Get-Inventory' {
            $splat = @{}
            if ($null -ne $params) {
                if ($params.PSObject.Properties['systemFontDir'] -and $params.systemFontDir) { $splat['SystemFontDir'] = [string]$params.systemFontDir }
                if ($params.PSObject.Properties['userFontDir'] -and $params.userFontDir) { $splat['UserFontDir'] = [string]$params.userFontDir }
                if ($params.PSObject.Properties['hklmFontsKey'] -and $params.hklmFontsKey) { $splat['HklmFontsKey'] = [string]$params.hklmFontsKey }
                if ($params.PSObject.Properties['hkcuFontsKey'] -and $params.hkcuFontsKey) { $splat['HkcuFontsKey'] = [string]$params.hkcuFontsKey }
            }
            $data = Get-Inventory @splat
            $status = 'ok'
        }
        'Test-Compatibility' {
            $splat = @{}
            if ($null -ne $params) {
                if ($params.PSObject.Properties['familyName'] -and $params.familyName) { $splat['FamilyName'] = [string]$params.familyName }
                if ($params.PSObject.Properties['systemFontDir'] -and $params.systemFontDir) { $splat['SystemFontDir'] = [string]$params.systemFontDir }
                if ($params.PSObject.Properties['userFontDir'] -and $params.userFontDir) { $splat['UserFontDir'] = [string]$params.userFontDir }
                if ($params.PSObject.Properties['hklmFontsKey'] -and $params.hklmFontsKey) { $splat['HklmFontsKey'] = [string]$params.hklmFontsKey }
                if ($params.PSObject.Properties['hkcuFontsKey'] -and $params.hkcuFontsKey) { $splat['HkcuFontsKey'] = [string]$params.hkcuFontsKey }
            }
            $data = Test-Compatibility @splat
            $status = 'ok'
        }
        'Install-Font' {
            $splat = @{ Confirm = $false }
            if ($null -ne $params) {
                if ($params.PSObject.Properties['sourceFile']) { $splat['SourceFile'] = [string]$params.sourceFile }
                if ($params.PSObject.Properties['targetFileName']) { $splat['TargetFileName'] = [string]$params.targetFileName }
                if ($params.PSObject.Properties['registryValueName']) { $splat['RegistryValueName'] = [string]$params.registryValueName }
                if ($params.PSObject.Properties['familyName']) { $splat['FamilyName'] = [string]$params.familyName }
                if ($params.PSObject.Properties['expectedSha256'] -and $params.expectedSha256) { $splat['ExpectedSha256'] = [string]$params.expectedSha256 }
                if ($params.PSObject.Properties['scope'] -and $params.scope) { $splat['Scope'] = [string]$params.scope }
                if ($params.PSObject.Properties['userFontDir'] -and $params.userFontDir) { $splat['UserFontDir'] = [string]$params.userFontDir }
                if ($params.PSObject.Properties['machineFontDir'] -and $params.machineFontDir) { $splat['MachineFontDir'] = [string]$params.machineFontDir }
                if ($params.PSObject.Properties['hkcuFontsKey'] -and $params.hkcuFontsKey) { $splat['HkcuFontsKey'] = [string]$params.hkcuFontsKey }
                if ($params.PSObject.Properties['hklmFontsKey'] -and $params.hklmFontsKey) { $splat['HklmFontsKey'] = [string]$params.hklmFontsKey }
                if ($params.PSObject.Properties['skipSessionLoad'] -and [bool]$params.skipSessionLoad) { $splat['SkipSessionLoad'] = $true }
                if ($params.PSObject.Properties['simulateFailureAfter'] -and $params.simulateFailureAfter) { $splat['SimulateFailureAfter'] = [string]$params.simulateFailureAfter }
                if ($params.PSObject.Properties['whatIf'] -and [bool]$params.whatIf) { $splat['WhatIf'] = $true }
            }
            $data = Install-Font @splat
            $status = if ($data.status -eq 'what_if') { 'what_if' } else { 'ok' }
        }
        'Remove-Font' {
            $splat = @{ Confirm = $false }
            if ($null -ne $params) {
                if ($params.PSObject.Properties['targetFilePath']) { $splat['TargetFilePath'] = [string]$params.targetFilePath }
                if ($params.PSObject.Properties['registryValueName']) { $splat['RegistryValueName'] = [string]$params.registryValueName }
                if ($params.PSObject.Properties['expectedSha256']) { $splat['ExpectedSha256'] = [string]$params.expectedSha256 }
                if ($params.PSObject.Properties['scope'] -and $params.scope) { $splat['Scope'] = [string]$params.scope }
                if ($params.PSObject.Properties['userFontDir'] -and $params.userFontDir) { $splat['UserFontDir'] = [string]$params.userFontDir }
                if ($params.PSObject.Properties['machineFontDir'] -and $params.machineFontDir) { $splat['MachineFontDir'] = [string]$params.machineFontDir }
                if ($params.PSObject.Properties['hkcuFontsKey'] -and $params.hkcuFontsKey) { $splat['HkcuFontsKey'] = [string]$params.hkcuFontsKey }
                if ($params.PSObject.Properties['hklmFontsKey'] -and $params.hklmFontsKey) { $splat['HklmFontsKey'] = [string]$params.hklmFontsKey }
                if ($params.PSObject.Properties['skipSessionLoad'] -and [bool]$params.skipSessionLoad) { $splat['SkipSessionLoad'] = $true }
                if ($params.PSObject.Properties['whatIf'] -and [bool]$params.whatIf) { $splat['WhatIf'] = $true }
            }
            $data = Remove-Font @splat
            $status = if ($data.status -eq 'what_if') { 'what_if' } else { 'ok' }
        }
        'New-Backup' {
            $splat = @{ Confirm = $false }
            if ($null -ne $params) {
                if ($params.PSObject.Properties['backupDir']) { $splat['BackupDir'] = [string]$params.backupDir }
                if ($params.PSObject.Properties['items']) { $splat['Items'] = @($params.items) }
                if ($params.PSObject.Properties['whatIf'] -and [bool]$params.whatIf) { $splat['WhatIf'] = $true }
            }
            $data = New-Backup @splat
            $status = if ($data.status -eq 'what_if') { 'what_if' } else { 'ok' }
        }
        'Restore-Backup' {
            $splat = @{ Confirm = $false }
            if ($null -ne $params) {
                if ($params.PSObject.Properties['backupFile']) { $splat['BackupFile'] = [string]$params.backupFile }
                if ($params.PSObject.Properties['targetFileName']) { $splat['TargetFileName'] = [string]$params.targetFileName }
                if ($params.PSObject.Properties['registryValueName']) { $splat['RegistryValueName'] = [string]$params.registryValueName }
                if ($params.PSObject.Properties['familyName']) { $splat['FamilyName'] = [string]$params.familyName }
                if ($params.PSObject.Properties['expectedSha256']) { $splat['ExpectedSha256'] = [string]$params.expectedSha256 }
                if ($params.PSObject.Properties['userFontDir'] -and $params.userFontDir) { $splat['UserFontDir'] = [string]$params.userFontDir }
                if ($params.PSObject.Properties['hkcuFontsKey'] -and $params.hkcuFontsKey) { $splat['HkcuFontsKey'] = [string]$params.hkcuFontsKey }
                if ($params.PSObject.Properties['hklmFontsKey'] -and $params.hklmFontsKey) { $splat['HklmFontsKey'] = [string]$params.hklmFontsKey }
                if ($params.PSObject.Properties['skipSessionLoad'] -and [bool]$params.skipSessionLoad) { $splat['SkipSessionLoad'] = $true }
                if ($params.PSObject.Properties['simulateFailureAfter'] -and $params.simulateFailureAfter) { $splat['SimulateFailureAfter'] = [string]$params.simulateFailureAfter }
                if ($params.PSObject.Properties['whatIf'] -and [bool]$params.whatIf) { $splat['WhatIf'] = $true }
            }
            $data = Restore-Backup @splat
            $status = if ($data.status -eq 'what_if') { 'what_if' } else { 'ok' }
        }
        default {
            $errors += [PSCustomObject]@{
                code    = 'UNKNOWN_OPERATION'
                message = "Operation '$operation' is not allowed or not implemented"
            }
            $status = 'failed'
        }
    }
} catch {
    $errors += [PSCustomObject]@{
        code    = 'POWERSHELL_EXCEPTION'
        message = $_.Exception.Message
    }
    $status = 'failed'
}

$response = [PSCustomObject]@{
    status    = $status
    operation = $operation
    data      = $data
    errors    = $errors
}

$jsonOut = $response | ConvertTo-Json -Depth 10
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllText($ResponseFile, $jsonOut, $utf8NoBom)

if ($status -notin @('ok', 'what_if')) {
    exit 1
}
exit 0
