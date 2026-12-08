$source = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$tempRoot = Join-Path ([System.IO.Path]::GetTempPath()) ("industry-bottleneck-install-" + [guid]::NewGuid())
$target = Join-Path $tempRoot 'industry-bottleneck-audit'

try {
    $userNote = Join-Path $target 'references\user-custom-note.md'
    New-Item -ItemType Directory -Force -Path (Split-Path $userNote) | Out-Null
    Set-Content -LiteralPath $userNote -Value 'user note' -Encoding UTF8

    & (Join-Path $PSScriptRoot 'install_skill.ps1') -Source $source -Target $target | Out-Null

    if (-not (Test-Path -LiteralPath $userNote -PathType Leaf)) {
        throw 'First install removed pre-existing user file when no manifest existed.'
    }

    $staleFile = Join-Path $target 'references\obsolete-manifested.md'
    Set-Content -LiteralPath $staleFile -Value 'old release file' -Encoding UTF8
    $manifestPath = Join-Path $target '.install-manifest.json'
    $manifest = Get-Content -LiteralPath $manifestPath -Raw -Encoding UTF8 | ConvertFrom-Json
    $manifest.files = @($manifest.files) + 'references/obsolete-manifested.md'
    [System.IO.File]::WriteAllText($manifestPath, ($manifest | ConvertTo-Json -Depth 3), [System.Text.UTF8Encoding]::new($false))

    & (Join-Path $PSScriptRoot 'install_skill.ps1') -Source $source -Target $target | Out-Null

    if (-not (Test-Path -LiteralPath (Join-Path $target 'SKILL.md') -PathType Leaf)) {
        throw 'Installed SKILL.md is missing.'
    }
    if (Test-Path -LiteralPath (Join-Path $target 'industry-bottleneck-audit') -PathType Container) {
        throw 'Repeated installation created a nested skill directory.'
    }
    if (-not (Test-Path -LiteralPath $userNote -PathType Leaf)) {
        throw 'Upgrade removed a user-created file not listed in the install manifest.'
    }
    if (Test-Path -LiteralPath $staleFile -PathType Leaf) {
        throw 'Upgrade failed to remove an obsolete file recorded in the previous manifest.'
    }
    Write-Output 'Install test passed: idempotent, preserves user files, and cleans manifested stale files.'
}
finally {
    if (Test-Path -LiteralPath $tempRoot) {
        $resolvedTemp = [System.IO.Path]::GetFullPath($tempRoot)
        $systemTemp = [System.IO.Path]::GetFullPath([System.IO.Path]::GetTempPath())
        if ($resolvedTemp.StartsWith($systemTemp, [System.StringComparison]::OrdinalIgnoreCase)) {
            Remove-Item -LiteralPath $resolvedTemp -Recurse -Force
        }
    }
}
