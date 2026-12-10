# KhmerFontSystem.psm1 — Read-only Windows font environment, inventory, and compatibility checks.
# Compatible with Windows PowerShell 5.1. No Invoke-Expression, no Add-Type, no system writes.

Set-StrictMode -Version Latest

function Get-Environment {
    [CmdletBinding()]
    param()

    $osVersion = [System.Environment]::OSVersion.Version
    $ntKey = 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
    $ntProps = Get-ItemProperty -Path $ntKey -ErrorAction SilentlyContinue

    $buildNumber = 0
    if ($null -ne $ntProps -and $null -ne $ntProps.CurrentBuildNumber) {
        [void][int]::TryParse([string]$ntProps.CurrentBuildNumber, [ref]$buildNumber)
    }
    if ($buildNumber -eq 0) {
        $buildNumber = [int]$osVersion.Build
    }

    $displayVersion = ''
    if ($null -ne $ntProps -and $null -ne $ntProps.DisplayVersion) {
        $displayVersion = [string]$ntProps.DisplayVersion
    }

    $productName = ''
    if ($null -ne $ntProps -and $null -ne $ntProps.ProductName) {
        $productName = [string]$ntProps.ProductName
    }

    $identity = [System.Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object System.Security.Principal.WindowsPrincipal($identity)
    $isElevated = $principal.IsInRole([System.Security.Principal.WindowsBuiltInRole]::Administrator)

    $localAppData = [string]$env:LOCALAPPDATA
    $userFontsDir = if ($localAppData) {
        Join-Path -Path $localAppData -ChildPath 'Microsoft\Windows\Fonts'
    } else {
        ''
    }
    $userFontsDirExists = if ($userFontsDir) { Test-Path -LiteralPath $userFontsDir -PathType Container } else { $false }

    $execPolicy = 'Unknown'
    try {
        $execPolicy = (Get-ExecutionPolicy).ToString()
    } catch {
        $execPolicy = 'Unknown'
    }

    return [PSCustomObject]@{
        osName             = $productName
        osVersion          = $osVersion.ToString()
        buildNumber        = $buildNumber
        displayVersion     = $displayVersion
        powershellVersion  = $PSVersionTable.PSVersion.ToString()
        executionPolicy    = $execPolicy
        isElevated         = [bool]$isElevated
        localAppData       = $localAppData
        userFontsDir       = $userFontsDir
        userFontsDirExists = [bool]$userFontsDirExists
    }
}

function Get-FontFilesInDir {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)]
        [AllowEmptyString()]
        [string]$DirectoryPath
    )

    if (-not $DirectoryPath -or -not (Test-Path -LiteralPath $DirectoryPath -PathType Container)) {
        return @()
    }

    $allowedExt = @('.ttf', '.otf', '.ttc', '.otc')
    $files = Get-ChildItem -LiteralPath $DirectoryPath -File -ErrorAction SilentlyContinue |
        Where-Object { $allowedExt -contains $_.Extension.ToLowerInvariant() } |
        Sort-Object -Property Name

    $result = @()
    foreach ($file in $files) {
        $result += [PSCustomObject]@{
            name     = $file.Name
            fullPath = $file.FullName
            length   = [int64]$file.Length
        }
    }
    return $result
}

function Get-RegistryFontEntries {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)]
        [string]$RegistryPath,

        [Parameter(Mandatory = $true)]
        [ValidateSet('machine', 'user')]
        [string]$Scope,

        [Parameter(Mandatory = $true)]
        [AllowEmptyString()]
        [string]$DefaultFontDir
    )

    if (-not (Test-Path -LiteralPath $RegistryPath)) {
        return @()
    }

    $item = Get-ItemProperty -LiteralPath $RegistryPath -ErrorAction SilentlyContinue
    if ($null -eq $item) {
        return @()
    }

    $entries = @()
    foreach ($prop in $item.PSObject.Properties) {
        if ($prop.Name -in @('PSPath', 'PSParentPath', 'PSChildName', 'PSDrive', 'PSProvider')) {
            continue
        }
        $rawVal = [string]$prop.Value
        if (-not $rawVal) {
            continue
        }
        $resolvedPath = $rawVal
        if (-not [System.IO.Path]::IsPathRooted($rawVal) -and $DefaultFontDir) {
            $resolvedPath = Join-Path -Path $DefaultFontDir -ChildPath $rawVal
        }
        $entries += [PSCustomObject]@{
            scope        = $Scope
            registryName = $prop.Name
            valueData    = $rawVal
            filePath     = $resolvedPath
            fileExists   = [bool](Test-Path -LiteralPath $resolvedPath -PathType Leaf)
        }
    }
    return $entries
}

function Get-Inventory {
    [CmdletBinding()]
    param(
        [string]$SystemFontDir = (Join-Path -Path $env:WINDIR -ChildPath 'Fonts'),
        [string]$UserFontDir = $(if ($env:LOCALAPPDATA) { Join-Path -Path $env:LOCALAPPDATA -ChildPath 'Microsoft\Windows\Fonts' } else { '' }),
        [string]$HklmFontsKey = 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts',
        [string]$HkcuFontsKey = 'HKCU:\Software\Microsoft\Windows NT\CurrentVersion\Fonts'
    )

    $systemFiles = @(Get-FontFilesInDir -DirectoryPath $SystemFontDir)
    $userFiles = @(Get-FontFilesInDir -DirectoryPath $UserFontDir)
    $machineRegs = @(Get-RegistryFontEntries -RegistryPath $HklmFontsKey -Scope 'machine' -DefaultFontDir $SystemFontDir)
    $userRegs = @(Get-RegistryFontEntries -RegistryPath $HkcuFontsKey -Scope 'user' -DefaultFontDir $UserFontDir)

    return [PSCustomObject]@{
        systemFontDir = $SystemFontDir
        userFontDir   = $UserFontDir
        systemFiles   = $systemFiles
        userFiles     = $userFiles
        registrations = @($machineRegs + $userRegs)
    }
}

function Test-Compatibility {
    [CmdletBinding()]
    param(
        [string]$FamilyName = '',
        [string]$SystemFontDir = (Join-Path -Path $env:WINDIR -ChildPath 'Fonts'),
        [string]$UserFontDir = $(if ($env:LOCALAPPDATA) { Join-Path -Path $env:LOCALAPPDATA -ChildPath 'Microsoft\Windows\Fonts' } else { '' }),
        [string]$HklmFontsKey = 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts',
        [string]$HkcuFontsKey = 'HKCU:\Software\Microsoft\Windows NT\CurrentVersion\Fonts'
    )

    $envInfo = Get-Environment
    $inventory = Get-Inventory `
        -SystemFontDir $SystemFontDir `
        -UserFontDir $UserFontDir `
        -HklmFontsKey $HklmFontsKey `
        -HkcuFontsKey $HkcuFontsKey

    $findings = @()

    if ($envInfo.buildNumber -lt 17763) {
        $findings += [PSCustomObject]@{
            blocking = $true
            code     = 'COMPAT_UNSUPPORTED_WINDOWS_BUILD'
            message  = "Windows build $($envInfo.buildNumber) is below minimum required build 17763 for per-user fonts"
            detail   = [string]$envInfo.buildNumber
        }
    }

    $psVer = [version]$envInfo.powershellVersion
    if ($psVer.Major -lt 5 -or ($psVer.Major -eq 5 -and $psVer.Minor -lt 1)) {
        $findings += [PSCustomObject]@{
            blocking = $true
            code     = 'COMPAT_UNSUPPORTED_POWERSHELL'
            message  = "PowerShell $($envInfo.powershellVersion) is below minimum required version 5.1"
            detail   = $envInfo.powershellVersion
        }
    }

    if (-not $envInfo.localAppData) {
        $findings += [PSCustomObject]@{
            blocking = $true
            code     = 'COMPAT_MISSING_LOCALAPPDATA'
            message  = 'LOCALAPPDATA environment variable is not set'
            detail   = $null
        }
    }

    if ($FamilyName) {
        $needle = $FamilyName.Trim().ToLowerInvariant()
        foreach ($reg in $inventory.registrations) {
            $regClean = ($reg.registryName -replace '\s*\((TrueType|OpenType|All Res)\)\s*$', '').Trim().ToLowerInvariant()
            if ($regClean -eq $needle) {
                if ($reg.scope -eq 'machine') {
                    $findings += [PSCustomObject]@{
                        blocking = $true
                        code     = 'COMPAT_FAMILY_IN_HKLM'
                        message  = "Family '$FamilyName' is already registered machine-wide in HKLM"
                        detail   = $reg.registryName
                    }
                } else {
                    $findings += [PSCustomObject]@{
                        blocking = $false
                        code     = 'COMPAT_FAMILY_IN_HKCU'
                        message  = "Family '$FamilyName' is already registered per-user in HKCU"
                        detail   = $reg.registryName
                    }
                }
            }
        }
    }

    $hasBlocking = @($findings | Where-Object { $_.blocking }).Count -gt 0

    return [PSCustomObject]@{
        compatible  = (-not $hasBlocking)
        environment = $envInfo
        inventory   = $inventory
        findings    = $findings
    }
}

Export-ModuleMember -Function Get-Environment, Get-Inventory, Test-Compatibility
