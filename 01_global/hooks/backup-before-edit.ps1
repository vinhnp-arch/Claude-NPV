# Runs BEFORE Claude edits or overwrites a file (PreToolUse hook on Edit|Write|NotebookEdit).
# Copies the current file into a "_backup" folder next to it, with a timestamp:
#   E:\AI\notes\plan.md  ->  E:\AI\notes\_backup\plan_20261013-143005.md
# - New files (that don't exist yet) need no backup.
# - Files already inside a _backup folder are never touched.
# - If the backup FAILS, the edit is BLOCKED (exit 2) so there is never an edit without a backup.

$ErrorActionPreference = 'Stop'
try {
    $payload = [Console]::In.ReadToEnd() | ConvertFrom-Json
    $path = $payload.tool_input.file_path
    if (-not $path) { $path = $payload.tool_input.notebook_path }
    if (-not $path) { exit 0 }                       # nothing to back up
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { exit 0 }   # new file

    $file = Get-Item -LiteralPath $path
    if ($file.DirectoryName -match '[\\/]_backup([\\/]|$)') {
        [Console]::Error.WriteLine("Blocked: files inside _backup are protected and must not be edited.")
        exit 2
    }

    $backupDir = Join-Path $file.DirectoryName '_backup'
    if (-not (Test-Path -LiteralPath $backupDir)) {
        New-Item -ItemType Directory -Path $backupDir | Out-Null
    }

    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
    $dest  = Join-Path $backupDir ("{0}_{1}{2}" -f $file.BaseName, $stamp, $file.Extension)
    $n = 1
    while (Test-Path -LiteralPath $dest) {           # never overwrite an existing backup
        $dest = Join-Path $backupDir ("{0}_{1}_{2}{3}" -f $file.BaseName, $stamp, $n, $file.Extension)
        $n++
    }
    Copy-Item -LiteralPath $file.FullName -Destination $dest
    exit 0
}
catch {
    [Console]::Error.WriteLine("Backup failed, edit blocked: $($_.Exception.Message)")
    exit 2
}
