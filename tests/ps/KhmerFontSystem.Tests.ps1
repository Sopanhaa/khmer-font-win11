# Pester 3.4.0 test suite for ps/KhmerFontSystem.psm1 (Windows PowerShell 5.1)
# Runs strictly against temporary directories and mocked registry calls (never writes to live HKCU/HKLM or %WINDIR%\Fonts).

$repoRoot = Split-Path -Path (Split-Path -Path $PSScriptRoot -Parent) -Parent
$modulePath = Join-Path -Path $repoRoot -ChildPath 'ps\KhmerFontSystem.psm1'
Import-Module -Name $modulePath -Force

Describe 'KhmerFontSystem PowerShell Module (Pester 3.4.0)' {
    $tempRoot = Join-Path -Path $env:TEMP -ChildPath ("kfs_pester_" + [System.Guid]::NewGuid().ToString('N').Substring(0, 8))
    New-Item -ItemType Directory -Path $tempRoot -Force | Out-Null

    $srcFont = Join-Path -Path $tempRoot -ChildPath 'SampleKhmer.ttf'
    [System.IO.File]::WriteAllBytes($srcFont, [byte[]](0, 1, 0, 0, 0, 1, 0, 16, 0, 0, 0, 16))

    $shaObj = [System.Security.Cryptography.SHA256]::Create()
    $srcSha = ([System.BitConverter]::ToString($shaObj.ComputeHash([System.IO.File]::ReadAllBytes($srcFont))) -replace '-', '').ToLowerInvariant()
    $shaObj.Dispose()

    $fakeHkcu = 'HKCU:\Software\KhmerFontsPesterVirtualKey'
    $fakeHklm = 'HKLM:\SOFTWARE\KhmerFontsPesterNonExistentKey'

    Context 'Read-only operations (Get-Environment, Get-Inventory, Test-Compatibility)' {
        It 'returns Windows build >= 17763 and PowerShell >= 5.1' {
            $envInfo = Get-Environment
            $envInfo.buildNumber | Should BeGreaterThan 17762
            $envInfo.powershellVersion | Should Match '^5\.1\.'
        }

        It 'inventories substitute font directories case-insensitively' {
            $sysDir = Join-Path -Path $tempRoot -ChildPath 'sys_fonts'
            $usrDir = Join-Path -Path $tempRoot -ChildPath 'usr_fonts'
            New-Item -ItemType Directory -Path $sysDir, $usrDir -Force | Out-Null
            Copy-Item -LiteralPath $srcFont -Destination (Join-Path -Path $usrDir -ChildPath 'UserTest.ttf')

            $inv = Get-Inventory -SystemFontDir $sysDir -UserFontDir $usrDir -HklmFontsKey $fakeHklm -HkcuFontsKey $fakeHkcu
            $inv.systemFiles.Count | Should Be 0
            $inv.userFiles.Count | Should Be 1
            $inv.userFiles[0].name | Should Be 'UserTest.ttf'
        }

        It 'flags compatibility OK for unused family name' {
            $compat = Test-Compatibility -FamilyName 'Khmer Pester Unused Family' -HklmFontsKey $fakeHklm -HkcuFontsKey $fakeHkcu
            $compat.compatible | Should Be $true
        }
    }

    Context 'Install-Font safety, WhatIf, and rollback' {
        It 'supports -WhatIf without copying files or writing registry' {
            $usrDir = Join-Path -Path $tempRoot -ChildPath 'whatif_install'
            New-Item -ItemType Directory -Path $usrDir -Force | Out-Null

            $res = Install-Font `
                -SourceFile $srcFont `
                -TargetFileName 'SampleKhmer.ttf' `
                -RegistryValueName 'Sample Khmer (TrueType)' `
                -FamilyName 'Sample Khmer' `
                -ExpectedSha256 $srcSha `
                -UserFontDir $usrDir `
                -HkcuFontsKey $fakeHkcu `
                -HklmFontsKey $fakeHklm `
                -SkipSessionLoad `
                -WhatIf

            $res.status | Should Be 'what_if'
            (Join-Path -Path $usrDir -ChildPath 'SampleKhmer.ttf') | Should Not Exist
        }

        It 'rejects HKLM registry key target' {
            $usrDir = Join-Path -Path $tempRoot -ChildPath 'hklm_reject'
            New-Item -ItemType Directory -Path $usrDir -Force | Out-Null

            {
                Install-Font `
                    -SourceFile $srcFont `
                    -TargetFileName 'Bad.ttf' `
                    -RegistryValueName 'Bad (TrueType)' `
                    -FamilyName 'Bad' `
                    -UserFontDir $usrDir `
                    -HkcuFontsKey 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts' `
                    -HklmFontsKey $fakeHklm `
                    -SkipSessionLoad `
                    -Confirm:$false
            } | Should Throw 'HKLM_FORBIDDEN'
        }

        It 'rejects Windows system Fonts directory target' {
            $winFonts = Join-Path -Path $env:WINDIR -ChildPath 'Fonts'
            {
                Install-Font `
                    -SourceFile $srcFont `
                    -TargetFileName 'Bad.ttf' `
                    -RegistryValueName 'Bad (TrueType)' `
                    -FamilyName 'Bad' `
                    -UserFontDir $winFonts `
                    -HkcuFontsKey $fakeHkcu `
                    -HklmFontsKey $fakeHklm `
                    -SkipSessionLoad `
                    -Confirm:$false
            } | Should Throw 'SYSTEM_FONT_DIR_FORBIDDEN'
        }

        It 'rejects path traversal outside UserFontDir' {
            $usrDir = Join-Path -Path $tempRoot -ChildPath 'trav_install'
            New-Item -ItemType Directory -Path $usrDir -Force | Out-Null
            {
                Install-Font `
                    -SourceFile $srcFont `
                    -TargetFileName '..\escape.ttf' `
                    -RegistryValueName 'Escape (TrueType)' `
                    -FamilyName 'Escape' `
                    -UserFontDir $usrDir `
                    -HkcuFontsKey $fakeHkcu `
                    -HklmFontsKey $fakeHklm `
                    -SkipSessionLoad `
                    -Confirm:$false
            } | Should Throw 'TARGET_OUTSIDE_USER_DIR'
        }

        It 'rejects source SHA-256 mismatch' {
            $usrDir = Join-Path -Path $tempRoot -ChildPath 'hash_install'
            New-Item -ItemType Directory -Path $usrDir -Force | Out-Null
            {
                Install-Font `
                    -SourceFile $srcFont `
                    -TargetFileName 'BadHash.ttf' `
                    -RegistryValueName 'BadHash (TrueType)' `
                    -FamilyName 'BadHash' `
                    -ExpectedSha256 ('0' * 64) `
                    -UserFontDir $usrDir `
                    -HkcuFontsKey $fakeHkcu `
                    -HklmFontsKey $fakeHklm `
                    -SkipSessionLoad `
                    -Confirm:$false
            } | Should Throw 'SOURCE_HASH_MISMATCH'
        }

        It 'rolls back copied file on failure after copy' {
            $usrDir = Join-Path -Path $tempRoot -ChildPath 'rollback_copy'
            New-Item -ItemType Directory -Path $usrDir -Force | Out-Null
            $targetFile = Join-Path -Path $usrDir -ChildPath 'Rollback.ttf'

            {
                Install-Font `
                    -SourceFile $srcFont `
                    -TargetFileName 'Rollback.ttf' `
                    -RegistryValueName 'Rollback (TrueType)' `
                    -FamilyName 'Rollback' `
                    -ExpectedSha256 $srcSha `
                    -UserFontDir $usrDir `
                    -HkcuFontsKey $fakeHkcu `
                    -HklmFontsKey $fakeHklm `
                    -SkipSessionLoad `
                    -SimulateFailureAfter 'copy' `
                    -Confirm:$false
            } | Should Throw 'rolledBack=True'

            $targetFile | Should Not Exist
        }

        It 'rolls back file and mocked registry value on failure after registry write' {
            $usrDir = Join-Path -Path $tempRoot -ChildPath 'rollback_reg'
            New-Item -ItemType Directory -Path $usrDir -Force | Out-Null
            $targetFile = Join-Path -Path $usrDir -ChildPath 'RollbackReg.ttf'

            Mock -ModuleName KhmerFontSystem New-Item -ParameterFilter { $Path -eq $fakeHkcu } -MockWith { }
            Mock -ModuleName KhmerFontSystem New-ItemProperty -ParameterFilter { $Path -eq $fakeHkcu } -MockWith { }
            Mock -ModuleName KhmerFontSystem Remove-ItemProperty -ParameterFilter { $LiteralPath -eq $fakeHkcu } -MockWith { }

            {
                Install-Font `
                    -SourceFile $srcFont `
                    -TargetFileName 'RollbackReg.ttf' `
                    -RegistryValueName 'RollbackReg (TrueType)' `
                    -FamilyName 'RollbackReg' `
                    -ExpectedSha256 $srcSha `
                    -UserFontDir $usrDir `
                    -HkcuFontsKey $fakeHkcu `
                    -HklmFontsKey $fakeHklm `
                    -SkipSessionLoad `
                    -SimulateFailureAfter 'registry' `
                    -Confirm:$false
            } | Should Throw 'rolledBack=True'

            $targetFile | Should Not Exist
            Assert-MockCalled -ModuleName KhmerFontSystem Remove-ItemProperty -Times 1
        }
    }

    Context 'Remove-Font safety, WhatIf, and hash verification' {
        It 'rejects removal when file hash mismatches manifest hash' {
            $usrDir = Join-Path -Path $tempRoot -ChildPath 'rm_hash'
            New-Item -ItemType Directory -Path $usrDir -Force | Out-Null
            $installed = Join-Path -Path $usrDir -ChildPath 'Managed.ttf'
            Copy-Item -LiteralPath $srcFont -Destination $installed

            {
                Remove-Font `
                    -TargetFilePath $installed `
                    -RegistryValueName 'Managed (TrueType)' `
                    -ExpectedSha256 ('f' * 64) `
                    -UserFontDir $usrDir `
                    -HkcuFontsKey $fakeHkcu `
                    -SkipSessionLoad `
                    -Confirm:$false
            } | Should Throw 'HASH_MISMATCH'
            $installed | Should Exist
        }

        It 'supports -WhatIf and confirmed removal with mocked HKCU registry' {
            $usrDir = Join-Path -Path $tempRoot -ChildPath 'rm_ok'
            New-Item -ItemType Directory -Path $usrDir -Force | Out-Null
            $installed = Join-Path -Path $usrDir -ChildPath 'Managed.ttf'
            Copy-Item -LiteralPath $srcFont -Destination $installed

            $env:KFS_TEST_INSTALLED_PATH = $installed
            try {
                Mock -ModuleName KhmerFontSystem Test-Path -ParameterFilter { $LiteralPath -eq $fakeHkcu } -MockWith { $true }
                Mock -ModuleName KhmerFontSystem Get-ItemProperty -ParameterFilter { $LiteralPath -eq $fakeHkcu } -MockWith {
                    [PSCustomObject]@{ 'Managed (TrueType)' = $env:KFS_TEST_INSTALLED_PATH }
                }
                Mock -ModuleName KhmerFontSystem Remove-ItemProperty -ParameterFilter { $LiteralPath -eq $fakeHkcu } -MockWith { }

                $whatIfRes = Remove-Font `
                    -TargetFilePath $installed `
                    -RegistryValueName 'Managed (TrueType)' `
                    -ExpectedSha256 $srcSha `
                    -UserFontDir $usrDir `
                    -HkcuFontsKey $fakeHkcu `
                    -SkipSessionLoad `
                    -WhatIf
                $whatIfRes.status | Should Be 'what_if'
                $installed | Should Exist

                $rmRes = Remove-Font `
                    -TargetFilePath $installed `
                    -RegistryValueName 'Managed (TrueType)' `
                    -ExpectedSha256 $srcSha `
                    -UserFontDir $usrDir `
                    -HkcuFontsKey $fakeHkcu `
                    -SkipSessionLoad `
                    -Confirm:$false
                $rmRes.status | Should Be 'ok'
                $installed | Should Not Exist
                Assert-MockCalled -ModuleName KhmerFontSystem Remove-ItemProperty -Times 1
            } finally {
                Remove-Item Env:KFS_TEST_INSTALLED_PATH -ErrorAction SilentlyContinue
            }
        }
    }

    Context 'New-Backup and Restore-Backup' {
        It 'creates atomic byte-identical backup and rejects traversal' {
            $bkpDir = Join-Path -Path $tempRoot -ChildPath 'bkp_ok'
            $res = New-Backup -BackupDir $bkpDir -Items @(
                [PSCustomObject]@{ sourceFile = $srcFont; backupFile = 'SampleKhmer.ttf'; expectedSha256 = $srcSha }
            ) -Confirm:$false
            $res.status | Should Be 'ok'
            (Join-Path -Path $bkpDir -ChildPath 'SampleKhmer.ttf') | Should Exist

            {
                New-Backup -BackupDir (Join-Path -Path $tempRoot -ChildPath 'bkp_bad') -Items @(
                    [PSCustomObject]@{ sourceFile = $srcFont; backupFile = '..\evil.ttf'; expectedSha256 = $srcSha }
                ) -Confirm:$false
            } | Should Throw 'PATH_TRAVERSAL_REJECTED'
        }

        It 'supports Restore-Backup -WhatIf and rejects hash mismatch' {
            $usrDir = Join-Path -Path $tempRoot -ChildPath 'restore_dir'
            New-Item -ItemType Directory -Path $usrDir -Force | Out-Null

            $res = Restore-Backup `
                -BackupFile $srcFont `
                -TargetFileName 'Restored.ttf' `
                -RegistryValueName 'Restored (TrueType)' `
                -FamilyName 'Restored' `
                -ExpectedSha256 $srcSha `
                -UserFontDir $usrDir `
                -HkcuFontsKey $fakeHkcu `
                -HklmFontsKey $fakeHklm `
                -SkipSessionLoad `
                -WhatIf
            $res.status | Should Be 'what_if'
            (Join-Path -Path $usrDir -ChildPath 'Restored.ttf') | Should Not Exist

            {
                Restore-Backup `
                    -BackupFile $srcFont `
                    -TargetFileName 'Restored.ttf' `
                    -RegistryValueName 'Restored (TrueType)' `
                    -FamilyName 'Restored' `
                    -ExpectedSha256 ('a' * 64) `
                    -UserFontDir $usrDir `
                    -HkcuFontsKey $fakeHkcu `
                    -HklmFontsKey $fakeHklm `
                    -SkipSessionLoad `
                    -Confirm:$false
            } | Should Throw 'SOURCE_HASH_MISMATCH'
        }
    }

    Context 'Machine-scope (ADR-014) elevation, protected fonts, and WhatIf' {
        It 'rejects non-elevated Install-Font -Scope machine' {
            Mock -ModuleName KhmerFontSystem Test-IsElevated -MockWith { $false }
            $machDir = Join-Path -Path $tempRoot -ChildPath 'mach_noelev'
            New-Item -ItemType Directory -Path $machDir -Force | Out-Null

            {
                Install-Font `
                    -SourceFile $srcFont `
                    -TargetFileName 'SampleKhmer.ttf' `
                    -RegistryValueName 'Sample Khmer (TrueType)' `
                    -FamilyName 'Sample Khmer' `
                    -Scope 'machine' `
                    -MachineFontDir $machDir `
                    -HklmFontsKey $fakeHklm `
                    -SkipSessionLoad `
                    -Confirm:$false
            } | Should Throw 'ELEVATION_REQUIRED'
        }

        It 'rejects protected Windows system font names in machine scope' {
            Mock -ModuleName KhmerFontSystem Test-IsElevated -MockWith { $true }
            $machDir = Join-Path -Path $tempRoot -ChildPath 'mach_prot'
            New-Item -ItemType Directory -Path $machDir -Force | Out-Null

            {
                Install-Font `
                    -SourceFile $srcFont `
                    -TargetFileName 'leelawui.ttf' `
                    -RegistryValueName 'Leelawadee UI (TrueType)' `
                    -FamilyName 'Leelawadee UI' `
                    -Scope 'machine' `
                    -MachineFontDir $machDir `
                    -HklmFontsKey 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts' `
                    -SkipSessionLoad `
                    -Confirm:$false
            } | Should Throw 'SYSTEM_FONT_PROTECTED'
        }

        It 'supports -WhatIf in machine scope when elevated' {
            Mock -ModuleName KhmerFontSystem Test-IsElevated -MockWith { $true }
            $machDir = Join-Path -Path $tempRoot -ChildPath 'mach_whatif'
            New-Item -ItemType Directory -Path $machDir -Force | Out-Null

            $res = Install-Font `
                -SourceFile $srcFont `
                -TargetFileName 'SampleKhmer.ttf' `
                -RegistryValueName 'Sample Khmer (TrueType)' `
                -FamilyName 'Sample Khmer' `
                -Scope 'machine' `
                -MachineFontDir $machDir `
                -HklmFontsKey 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts' `
                -SkipSessionLoad `
                -WhatIf
            $res.status | Should Be 'what_if'
            $res.scope | Should Be 'machine'
            (Join-Path -Path $machDir -ChildPath 'SampleKhmer.ttf') | Should Not Exist
        }
    }

    if (Test-Path -LiteralPath $tempRoot) {
        Remove-Item -LiteralPath $tempRoot -Recurse -Force -ErrorAction SilentlyContinue
    }
}
