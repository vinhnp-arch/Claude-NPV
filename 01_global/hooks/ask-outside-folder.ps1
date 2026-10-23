# PreToolUse hook (Edit|Write|NotebookEdit): Claude may edit freely only inside its own folder.
# Any file outside it -> the user is asked to approve the edit first.
#   Free:  E:\AI\.claude\skills\architecture-cad\   (Claude's folder)
#          E:\AI\.claude\skills\parking-arrows\    (user approved 2026-10-14, added to this list 2026-10-15)
#          E:\AI\.claude\skills\column-paint\      (user 2026-10-20, added to this list 2026-10-21)
#          E:\AI\.claude\skills\revit-tools\       (user 2026-10-21)
#          E:\AI\.claude\skills\guong-cau-loi-placing\  (user 2026-10-21)
#          C:\Users\vinhn\.claude\CLAUDE.md         (this one file only; user 2026-10-15; backup first, rule 2)
#          Claude's temporary scratchpad (C:\Users\vinhn\AppData\Local\Temp\claude\)
#   Ask:   everything else

$ErrorActionPreference = 'Stop'
$free = @(
    'E:\AI\.claude\skills\architecture-cad\',
    'E:\AI\.claude\skills\parking-arrows\',
    'E:\AI\.claude\skills\column-paint\',
    'E:\AI\.claude\skills\revit-tools\',
    'E:\AI\.claude\skills\guong-cau-loi-placing\',
    "$env:LOCALAPPDATA\Temp\claude\"
)
$freeFiles = @(
    "$env:USERPROFILE\.claude\CLAUDE.md"
)
try {
    $payload = [Console]::In.ReadToEnd() | ConvertFrom-Json
    $path = $payload.tool_input.file_path
    if (-not $path) { $path = $payload.tool_input.notebook_path }
    if (-not $path) { exit 0 }
    $full = [IO.Path]::GetFullPath($path)
    foreach ($f in $free) {
        if ($full.StartsWith([IO.Path]::GetFullPath($f), [StringComparison]::OrdinalIgnoreCase)) { exit 0 }
    }
    foreach ($f in $freeFiles) {
        if ([string]::Equals($full, [IO.Path]::GetFullPath($f), [StringComparison]::OrdinalIgnoreCase)) { exit 0 }
    }
    $out = @{ hookSpecificOutput = @{
        hookEventName = 'PreToolUse'
        permissionDecision = 'ask'
        permissionDecisionReason = "File is outside Claude's folder: $full"
    } } | ConvertTo-Json -Compress -Depth 4
    Write-Output $out
    exit 0
}
catch {
    # If the check itself fails, be safe and ask
    Write-Output '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"ask","permissionDecisionReason":"Folder check failed - please confirm this edit"}}'
    exit 0
}
