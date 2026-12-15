$source = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$tempRoot = Join-Path ([System.IO.Path]::GetTempPath()) ("industry-bottleneck-install-" + [guid]::NewGuid())
$target = Join-Path $tempRoot 'industry-bottleneck-audit'
$fixture = Join-Path $tempRoot 'source'

try {
    New-Item -ItemType Directory -Force -Path $fixture | Out-Null
    Copy-Item -LiteralPath (Join-Path $source 'SKILL.md') -Destination $fixture
    $generated = Join-Path $fixture 'output\local-only.html'
    New-Item -ItemType Directory -Force -Path (Split-Path $generated) | Out-Null
    Set-Content -LiteralPath $generated -Value 'source preview' -Encoding UTF8
    $userNote = Join-Path $target 'references\user-custom-note.md'
    New-Item -ItemType Directory -Force -Path (Split-Path $userNote) | Out-Null
    Set-Content -LiteralPath $userNote -Value 'user note' -Encoding UTF8

    & (Join-Path $PSScriptRoot 'install_skill.ps1') -Source $fixture -Target $target | Out-Null

    if (-not (Test-Path -LiteralPath $userNote -PathType Leaf)) {
        throw 'First install removed pre-existing user file when no manifest existed.'
    }

    $staleFile = Join-Path $target 'references\obsolete-manifested.md'
    Set-Content -LiteralPath $staleFile -Value 'old release file' -Encoding UTF8
    $manifestPath = Join-Path $target '.install-manifest.json'
    $manifest = Get-Content -LiteralPath $manifestPath -Raw -Encoding UTF8 | ConvertFrom-Json
    $savedPreview = Join-Path $target 'output\audit-preview.html'
    New-Item -ItemType Directory -Force -Path (Split-Path $savedPreview) | Out-Null
    Set-Content -LiteralPath $savedPreview -Value 'saved preview' -Encoding UTF8
    $manifest.files = @($manifest.files) + 'references/obsolete-manifested.md' + 'output/audit-preview.html'
    [System.IO.File]::WriteAllText($manifestPath, ($manifest | ConvertTo-Json -Depth 3), [System.Text.UTF8Encoding]::new($false))

    & (Join-Path $PSScriptRoot 'install_skill.ps1') -Source $fixture -Target $target | Out-Null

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
    $newManifest = Get-Content -LiteralPath $manifestPath -Raw -Encoding UTF8 | ConvertFrom-Json
    if ((Test-Path -LiteralPath (Join-Path $target 'output\local-only.html')) -or
        ($newManifest.files -like 'output/*') -or
        ((Get-Content -LiteralPath $savedPreview -Raw -Encoding UTF8).Trim() -ne 'saved preview')) {
        throw 'Installation copied, registered, or removed a generated preview.'
    }
    Write-Output 'Install test passed: idempotent, preserves user files and reports, and cleans manifested stale release files.'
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
