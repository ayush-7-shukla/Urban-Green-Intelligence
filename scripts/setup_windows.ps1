param(
    [string]$RuntimeZip
)

$ErrorActionPreference = 'Stop'
$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$RuntimePackageDir = Join-Path $ProjectRoot 'runtime_package'
if ([string]::IsNullOrWhiteSpace($RuntimeZip)) {
    $Packages = @(Get-ChildItem -LiteralPath $RuntimePackageDir -Filter 'ugi_runtime_artifacts_*.zip' -File -ErrorAction Stop)
    if ($Packages.Count -ne 1) { throw "Expected exactly one bundled runtime ZIP under $RuntimePackageDir; found $($Packages.Count)." }
    $RuntimeZipPath = $Packages[0].FullName
} elseif ([System.IO.Path]::IsPathRooted($RuntimeZip)) {
    $RuntimeZipPath = (Resolve-Path -LiteralPath $RuntimeZip).Path
} else {
    $RuntimeZipPath = (Resolve-Path -LiteralPath (Join-Path $ProjectRoot $RuntimeZip)).Path
}
$ManifestPath = Join-Path $ProjectRoot 'data\app\TRANSFER_ARTIFACT_MANIFEST.json'
$PackageManifestPath = Join-Path $RuntimePackageDir 'runtime_artifact_manifest.json'
$ChecksumPath = "$RuntimeZipPath.sha256"

if (-not (Test-Path (Join-Path $ProjectRoot 'requirements.lock'))) {
    throw "Run this script from inside the cloned Urban Green Intelligence project."
}
if (-not (Test-Path $RuntimeZipPath -PathType Leaf)) { throw "Runtime ZIP not found: $RuntimeZipPath" }
if (-not (Test-Path $ChecksumPath -PathType Leaf)) { throw "ZIP SHA-256 sidecar is missing: $ChecksumPath" }
if (-not (Test-Path $PackageManifestPath -PathType Leaf)) { throw "Bundled artifact manifest is missing: $PackageManifestPath" }

$ChecksumLine = (Get-Content -LiteralPath $ChecksumPath -Raw).Trim()
$ChecksumMatch = [regex]::Match($ChecksumLine, '^([0-9A-Fa-f]{64})\s+\*?(.+)$')
if (-not $ChecksumMatch.Success) { throw 'ZIP checksum sidecar has an invalid format.' }
if ($ChecksumMatch.Groups[2].Value.Trim() -ne (Split-Path -Leaf $RuntimeZipPath)) { throw 'ZIP checksum sidecar names a different archive.' }
$ExpectedZipHash = $ChecksumMatch.Groups[1].Value.ToLowerInvariant()
$ActualZipHash = (Get-FileHash -LiteralPath $RuntimeZipPath -Algorithm SHA256).Hash.ToLowerInvariant()
if ($ActualZipHash -ne $ExpectedZipHash) { throw 'Runtime ZIP SHA-256 does not match its sidecar; extraction was not started.' }

$Manifest = Get-Content -LiteralPath $PackageManifestPath -Raw | ConvertFrom-Json
if ($Manifest.artifact_count -ne @($Manifest.artifacts).Count) { throw 'Bundled artifact manifest count is inconsistent.' }

$PythonCommand = Get-Command py -ErrorAction SilentlyContinue
if ($PythonCommand) {
    $PythonArgs = @('-3.12')
    $PythonVersion = & $PythonCommand.Source @PythonArgs -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}')"
    $PythonForVenv = @($PythonCommand.Source, '-3.12')
} else {
    $PythonCommand = Get-Command python -ErrorAction SilentlyContinue
    if (-not $PythonCommand) { throw 'Install Python 3.12 and enable the Python launcher or add python.exe to PATH.' }
    $PythonVersion = & $PythonCommand.Source -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}')"
    $PythonForVenv = @($PythonCommand.Source)
}
if ($LASTEXITCODE -ne 0 -or $PythonVersion -notmatch '^3\.12\.') {
    throw "Python 3.12 is required for the saved models. Detected: $PythonVersion"
}

$NodeCommand = Get-Command node -ErrorAction SilentlyContinue
$NpmCommand = Get-Command npm -ErrorAction SilentlyContinue
if (-not $NodeCommand -or -not $NpmCommand) { throw 'Install Node.js 24.x (which includes npm), open a new PowerShell window, and rerun setup.' }
$NodeVersion = (& $NodeCommand.Source --version).Trim()
$NodeParsed = [version]($NodeVersion.TrimStart('v'))
$NodeSupported = ($NodeParsed.Major -ge 24) -or ($NodeParsed.Major -eq 22 -and $NodeParsed.Minor -ge 12) -or ($NodeParsed.Major -eq 20 -and $NodeParsed.Minor -ge 19)
if (-not $NodeSupported) { throw "Node.js 20.19+, 22.12+, or 24+ is required by the frontend lockfile. Detected: $NodeVersion" }

# Check archive member names before extracting, so unrelated paths cannot escape the project root.
Add-Type -AssemblyName System.IO.Compression.FileSystem
$Archive = [System.IO.Compression.ZipFile]::OpenRead($RuntimeZipPath)
try {
    $Entries = @($Archive.Entries | Where-Object { $_.Name })
    if (-not ($Entries.FullName -contains 'data/app/TRANSFER_ARTIFACT_MANIFEST.json')) {
        throw 'Runtime ZIP does not contain the expected transfer artifact manifest.'
    }
    $ExpectedPaths = @($Manifest.artifacts | ForEach-Object { [string]$_.path }) + 'data/app/TRANSFER_ARTIFACT_MANIFEST.json'
    if ($Entries.Count -ne $ExpectedPaths.Count) { throw 'ZIP entry count does not match the bundled artifact manifest.' }
    $ExpectedSet = [System.Collections.Generic.HashSet[string]]::new([System.StringComparer]::OrdinalIgnoreCase)
    foreach ($ExpectedPath in $ExpectedPaths) { [void]$ExpectedSet.Add($ExpectedPath.Replace('\', '/')) }
    foreach ($Entry in $Entries) {
        $Path = $Entry.FullName.Replace('\', '/')
        if ($Path.StartsWith('/') -or $Path -match '(^|/)\.\.(?:/|$)' -or $Path -match '(^|/)(UGI_Test|test_partition)(/|$)') {
            throw "Unsafe or reserved test-data path in runtime ZIP: $Path"
        }
        if (-not $ExpectedSet.Contains($Path)) { throw "Unlisted path in runtime ZIP: $Path" }
    }
} finally { $Archive.Dispose() }

Expand-Archive -LiteralPath $RuntimeZipPath -DestinationPath $ProjectRoot -Force
if (-not (Test-Path $ManifestPath -PathType Leaf)) { throw "Missing extracted manifest: $ManifestPath" }
$EmbeddedManifest = Get-Content -LiteralPath $ManifestPath -Raw | ConvertFrom-Json
$EmbeddedCanonical = ConvertTo-Json -InputObject $EmbeddedManifest -Depth 100 -Compress
$BundledCanonical = ConvertTo-Json -InputObject $Manifest -Depth 100 -Compress
if ($EmbeddedCanonical -cne $BundledCanonical) { throw 'Embedded artifact manifest differs from runtime_package manifest.' }
foreach ($Artifact in $Manifest.artifacts) {
    $RelativePath = [string]$Artifact.path
    if ($RelativePath -match '(^|[\\/])(UGI_Test|test_partition)([\\/]|$)' -or $RelativePath -match '^data[\\/]final[\\/]') {
        throw "Reserved test artifact listed in manifest: $RelativePath"
    }
    $FullPath = Join-Path $ProjectRoot $RelativePath
    if (-not (Test-Path -LiteralPath $FullPath -PathType Leaf)) { throw "Missing runtime artifact: $RelativePath" }
    $ActualHash = (Get-FileHash -LiteralPath $FullPath -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($ActualHash -ne ([string]$Artifact.sha256).ToLowerInvariant()) { throw "SHA-256 mismatch: $RelativePath" }
}
Write-Host "Verified $($Manifest.artifacts.Count) runtime files from $($Manifest.package_id)."

$VenvPython = Join-Path $ProjectRoot '.venv\Scripts\python.exe'
if (-not (Test-Path $VenvPython)) {
    if ($PythonForVenv.Count -eq 2) { & $PythonForVenv[0] $PythonForVenv[1] -m venv (Join-Path $ProjectRoot '.venv') }
    else { & $PythonForVenv[0] -m venv (Join-Path $ProjectRoot '.venv') }
    if ($LASTEXITCODE -ne 0) { throw 'Could not create the Python virtual environment.' }
}
& $VenvPython -m pip install -r (Join-Path $ProjectRoot 'requirements.lock')
if ($LASTEXITCODE -ne 0) { throw 'Python dependency installation failed.' }
Push-Location (Join-Path $ProjectRoot 'frontend')
try {
    & $NpmCommand.Source ci
    if ($LASTEXITCODE -ne 0) { throw 'npm ci failed.' }
} finally { Pop-Location }

Write-Host ''
Write-Host 'Setup complete. Start the app with: .\scripts\start_app.ps1'
