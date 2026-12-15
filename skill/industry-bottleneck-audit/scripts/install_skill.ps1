param(
    [string]$Source = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path,
    [string]$Target = (Join-Path $env:USERPROFILE '.codex\skills\industry-bottleneck-audit')
)

$ErrorActionPreference = 'Stop'
$manifestName = '.install-manifest.json'
$sourcePath = (Resolve-Path -LiteralPath $Source).Path.TrimEnd('\')
$targetPath = [System.IO.Path]::GetFullPath($Target).TrimEnd('\')
if ($sourcePath -eq $targetPath) {
    throw 'Source and target must be different directories.'
}

if (Test-Path -LiteralPath $targetPath -PathType Container) {
    $targetItem = Get-Item -LiteralPath $targetPath -Force
    if (($targetItem.Attributes -band [System.IO.FileAttributes]::ReparsePoint) -ne 0) {
        $linkTarget = @($targetItem.Target)[0]
        if ($linkTarget) {
            if (-not [System.IO.Path]::IsPathRooted($linkTarget)) {
                $linkTarget = Join-Path $targetItem.Parent.FullName $linkTarget
            }
            $resolvedLinkTarget = [System.IO.Path]::GetFullPath($linkTarget).TrimEnd('\')
            if ($resolvedLinkTarget -eq $sourcePath) {
                Write-Output "Skill target is already linked to the verified source at $sourcePath"
                return
            }
        }
    }
}

New-Item -ItemType Directory -Force -Path $targetPath | Out-Null

$manifestPath = Join-Path $targetPath $manifestName
$previousFiles = $null
if (Test-Path -LiteralPath $manifestPath -PathType Leaf) {
    try {
        $parsed = Get-Content -LiteralPath $manifestPath -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($parsed -and $parsed.files -is [System.Collections.IEnumerable]) {
            $previousFiles = [System.Collections.Generic.HashSet[string]]::new([System.StringComparer]::OrdinalIgnoreCase)
            foreach ($entry in $parsed.files) {
                if ($entry -is [string] -and -not [string]::IsNullOrWhiteSpace($entry)) {
                    $norm = $entry.Replace('\', '/').TrimStart('/')
                    if ($norm -and $norm -ne $manifestName -and $norm -notlike 'output/*' -and $norm -ne 'output' -and -not ($norm.Split('/') -contains '..') -and -not [System.IO.Path]::IsPathRooted($entry)) {
                        [void]$previousFiles.Add($norm)
                    }
                }
            }
        }
    } catch {
        $previousFiles = $null
    }
}

$prefix = $sourcePath + '\'
$sourceFiles = Get-ChildItem -LiteralPath $sourcePath -File -Recurse -Force |
    Where-Object {
        $relativePosix = $_.FullName.Substring($prefix.Length).Replace('\', '/')
        $relativePosix -notlike 'output/*' -and
        $relativePosix -ne 'output' -and
        $_.FullName -notlike '*\__pycache__\*' -and
        $_.Extension -ne '.pyc' -and
        $_.Extension -ne '.pyo' -and
        $relativePosix -ne $manifestName
    }

$currentRelSet = [System.Collections.Generic.HashSet[string]]::new([System.StringComparer]::OrdinalIgnoreCase)
foreach ($file in $sourceFiles) {
    $relative = $file.FullName.Substring($prefix.Length)
    $relPosix = $relative.Replace('\', '/')
    [void]$currentRelSet.Add($relPosix)
    $installed = Join-Path $targetPath $relative
    New-Item -ItemType Directory -Force -Path (Split-Path $installed) | Out-Null
    Copy-Item -LiteralPath $file.FullName -Destination $installed -Force
}

# Remove only files recorded in the previous install manifest that are no longer in the release.
# If no previous manifest exists, preserve all pre-existing files (including user notes).
if ($null -ne $previousFiles) {
    foreach ($oldRel in $previousFiles) {
        if (-not $currentRelSet.Contains($oldRel)) {
            $stalePath = Join-Path $targetPath ($oldRel.Replace('/', '\'))
            if (Test-Path -LiteralPath $stalePath -PathType Leaf) {
                Remove-Item -LiteralPath $stalePath -Force
                $dir = Split-Path -Path $stalePath -Parent
                while ($dir -and $dir.Length -gt $targetPath.Length -and $dir.StartsWith($targetPath + '\', [System.StringComparison]::OrdinalIgnoreCase)) {
                    if (-not (Get-ChildItem -LiteralPath $dir -Force)) {
                        Remove-Item -LiteralPath $dir -Force
                        $dir = Split-Path -Path $dir -Parent
                    } else {
                        break
                    }
                }
            }
        }
    }
}

$mismatches = foreach ($file in $sourceFiles) {
    $relative = $file.FullName.Substring($prefix.Length)
    $installed = Join-Path $targetPath $relative
    if (-not (Test-Path -LiteralPath $installed -PathType Leaf)) {
        "missing: $relative"
        continue
    }
    if ((Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash -ne
        (Get-FileHash -LiteralPath $installed -Algorithm SHA256).Hash) {
        "hash mismatch: $relative"
    }
}

if ($mismatches) {
    throw "Skill installation verification failed:`n$($mismatches -join "`n")"
}

$manifestObj = [ordered]@{
    manifest_version = 1
    skill            = 'industry-bottleneck-audit'
    files            = @($currentRelSet | Sort-Object)
}
$manifestJson = ($manifestObj | ConvertTo-Json -Depth 3) + "`n"
[System.IO.File]::WriteAllText($manifestPath, $manifestJson, [System.Text.UTF8Encoding]::new($false))

Write-Output "Installed and verified industry-bottleneck-audit at $targetPath"
