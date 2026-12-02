param(
    [Parameter(Mandatory = $true)]
    [ValidatePattern('^[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.(hr-link\.ru|myhrlink\.ru)$')]
    [string]$TenantHost
)
$ErrorActionPreference = 'Stop'
$version = '0.1.0'
$codexHome = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $env:USERPROFILE '.codex' }
$toolDir = Join-Path $codexHome "tools/hrlink-toolkit/$version"
$skillDir = Join-Path $codexHome 'skills/hrlink-toolkit'
if (Test-Path -LiteralPath $skillDir) {
    throw "Skill destination already exists: $skillDir. Back it up before reinstalling."
}
$serversJson = & codex mcp list --json
if ($LASTEXITCODE -ne 0) { throw 'Could not read existing MCP registrations.' }
$servers = $serversJson | ConvertFrom-Json
if ($servers | Where-Object name -eq 'hrlink') {
    throw 'An MCP server named hrlink is already registered. Check its configuration before reinstalling.'
}
& python -m venv $toolDir
if ($LASTEXITCODE -ne 0) { throw 'Could not create Python environment.' }
$venvPython = Join-Path $toolDir 'Scripts/python.exe'
& $venvPython -m pip install $PSScriptRoot
if ($LASTEXITCODE -ne 0) { throw 'Package installation failed.' }
$mcpExe = Join-Path $toolDir 'Scripts/hrlink-mcp.exe'
& codex mcp add hrlink -- $mcpExe --host $TenantHost
if ($LASTEXITCODE -ne 0) { throw 'Could not register the MCP server.' }
New-Item -ItemType Directory -Force -Path (Split-Path $skillDir) | Out-Null
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'skills/hrlink-toolkit') -Destination $skillDir -Recurse
Write-Output "CLI: $(Join-Path $toolDir 'Scripts/hrlink.exe')"
Write-Output "Skill: $skillDir"
