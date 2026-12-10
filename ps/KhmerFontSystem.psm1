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

function Assert-SafeHkcuKey {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)]
        [string]$RegistryKey
    )

    if (-not $RegistryKey.StartsWith('HKCU:', [System.StringComparison]::OrdinalIgnoreCase)) {
        throw "HKLM_FORBIDDEN: Registry writes are restricted to HKCU; refused '$RegistryKey'"
    }
}

function Assert-SafeUserFontPath {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)]
        [string]$CandidatePath,

        [Parameter(Mandatory = $true)]
        [string]$UserFontDir
    )

    if (-not $UserFontDir) {
        throw 'USER_FONT_DIR_MISSING: Per-user font directory is not configured'
    }

    $resolvedTarget = [System.IO.Path]::GetFullPath($CandidatePath)
    $resolvedUserDir = [System.IO.Path]::GetFullPath($UserFontDir).TrimEnd('\') + '\'

    if ($env:WINDIR) {
        $winFonts = [System.IO.Path]::GetFullPath((Join-Path -Path $env:WINDIR -ChildPath 'Fonts')).TrimEnd('\') + '\'
        if ($resolvedTarget.StartsWith($winFonts, [System.StringComparison]::OrdinalIgnoreCase) -or
            $resolvedTarget.TrimEnd('\').Equals($winFonts.TrimEnd('\'), [System.StringComparison]::OrdinalIgnoreCase)) {
            throw "SYSTEM_FONT_DIR_FORBIDDEN: Refused write target inside Windows Fonts directory: $resolvedTarget"
        }
    }

    if (-not $resolvedTarget.StartsWith($resolvedUserDir, [System.StringComparison]::OrdinalIgnoreCase)) {
        throw "TARGET_OUTSIDE_USER_DIR: Target path '$resolvedTarget' is outside per-user font directory '$resolvedUserDir'"
    }

    return $resolvedTarget
}

function Test-IsElevated {
    [CmdletBinding()]
    param()

    try {
        $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
        $principal = New-Object Security.Principal.WindowsPrincipal($identity)
        return $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    } catch {
        return $false
    }
}

function Assert-SafeHklmKey {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)]
        [string]$RegistryKey
    )

    $normalized = $RegistryKey.Trim().TrimEnd('\')
    if ($normalized -notmatch '^HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Fonts$') {
        throw "REGISTRY_KEY_FORBIDDEN: Machine-scope operation only permits HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts, got '$RegistryKey'"
    }
}

function Assert-SafeMachineFontPath {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)]
        [string]$CandidatePath,

        [Parameter(Mandatory = $true)]
        [string]$MachineFontDir
    )

    if (-not $MachineFontDir) {
        throw 'MACHINE_FONT_DIR_MISSING: Machine font directory is not configured'
    }

    $resolvedTarget = [System.IO.Path]::GetFullPath($CandidatePath)
    $resolvedMachineDir = [System.IO.Path]::GetFullPath($MachineFontDir).TrimEnd('\') + '\'
    if (-not $resolvedTarget.StartsWith($resolvedMachineDir, [System.StringComparison]::OrdinalIgnoreCase)) {
        throw "TARGET_OUTSIDE_MACHINE_DIR: Target path '$resolvedTarget' is outside machine font directory '$resolvedMachineDir'"
    }

    return $resolvedTarget
}

function Assert-NotProtectedSystemFont {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)]
        [string]$FamilyName,

        [Parameter(Mandatory = $true)]
        [string]$FileName
    )

    $protectedFamilies = @(
        'leelawadee ui', 'leelawadee', 'khmer ui', 'daunpenh', 'moolboran',
        'segoe ui', 'segoe ui variable', 'arial', 'tahoma', 'times new roman',
        'calibri', 'cambria', 'consolas', 'courier new', 'verdana', 'marlett'
    )
    $protectedFileStems = @(
        'leelawui', 'leela', 'khmerui', 'daunpenh', 'moolbor',
        'segoeui', 'arial', 'tahoma', 'times', 'calibri', 'marlett'
    )

    $cleanFam = ($FamilyName -replace '\s*\((TrueType|OpenType|All Res)\)\s*$', '').Trim().ToLowerInvariant()
    foreach ($pf in $protectedFamilies) {
        if ($cleanFam -eq $pf -or $cleanFam.StartsWith("$pf ")) {
            throw "SYSTEM_FONT_PROTECTED: Refusing to install or remove protected Windows system font family '$FamilyName'"
        }
    }

    $stem = [System.IO.Path]::GetFileNameWithoutExtension($FileName).ToLowerInvariant()
    foreach ($ps in $protectedFileStems) {
        if ($stem -eq $ps -or $stem.StartsWith($ps)) {
            throw "SYSTEM_FONT_PROTECTED: Refusing to install or remove protected Windows system font file '$FileName'"
        }
    }
}

function Get-FileSha256Hex {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)]
        [string]$Path
    )

    $sha = [System.Security.Cryptography.SHA256]::Create()
    $stream = [System.IO.File]::OpenRead($Path)
    try {
        $hashBytes = $sha.ComputeHash($stream)
        return ([System.BitConverter]::ToString($hashBytes) -replace '-', '').ToLowerInvariant()
    } finally {
        $stream.Dispose()
        $sha.Dispose()
    }
}

function Ensure-NativeFontApi {
    [CmdletBinding()]
    param()

    if (-not ('KhmerFontsNativeFontApi' -as [type])) {
        Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;

public static class KhmerFontsNativeFontApi {
    [DllImport("gdi32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    public static extern int AddFontResourceExW(string name, uint fl, IntPtr res);

    [DllImport("gdi32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    public static extern bool RemoveFontResourceExW(string name, uint fl, IntPtr res);

    [DllImport("user32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    public static extern IntPtr SendMessageTimeoutW(
        IntPtr hWnd, uint Msg, UIntPtr wParam, IntPtr lParam,
        uint fuFlags, uint uTimeout, out UIntPtr lpdwResult);
}
'@
    }
}

function Notify-FontChange {
    [CmdletBinding()]
    param()

    Ensure-NativeFontApi
    $hwndBroadcast = [IntPtr]0xffff
    $wmFontChange = [uint32]0x001D
    $smtoAbortIfHung = [uint32]0x0002
    [UIntPtr]$result = [UIntPtr]::Zero
    [void][KhmerFontsNativeFontApi]::SendMessageTimeoutW(
        $hwndBroadcast,
        $wmFontChange,
        [UIntPtr]::Zero,
        [IntPtr]::Zero,
        $smtoAbortIfHung,
        2000,
        [ref]$result
    )
}

function Install-Font {
    [CmdletBinding(SupportsShouldProcess = $true, ConfirmImpact = 'High')]
    param(
        [Parameter(Mandatory = $true)]
        [string]$SourceFile,

        [Parameter(Mandatory = $true)]
        [string]$TargetFileName,

        [Parameter(Mandatory = $true)]
        [string]$RegistryValueName,

        [Parameter(Mandatory = $true)]
        [string]$FamilyName,

        [string]$ExpectedSha256 = '',
        [ValidateSet('user', 'machine')]
        [string]$Scope = 'user',
        [string]$UserFontDir = $(if ($env:LOCALAPPDATA) { Join-Path -Path $env:LOCALAPPDATA -ChildPath 'Microsoft\Windows\Fonts' } else { '' }),
        [string]$MachineFontDir = $(if ($env:WINDIR) { Join-Path -Path $env:WINDIR -ChildPath 'Fonts' } else { '' }),
        [string]$HkcuFontsKey = 'HKCU:\Software\Microsoft\Windows NT\CurrentVersion\Fonts',
        [string]$HklmFontsKey = 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts',
        [switch]$SkipSessionLoad,
        [ValidateSet('', 'copy', 'registry')]
        [string]$SimulateFailureAfter = ''
    )

    if ($Scope -eq 'machine') {
        if (-not (Test-IsElevated)) {
            throw 'ELEVATION_REQUIRED: All-users (--scope machine) installation requires an elevated Administrator session'
        }
        Assert-SafeHklmKey -RegistryKey $HklmFontsKey
        Assert-NotProtectedSystemFont -FamilyName $FamilyName -FileName $TargetFileName
    } else {
        Assert-SafeHkcuKey -RegistryKey $HkcuFontsKey
    }

    if (-not (Test-Path -LiteralPath $SourceFile -PathType Leaf)) {
        throw "SOURCE_NOT_FOUND: Source font file not found: $SourceFile"
    }
    $ext = [System.IO.Path]::GetExtension($SourceFile).ToLowerInvariant()
    if ($ext -notin @('.ttf', '.otf')) {
        throw "UNSUPPORTED_FONT_FORMAT: Only .ttf and .otf files can be installed, got '$ext'"
    }

    $sourceSha = Get-FileSha256Hex -Path $SourceFile
    if ($ExpectedSha256 -and (-not $sourceSha.Equals($ExpectedSha256.ToLowerInvariant()))) {
        throw "SOURCE_HASH_MISMATCH: Source font SHA-256 '$sourceSha' does not match expected '$ExpectedSha256'"
    }

    # Refuse if family is registered machine-wide in HKLM
    $hklmRegs = @(Get-RegistryFontEntries -RegistryPath $HklmFontsKey -Scope 'machine' -DefaultFontDir (Join-Path -Path $env:WINDIR -ChildPath 'Fonts'))
    $needle = $FamilyName.Trim().ToLowerInvariant()
    foreach ($reg in $hklmRegs) {
        $regClean = ($reg.registryName -replace '\s*\((TrueType|OpenType|All Res)\)\s*$', '').Trim().ToLowerInvariant()
        if ($regClean -eq $needle) {
            throw "FAMILY_IN_HKLM: Family '$FamilyName' is registered in HKLM ($($reg.registryName)); refusing to shadow system font"
        }
    }

    if ($Scope -eq 'machine') {
        $effectiveDir = $MachineFontDir
        $effectiveKey = $HklmFontsKey
        $rawTargetPath = Join-Path -Path $MachineFontDir -ChildPath $TargetFileName
        $targetPath = Assert-SafeMachineFontPath -CandidatePath $rawTargetPath -MachineFontDir $MachineFontDir
        $winFontsDefault = if ($env:WINDIR) { [System.IO.Path]::GetFullPath((Join-Path -Path $env:WINDIR -ChildPath 'Fonts')).TrimEnd('\') } else { '' }
        $effDirFull = [System.IO.Path]::GetFullPath($effectiveDir).TrimEnd('\')
        $regValueData = if ($winFontsDefault -and $effDirFull.Equals($winFontsDefault, [System.StringComparison]::OrdinalIgnoreCase)) { $TargetFileName } else { $targetPath }
        $scopeLabel = 'all-users'
    } else {
        $effectiveDir = $UserFontDir
        $effectiveKey = $HkcuFontsKey
        $rawTargetPath = Join-Path -Path $UserFontDir -ChildPath $TargetFileName
        $targetPath = Assert-SafeUserFontPath -CandidatePath $rawTargetPath -UserFontDir $UserFontDir
        $regValueData = $targetPath
        $scopeLabel = 'per-user'
    }

    if (Test-Path -LiteralPath $targetPath) {
        throw "TARGET_FILE_EXISTS: Refusing to overwrite existing font file '$targetPath'"
    }

    if (Test-Path -LiteralPath $effectiveKey) {
        $existingKey = Get-ItemProperty -LiteralPath $effectiveKey -ErrorAction SilentlyContinue
        if ($null -ne $existingKey -and $null -ne $existingKey.PSObject.Properties[$RegistryValueName]) {
            throw "REGISTRY_VALUE_EXISTS: Registry value '$RegistryValueName' already exists in '$effectiveKey'"
        }
    }

    $plannedChanges = @(
        "copy:$SourceFile->$targetPath",
        "registry:$effectiveKey\$RegistryValueName=$regValueData"
    )
    if (-not $SkipSessionLoad) {
        $plannedChanges += "session_load:$targetPath"
    }

    if (-not $PSCmdlet.ShouldProcess($targetPath, "Install $scopeLabel font '$RegistryValueName'")) {
        return [PSCustomObject]@{
            status           = 'what_if'
            scope            = $Scope
            targetPath       = $targetPath
            sha256           = $sourceSha
            registryValue    = $RegistryValueName
            plannedChanges   = $plannedChanges
            completedChanges = @()
            rolledBack       = $false
            rollbackErrors   = @()
        }
    }

    $completed = @()
    $copiedFile = $false
    $createdReg = $false
    $loadedSession = $false

    try {
        if (-not (Test-Path -LiteralPath $effectiveDir -PathType Container)) {
            New-Item -ItemType Directory -Path $effectiveDir -Force | Out-Null
        }

        Copy-Item -LiteralPath $SourceFile -Destination $targetPath -ErrorAction Stop
        $copiedFile = $true
        $completed += "copied:$targetPath"

        $copiedSha = Get-FileSha256Hex -Path $targetPath
        if ($copiedSha -ne $sourceSha) {
            throw "COPY_VERIFICATION_FAILED: Copied font hash '$copiedSha' differs from source '$sourceSha'"
        }

        if ($SimulateFailureAfter -eq 'copy') {
            throw 'SIMULATED_FAILURE: Injected failure after file copy'
        }

        if (-not (Test-Path -LiteralPath $effectiveKey)) {
            New-Item -Path $effectiveKey -Force | Out-Null
        }
        New-ItemProperty -Path $effectiveKey -Name $RegistryValueName -Value $regValueData -PropertyType String -Force | Out-Null
        $createdReg = $true
        $completed += "registry:$RegistryValueName"

        if ($SimulateFailureAfter -eq 'registry') {
            throw 'SIMULATED_FAILURE: Injected failure after registry write'
        }

        if (-not $SkipSessionLoad) {
            Ensure-NativeFontApi
            $added = [KhmerFontsNativeFontApi]::AddFontResourceExW($targetPath, 0, [IntPtr]::Zero)
            if ($added -le 0) {
                throw "SESSION_LOAD_FAILED: AddFontResourceExW returned $added for '$targetPath'"
            }
            $loadedSession = $true
            Notify-FontChange
            $completed += "session_load:$targetPath"
        }

        return [PSCustomObject]@{
            status           = 'ok'
            scope            = $Scope
            targetPath       = $targetPath
            sha256           = $copiedSha
            registryValue    = $RegistryValueName
            plannedChanges   = $plannedChanges
            completedChanges = $completed
            rolledBack       = $false
            rollbackErrors   = @()
        }
    } catch {
        $errMsg = $_.Exception.Message
        $rollbackErrors = @()

        if ($loadedSession) {
            try {
                [void][KhmerFontsNativeFontApi]::RemoveFontResourceExW($targetPath, 0, [IntPtr]::Zero)
                Notify-FontChange
            } catch {
                $rollbackErrors += "unload_failed:$($_.Exception.Message)"
            }
        }
        if ($createdReg) {
            try {
                Remove-ItemProperty -LiteralPath $effectiveKey -Name $RegistryValueName -ErrorAction Stop
            } catch {
                $rollbackErrors += "registry_undo_failed:$($_.Exception.Message)"
            }
        }
        if ($copiedFile -and (Test-Path -LiteralPath $targetPath -PathType Leaf)) {
            try {
                Remove-Item -LiteralPath $targetPath -Force -ErrorAction Stop
            } catch {
                $rollbackErrors += "file_undo_failed:$($_.Exception.Message)"
            }
        }

        $rolledBackOk = ($rollbackErrors.Count -eq 0)
        throw [System.InvalidOperationException]::new(
            "INSTALL_FAILED (rolledBack=$rolledBackOk): $errMsg" +
            $(if ($rollbackErrors.Count -gt 0) { " | rollbackErrors: $($rollbackErrors -join '; ')" } else { '' })
        )
    }
}

function Remove-Font {
    [CmdletBinding(SupportsShouldProcess = $true, ConfirmImpact = 'High')]
    param(
        [Parameter(Mandatory = $true)]
        [string]$TargetFilePath,

        [Parameter(Mandatory = $true)]
        [string]$RegistryValueName,

        [Parameter(Mandatory = $true)]
        [string]$ExpectedSha256,

        [ValidateSet('user', 'machine')]
        [string]$Scope = 'user',
        [string]$UserFontDir = $(if ($env:LOCALAPPDATA) { Join-Path -Path $env:LOCALAPPDATA -ChildPath 'Microsoft\Windows\Fonts' } else { '' }),
        [string]$MachineFontDir = $(if ($env:WINDIR) { Join-Path -Path $env:WINDIR -ChildPath 'Fonts' } else { '' }),
        [string]$HkcuFontsKey = 'HKCU:\Software\Microsoft\Windows NT\CurrentVersion\Fonts',
        [string]$HklmFontsKey = 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts',
        [switch]$SkipSessionLoad
    )

    if ($Scope -eq 'machine') {
        if (-not (Test-IsElevated)) {
            throw 'ELEVATION_REQUIRED: All-users (--scope machine) removal requires an elevated Administrator session'
        }
        Assert-SafeHklmKey -RegistryKey $HklmFontsKey
        Assert-NotProtectedSystemFont -FamilyName $RegistryValueName -FileName ([System.IO.Path]::GetFileName($TargetFilePath))
        $targetPath = Assert-SafeMachineFontPath -CandidatePath $TargetFilePath -MachineFontDir $MachineFontDir
        $effectiveKey = $HklmFontsKey
        $effectiveDir = $MachineFontDir
        $scopeLabel = 'all-users'
    } else {
        Assert-SafeHkcuKey -RegistryKey $HkcuFontsKey
        $targetPath = Assert-SafeUserFontPath -CandidatePath $TargetFilePath -UserFontDir $UserFontDir
        $effectiveKey = $HkcuFontsKey
        $effectiveDir = $UserFontDir
        $scopeLabel = 'per-user'
    }

    if (-not (Test-Path -LiteralPath $targetPath -PathType Leaf)) {
        throw "FILE_NOT_FOUND: Target font file does not exist: $targetPath"
    }

    $actualSha = Get-FileSha256Hex -Path $targetPath
    if (-not $actualSha.Equals($ExpectedSha256.ToLowerInvariant())) {
        throw "HASH_MISMATCH: File '$targetPath' was modified outside the tool (expected '$ExpectedSha256', got '$actualSha'); refusing removal"
    }

    if (-not (Test-Path -LiteralPath $effectiveKey)) {
        throw "REGISTRY_KEY_NOT_FOUND: Registry key does not exist: $effectiveKey"
    }
    $regItem = Get-ItemProperty -LiteralPath $effectiveKey -ErrorAction Stop
    $regProp = $regItem.PSObject.Properties[$RegistryValueName]
    if ($null -eq $regProp) {
        throw "REGISTRY_VALUE_NOT_FOUND: Registry value '$RegistryValueName' not found in '$effectiveKey'"
    }
    $rawRegVal = [string]$regProp.Value
    $regResolved = if ([System.IO.Path]::IsPathRooted($rawRegVal)) {
        [System.IO.Path]::GetFullPath($rawRegVal)
    } else {
        [System.IO.Path]::GetFullPath((Join-Path -Path $effectiveDir -ChildPath $rawRegVal))
    }
    if (-not $regResolved.Equals($targetPath, [System.StringComparison]::OrdinalIgnoreCase)) {
        throw "REGISTRY_PATH_MISMATCH: Registry value '$RegistryValueName' points to '$regResolved', expected '$targetPath'"
    }

    $plannedChanges = @(
        "registry_delete:$effectiveKey\$RegistryValueName",
        "file_delete:$targetPath"
    )
    if (-not $SkipSessionLoad) {
        $plannedChanges = @("session_unload:$targetPath") + $plannedChanges
    }

    if (-not $PSCmdlet.ShouldProcess($targetPath, "Remove $scopeLabel font '$RegistryValueName'")) {
        return [PSCustomObject]@{
            status           = 'what_if'
            scope            = $Scope
            targetPath       = $targetPath
            registryValue    = $RegistryValueName
            plannedChanges   = $plannedChanges
            completedChanges = @()
        }
    }

    $completed = @()
    if (-not $SkipSessionLoad) {
        Ensure-NativeFontApi
        for ($attempt = 0; $attempt -lt 5; $attempt++) {
            $removed = [KhmerFontsNativeFontApi]::RemoveFontResourceExW($targetPath, 0, [IntPtr]::Zero)
            if (-not $removed) { break }
        }
        Notify-FontChange
        $completed += "session_unload:$targetPath"
    }

    Remove-ItemProperty -LiteralPath $effectiveKey -Name $RegistryValueName -ErrorAction Stop
    $completed += "registry_delete:$RegistryValueName"

    Remove-Item -LiteralPath $targetPath -Force -ErrorAction Stop
    $completed += "file_delete:$targetPath"

    if (Test-Path -LiteralPath $targetPath) {
        throw "REMOVE_INCOMPLETE: File still exists after removal: $targetPath"
    }

    return [PSCustomObject]@{
        status           = 'ok'
        targetPath       = $targetPath
        registryValue    = $RegistryValueName
        plannedChanges   = $plannedChanges
        completedChanges = $completed
    }
}

function New-Backup {
    [CmdletBinding(SupportsShouldProcess = $true, ConfirmImpact = 'Low')]
    param(
        [Parameter(Mandatory = $true)]
        [string]$BackupDir,

        [Parameter(Mandatory = $true)]
        [object[]]$Items
    )

    if (-not $BackupDir) {
        throw 'BACKUP_DIR_MISSING: BackupDir is required'
    }
    $resolvedBackupDir = [System.IO.Path]::GetFullPath($BackupDir)
    if ($env:WINDIR) {
        $winFonts = [System.IO.Path]::GetFullPath((Join-Path -Path $env:WINDIR -ChildPath 'Fonts')).TrimEnd('\') + '\'
        if ($resolvedBackupDir.StartsWith($winFonts, [System.StringComparison]::OrdinalIgnoreCase)) {
            throw "SYSTEM_FONT_DIR_FORBIDDEN: Cannot create backup inside Windows Fonts directory: $resolvedBackupDir"
        }
    }
    if (Test-Path -LiteralPath $resolvedBackupDir) {
        throw "BACKUP_ALREADY_EXISTS: Backup directory already exists: $resolvedBackupDir"
    }

    $planned = @()
    foreach ($item in $Items) {
        $fileName = [string]$item.backupFile
        if (-not $fileName -or $fileName.Contains('..') -or $fileName.Contains('\') -or $fileName.Contains('/')) {
            throw "PATH_TRAVERSAL_REJECTED: Invalid backup filename '$fileName'"
        }
        $src = [string]$item.sourceFile
        if (-not (Test-Path -LiteralPath $src -PathType Leaf)) {
            throw "SOURCE_NOT_FOUND: Source font file not found: $src"
        }
        $planned += "backup:$src->$(Join-Path -Path $resolvedBackupDir -ChildPath $fileName)"
    }

    if (-not $PSCmdlet.ShouldProcess($resolvedBackupDir, 'Create font backup')) {
        return [PSCustomObject]@{
            status           = 'what_if'
            backupDir        = $resolvedBackupDir
            plannedChanges   = $planned
            completedChanges = @()
        }
    }

    $parentDir = Split-Path -Path $resolvedBackupDir -Parent
    if ($parentDir -and -not (Test-Path -LiteralPath $parentDir -PathType Container)) {
        New-Item -ItemType Directory -Path $parentDir -Force | Out-Null
    }

    $stagingDir = "$resolvedBackupDir.tmp.$([System.Guid]::NewGuid().ToString('N').Substring(0, 8))"
    $completed = @()
    try {
        New-Item -ItemType Directory -Path $stagingDir -Force | Out-Null
        foreach ($item in $Items) {
            $src = [string]$item.sourceFile
            $fileName = [string]$item.backupFile
            $expectedSha = [string]$item.expectedSha256

            $srcSha = Get-FileSha256Hex -Path $src
            if ($expectedSha -and (-not $srcSha.Equals($expectedSha.ToLowerInvariant()))) {
                throw "SOURCE_HASH_MISMATCH: Source font SHA-256 '$srcSha' differs from expected '$expectedSha'"
            }

            $dest = Join-Path -Path $stagingDir -ChildPath $fileName
            Copy-Item -LiteralPath $src -Destination $dest -ErrorAction Stop
            $copiedSha = Get-FileSha256Hex -Path $dest
            if ($copiedSha -ne $srcSha) {
                throw "BACKUP_COPY_FAILED: Backup copy hash mismatch for '$fileName'"
            }
            $completed += "copied:$fileName"
        }

        Move-Item -LiteralPath $stagingDir -Destination $resolvedBackupDir -ErrorAction Stop
        return [PSCustomObject]@{
            status           = 'ok'
            backupDir        = $resolvedBackupDir
            plannedChanges   = $planned
            completedChanges = $completed
        }
    } catch {
        if (Test-Path -LiteralPath $stagingDir) {
            Remove-Item -LiteralPath $stagingDir -Recurse -Force -ErrorAction SilentlyContinue
        }
        throw
    }
}

function Restore-Backup {
    [CmdletBinding(SupportsShouldProcess = $true, ConfirmImpact = 'High')]
    param(
        [Parameter(Mandatory = $true)]
        [string]$BackupFile,

        [Parameter(Mandatory = $true)]
        [string]$TargetFileName,

        [Parameter(Mandatory = $true)]
        [string]$RegistryValueName,

        [Parameter(Mandatory = $true)]
        [string]$FamilyName,

        [Parameter(Mandatory = $true)]
        [string]$ExpectedSha256,

        [string]$UserFontDir = $(if ($env:LOCALAPPDATA) { Join-Path -Path $env:LOCALAPPDATA -ChildPath 'Microsoft\Windows\Fonts' } else { '' }),
        [string]$HkcuFontsKey = 'HKCU:\Software\Microsoft\Windows NT\CurrentVersion\Fonts',
        [string]$HklmFontsKey = 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts',
        [switch]$SkipSessionLoad,
        [ValidateSet('', 'copy', 'registry')]
        [string]$SimulateFailureAfter = ''
    )

    return Install-Font `
        -SourceFile $BackupFile `
        -TargetFileName $TargetFileName `
        -RegistryValueName $RegistryValueName `
        -FamilyName $FamilyName `
        -ExpectedSha256 $ExpectedSha256 `
        -UserFontDir $UserFontDir `
        -HkcuFontsKey $HkcuFontsKey `
        -HklmFontsKey $HklmFontsKey `
        -SkipSessionLoad:$SkipSessionLoad `
        -SimulateFailureAfter $SimulateFailureAfter `
        -Confirm:$false `
        -WhatIf:(-not $PSCmdlet.ShouldProcess($TargetFileName, "Restore per-user font '$RegistryValueName'"))
}

Export-ModuleMember -Function Get-Environment, Get-Inventory, Test-Compatibility, Install-Font, Remove-Font, New-Backup, Restore-Backup
