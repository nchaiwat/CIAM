<#
.SYNOPSIS
    Window Asia Central IAM - Read-Only File Share Access Monitor Agent (v1.0)
    Target Server: wa-files (\\wa-files) | Max Depth: 2 Levels
    Security: STRICTLY READ-ONLY. Never modifies NTFS ACLs, SMB Shares, or AD Groups.

.EXAMPLE
    # Run manually with API key from CIAM (/file-shares -> Agent Config tab):
    .\Invoke-CiamFileShareSync.ps1 -CiamUrl "https://ciam.windowasia.com" -ApiKey "<YOUR_API_KEY>" -ServerName "wa-files" -RootPath "\\wa-files"

.EXAMPLE
    # Register Windows Task Scheduler (Daily at 03:30 AM before 04:00 AM CIAM sync):
    schtasks /create /tn "CIAM_FileShare_Monitor" /tr "powershell.exe -NoProfile -ExecutionPolicy Bypass -File C:\CIAMFileShareAgent\Invoke-CiamFileShareSync.ps1 -CiamUrl https://ciam.windowasia.com -ApiKey <YOUR_API_KEY>" /sc daily /st 03:30 /ru SYSTEM
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $false)][string]$CiamUrl = "https://ciam.windowasia.com",
    [Parameter(Mandatory = $true)][string]$ApiKey,
    [Parameter(Mandatory = $false)][string]$ServerName = "wa-files",
    [Parameter(Mandatory = $false)][string]$RootPath = "\\wa-files",
    [Parameter(Mandatory = $false)][string[]]$ExcludedFolders = @('$RECYCLE.BIN','System Volume Information','DfsrPrivate'),
    [Parameter(Mandatory = $false)][switch]$DryRun
)

$ErrorActionPreference = "Stop"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$sw = [System.Diagnostics.Stopwatch]::StartNew()

$hasAdModule = [bool](Get-Module -ListAvailable -Name ActiveDirectory)
$adPrincipalCtx = $null
$adMode = "Unavailable (No AD Module / Non-Domain)"
if ($hasAdModule) {
    Import-Module ActiveDirectory -ErrorAction SilentlyContinue
    $adMode = "ActiveDirectory Module"
} else {
    try {
        Add-Type -AssemblyName System.DirectoryServices.AccountManagement -ErrorAction Stop
        $adPrincipalCtx = New-Object System.DirectoryServices.AccountManagement.PrincipalContext([System.DirectoryServices.AccountManagement.ContextType]::Domain)
        $adMode = ".NET AccountManagement (Domain)"
    } catch {
        $adPrincipalCtx = $null
    }
}

$groupMemberCache = @{}
$adObjectCache = @{}
$sidPattern = '^S-1-\d+(-\d+)+$'

function Convert-RightsToLevel {
    param([string]$Rights, [string]$ControlType)
    if ($ControlType -eq "Deny") { return "DENY" }
    $r = $Rights.ToLower()
    if ($r -match "fullcontrol|full") { return "FULL_ACCESS" }
    if ($r -match "modify|write|delete|change|createdirectories|createfiles|appenddata") { return "MODIFY" }
    if ($r -match "readandexecute|readextendedattributes|read") { return "READ_ONLY" }
    if ($r -match "listdirectory|traverse") { return "LIST_ONLY" }
    return "READ_ONLY"
}

function Resolve-PrincipalInfo {
    param([string]$IdentityRef)
    if (-not $IdentityRef) { return $null }
    if ($adObjectCache.ContainsKey($IdentityRef)) { return $adObjectCache[$IdentityRef] }

    $info = [PSCustomObject]@{
        IsGroup = $false
        IsOrphan = $false
        IsSpecial = $false
        Name = $IdentityRef
        SamAccountName = $null
        Sid = $null
    }

    if ($IdentityRef -match $sidPattern) {
        $info.IsOrphan = $true
        $info.Sid = $IdentityRef
        $adObjectCache[$IdentityRef] = $info
        return $info
    }

    $clean = $IdentityRef
    if ($clean.Contains("\")) { $clean = $clean.Split("\")[-1] }

    if ($clean.ToLower() -in @("everyone", "authenticated users", "domain users", "users")) {
        $info.IsSpecial = $true
        $adObjectCache[$IdentityRef] = $info
        return $info
    }

    if (-not $clean.ToLower().StartsWith("nt authority") -and -not $clean.ToLower().StartsWith("nt service") -and $IdentityRef -notmatch "^BUILTIN\\") {
        if ($hasAdModule) {
            try {
                $cleanEsc = $clean.Replace("'", "''")
                $obj = Get-ADObject -Filter "sAMAccountName -eq '$cleanEsc' -or Name -eq '$cleanEsc'" -Properties objectClass,sAMAccountName,objectSID -ErrorAction SilentlyContinue | Select-Object -First 1
                if ($obj) {
                    $info.SamAccountName = $obj.sAMAccountName
                    $info.Sid = if ($obj.objectSID) { $obj.objectSID.Value } else { $null }
                    $info.IsGroup = ($obj.objectClass -eq "group")
                }
            } catch {}
        } elseif ($adPrincipalCtx) {
            try {
                $pr = [System.DirectoryServices.AccountManagement.Principal]::FindByIdentity($adPrincipalCtx, $clean)
                if ($pr) {
                    $info.SamAccountName = if ($pr.SamAccountName) { $pr.SamAccountName } else { $pr.Name }
                    $info.Sid = if ($pr.Sid) { $pr.Sid.Value } else { $null }
                    $info.IsGroup = ($pr -is [System.DirectoryServices.AccountManagement.GroupPrincipal])
                }
            } catch {}
        }
    }

    $adObjectCache[$IdentityRef] = $info
    return $info
}

function Get-ExpandedGroupUsers {
    param([string]$GroupName)
    if ($groupMemberCache.ContainsKey($GroupName)) { return $groupMemberCache[$GroupName] }
    $users = @()
    if ($hasAdModule) {
        try {
            $members = Get-ADGroupMember -Identity $GroupName -Recursive -ErrorAction SilentlyContinue | Where-Object { $_.objectClass -eq "user" }
            foreach ($m in $members) {
                $users += [PSCustomObject]@{
                    SamAccountName = $m.SamAccountName
                    Sid = if ($m.SID) { $m.SID.Value } else { $null }
                }
            }
        } catch {}
    } elseif ($adPrincipalCtx) {
        try {
            $grp = [System.DirectoryServices.AccountManagement.GroupPrincipal]::FindByIdentity($adPrincipalCtx, $GroupName)
            if ($grp) {
                foreach ($m in $grp.GetMembers($true)) {
                    if ($m -is [System.DirectoryServices.AccountManagement.UserPrincipal]) {
                        $users += [PSCustomObject]@{
                            SamAccountName = $m.SamAccountName
                            Sid = if ($m.Sid) { $m.Sid.Value } else { $null }
                        }
                    }
                }
            }
        } catch {}
    }
    $groupMemberCache[$GroupName] = $users
    return $users
}

function Get-ShareAccessMap {
    param([string]$ComputerName)
    $map = @{}
    try {
        $isLocal = ($ComputerName -ieq $env:COMPUTERNAME) -or ($ComputerName -ieq "localhost") -or ($ComputerName -eq ".")
        if ($isLocal) {
            $shares = Get-SmbShare -ErrorAction SilentlyContinue | Where-Object { -not $_.Special -and ($_.ShareType -eq "FileSystemDirectory" -or $_.ShareType -eq 0) -and $_.Name -notlike "*$" }
        } else {
            $shares = Get-SmbShare -CimSession $ComputerName -ErrorAction SilentlyContinue | Where-Object { -not $_.Special -and ($_.ShareType -eq "FileSystemDirectory" -or $_.ShareType -eq 0) -and $_.Name -notlike "*$" }
        }
        foreach ($s in $shares) {
            if ($isLocal) {
                $accList = Get-SmbShareAccess -Name $s.Name -ErrorAction SilentlyContinue
            } else {
                $accList = Get-SmbShareAccess -CimSession $ComputerName -Name $s.Name -ErrorAction SilentlyContinue
            }
            $perPrincipal = @{}
            foreach ($a in $accList) {
                $lvl = Convert-RightsToLevel -Rights ([string]$a.AccessRight) -ControlType ([string]$a.AccessControlType)
                $perPrincipal[$a.AccountName.ToLower()] = $lvl
            }
            $map[$s.Name] = [PSCustomObject]@{
                ShareName = $s.Name
                UncPath = "\\$ComputerName\$($s.Name)"
                PerPrincipal = $perPrincipal
            }
        }
    } catch {
        Write-Warning "Could not enumerate SMB Share Access on $ComputerName : $_"
    }
    return $map
}

function Get-FolderEntries {
    param(
        [string]$FolderPath,
        [hashtable]$SharePermMap
    )
    $entries = New-Object System.Collections.Generic.List[object]
    try {
        $acl = Get-Acl -LiteralPath $FolderPath -ErrorAction Stop
    } catch {
        Write-Warning "Skipping unreadable folder '$FolderPath': $_"
        return ,@()
    }

    foreach ($ace in $acl.Access) {
        $idRef = [string]$ace.IdentityReference
        if (-not $idRef) { continue }
        $lvl = Convert-RightsToLevel -Rights ([string]$ace.FileSystemRights) -ControlType ([string]$ace.AccessControlType)
        $rawRights = [string]$ace.FileSystemRights
        $ctlType = [string]$ace.AccessControlType
        $isInh = [bool]$ace.IsInherited

        $sharePerm = $null
        if ($SharePermMap -and $SharePermMap.ContainsKey($idRef.ToLower())) {
            $sharePerm = $SharePermMap[$idRef.ToLower()]
        } elseif ($SharePermMap -and $SharePermMap.ContainsKey("everyone")) {
            $sharePerm = $SharePermMap["everyone"]
        } elseif ($SharePermMap -and $SharePermMap.ContainsKey("authenticated users")) {
            $sharePerm = $SharePermMap["authenticated users"]
        }

        $pInfo = Resolve-PrincipalInfo -IdentityRef $idRef
        if (-not $pInfo) { continue }

        if ($pInfo.IsOrphan) {
            $entries.Add(@{
                username = $null
                principal_name = $idRef
                principal_sid = $pInfo.Sid
                principal_type = "ORPHAN_SID"
                access_level = $lvl
                raw_rights = $rawRights
                access_control_type = $ctlType
                access_source = "DIRECT"
                via_group = $null
                is_inherited = $isInh
                share_permission = $sharePerm
            })
        } elseif ($pInfo.IsSpecial) {
            $entries.Add(@{
                username = $null
                principal_name = $idRef
                principal_sid = $null
                principal_type = "SPECIAL_GROUP"
                access_level = $lvl
                raw_rights = $rawRights
                access_control_type = $ctlType
                access_source = "GROUP"
                via_group = $idRef
                is_inherited = $isInh
                share_permission = $sharePerm
            })
        } elseif ($pInfo.IsGroup) {
            $grpSam = if ($pInfo.SamAccountName) { $pInfo.SamAccountName } else { $idRef }
            $members = Get-ExpandedGroupUsers -GroupName $grpSam
            foreach ($u in $members) {
                $entries.Add(@{
                    username = $u.SamAccountName
                    principal_name = $u.SamAccountName
                    principal_sid = $u.Sid
                    principal_type = "USER"
                    access_level = $lvl
                    raw_rights = $rawRights
                    access_control_type = $ctlType
                    access_source = "GROUP"
                    via_group = $idRef
                    is_inherited = $isInh
                    share_permission = $sharePerm
                })
            }
        } else {
            $sam = if ($pInfo.SamAccountName) { $pInfo.SamAccountName } else { $idRef }
            $entries.Add(@{
                username = $sam
                principal_name = $idRef
                principal_sid = $pInfo.Sid
                principal_type = "USER"
                access_level = $lvl
                raw_rights = $rawRights
                access_control_type = $ctlType
                access_source = "DIRECT"
                via_group = $null
                is_inherited = $isInh
                share_permission = $sharePerm
            })
        }
    }
    return ,$entries.ToArray()
}

# --- Enumerate Level 1 and Level 2 directories ---
$shareCatalog = Get-ShareAccessMap -ComputerName $ServerName
$scanRoots = @()
$trimmedRoot = $RootPath.TrimEnd("\")
if ($trimmedRoot -eq "\\$ServerName") {
    # Bare \wa-files: enumerate non-hidden SMB shares as Level 1 roots
    if ($shareCatalog.Count -gt 0) {
        foreach ($item in $shareCatalog.Values) {
            $scanRoots += [PSCustomObject]@{ ShareName = $item.ShareName; Path = $item.UncPath; SharePermMap = $item.PerPrincipal }
        }
    } else {
        throw "No SMB shares discovered on $trimmedRoot. Specify -RootPath \\$ServerName\<ShareName> explicitly."
    }
} else {
    $parts = $trimmedRoot.TrimStart("\").Split("\")
    $sName = if ($parts.Length -ge 2) { $parts[1] } else { "" }
    $spMap = if ($shareCatalog.ContainsKey($sName)) { $shareCatalog[$sName].PerPrincipal } else { $null }
    # Treat each direct subfolder under RootPath as Level 1
    $l1Dirs = Get-ChildItem -LiteralPath $trimmedRoot -Directory -ErrorAction Stop | Where-Object { $_.Name -notin $ExcludedFolders }
    foreach ($d1 in $l1Dirs) {
        $scanRoots += [PSCustomObject]@{ ShareName = $sName; Path = $d1.FullName; SharePermMap = $spMap }
    }
}

$foldersPayload = New-Object System.Collections.Generic.List[object]
foreach ($root in $scanRoots) {
    $l1Path = $root.Path.TrimEnd("\")
    $l1Name = if ($root.ShareName -and ($l1Path -ieq "\\$ServerName\$($root.ShareName)")) {
        $root.ShareName
    } else {
        ($l1Path.TrimEnd("\").Split("\") | Where-Object { $_ })[-1]
    }
    if (-not $l1Name -or ($l1Name -in $ExcludedFolders)) { continue }

    $l1Entries = Get-FolderEntries -FolderPath $l1Path -SharePermMap $root.SharePermMap
    $foldersPayload.Add(@{
        share_name = $root.ShareName
        root_folder_name = $l1Name
        folder_name = $l1Name
        folder_path = $l1Path
        parent_path = $null
        depth = 1
        entries = if ($l1Entries) { [object[]]$l1Entries } else { @() }
    })

    $l2Dirs = Get-ChildItem -LiteralPath $l1Path -Directory -ErrorAction SilentlyContinue | Where-Object { $_.Name -notin $ExcludedFolders }
    foreach ($d2 in $l2Dirs) {
        $l2Entries = Get-FolderEntries -FolderPath $d2.FullName -SharePermMap $root.SharePermMap
        $foldersPayload.Add(@{
            share_name = $root.ShareName
            root_folder_name = $l1Name
            folder_name = $d2.Name
            folder_path = $d2.FullName.TrimEnd("\")
            parent_path = $l1Path
            depth = 2
            entries = if ($l2Entries) { [object[]]$l2Entries } else { @() }
        })
    }
}

$sw.Stop()
$bodyObj = @{
    server_name = $ServerName
    root_path = $RootPath
    agent_host = $env:COMPUTERNAME
    scan_duration_ms = [int]$sw.ElapsedMilliseconds
    allow_empty_wipe = $false
    folders = [object[]]$foldersPayload.ToArray()
}
$jsonBody = $bodyObj | ConvertTo-Json -Depth 10 -Compress

if ($DryRun) {
    $totalEntries = 0
    $l1Names = @()
    foreach ($f in $foldersPayload) {
        $totalEntries += $f.entries.Count
        if ($f.depth -eq 1) { $l1Names += $f.root_folder_name }
    }
    Write-Host "DRY RUN: Scanned $($foldersPayload.Count) folders ($totalEntries permission entries) in $($sw.ElapsedMilliseconds) ms." -ForegroundColor Cyan
    Write-Host "AD Group Expansion Mode: $adMode" -ForegroundColor Cyan
    if ($l1Names.Count -gt 0) {
        Write-Host "Level 1 Roots ($($l1Names.Count)): $($l1Names -join ', ')" -ForegroundColor Cyan
    }
    return
}

$endpoint = "$($CiamUrl.TrimEnd('/'))/api/v1/file-shares/agent/sync"
$headers = @{
    "Content-Type" = "application/json; charset=utf-8"
    "X-FileShare-API-Key" = $ApiKey
}
$utf8Bytes = [System.Text.Encoding]::UTF8.GetBytes($jsonBody)
$response = Invoke-RestMethod -Uri $endpoint -Method Post -Headers $headers -Body $utf8Bytes -TimeoutSec 120
Write-Host "[OK] $($response.message) (Run: $($response.run_code))" -ForegroundColor Green
