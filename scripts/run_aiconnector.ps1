<#
.SYNOPSIS
  Esegue una volta la routine AIconnector con Claude Code (canale "scheduled").

.DESCRIPTION
  Lancia `claude -p` in modalità non interattiva con il comando .claude/commands/aiconnector-run.md.
  Claude cerca offerte, scrive le cover letter in inglese e le salva nell'app tramite il server MCP locale.
  - Usa l'abbonamento Claude: ANTHROPIC_API_KEY viene rimossa dall'ambiente di questo processo.
  - Permessi minimi: strumenti MCP "autoapplyjobs", WebSearch e WebFetch; lettura file, shell,
    modifica file e subagenti sono negati.
  - Un lock impedisce due esecuzioni contemporanee; ogni esecuzione scrive un log in data\logs\aiconnector.

.PARAMETER Max
  Numero massimo di offerte nuove da salvare (default 3, massimo 5).

.EXAMPLE
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\run_aiconnector.ps1 -Max 1
#>
[CmdletBinding()]
param(
  [ValidateRange(1, 5)]
  [int]$Max = 3,
  [ValidateRange(10, 200)]
  [int]$MaxTurns = 80
)

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $projectRoot

$runId = Get-Date -Format "yyyyMMdd-HHmm"
$logDirectory = Join-Path $projectRoot "data\logs\aiconnector"
New-Item -ItemType Directory -Force -Path $logDirectory | Out-Null
$logPath = Join-Path $logDirectory "aiconnector-$runId.log"

function Write-Log([string]$message) {
  $line = "[{0}] {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $message
  Add-Content -Path $logPath -Value $line -Encoding UTF8
  Write-Host $line
}

# Lock: one run at a time, also across Task Scheduler and manual starts.
$mutex = New-Object System.Threading.Mutex($false, "Local\AutoApplyJobs-AIconnector")
try {
  $hasLock = $mutex.WaitOne(0)
} catch [System.Threading.AbandonedMutexException] {
  # A previous run crashed while holding the lock: the lock now belongs to this run.
  $hasLock = $true
}
if (-not $hasLock) {
  Write-Log "Un'altra esecuzione AIconnector è già in corso: esco senza fare nulla."
  exit 2
}

try {
  # Never bill the API: without this variable Claude Code uses the logged-in subscription.
  Remove-Item Env:ANTHROPIC_API_KEY -ErrorAction SilentlyContinue
  Remove-Item Env:ANTHROPIC_AUTH_TOKEN -ErrorAction SilentlyContinue

  $claude = Get-Command claude -ErrorAction SilentlyContinue
  if (-not $claude) {
    foreach ($candidate in @(
        (Join-Path $env:USERPROFILE ".local\bin\claude.exe"),
        (Join-Path $env:APPDATA "npm\claude.cmd"))) {
      if (Test-Path $candidate) { $claude = Get-Command $candidate; break }
    }
  }
  if (-not $claude) {
    Write-Log "Claude Code non trovato. Installa Claude Code ed esegui 'claude' una volta per accedere."
    exit 3
  }
  if (-not (Test-Path (Join-Path $projectRoot ".venv\Scripts\python.exe"))) {
    Write-Log "Ambiente Python .venv non trovato: il server MCP non può partire."
    exit 4
  }

  # Build the prompt from the shared project command, so chat and schedule follow the same rules.
  $commandFile = Join-Path $projectRoot ".claude\commands\aiconnector-run.md"
  $commandText = Get-Content -Raw -Encoding UTF8 $commandFile
  $commandText = [regex]::Replace($commandText, '^(?s)---.*?---\s*', '')
  $prompt = $commandText.Replace('$ARGUMENTS', "channel=scheduled max=$Max run_id=$runId")

  Write-Log "Avvio esecuzione programmata run_id=$runId max=$Max"
  $OutputEncoding = New-Object System.Text.UTF8Encoding($false)
  [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)

  $arguments = @(
    "-p",
    "--mcp-config", (Join-Path $projectRoot ".mcp.json"),
    "--strict-mcp-config",
    "--allowedTools", "mcp__autoapplyjobs,WebSearch,WebFetch",
    "--disallowedTools", "Bash,Edit,Write,NotebookEdit,Read,Glob,Grep,Task,Agent",
    "--max-turns", "$MaxTurns",
    "--output-format", "text"
  )
  # The prompt goes through stdin to avoid Windows quoting problems with long multi-line text.
  # In Windows PowerShell 5.1 every stderr line of a native program is an error record: with
  # "Stop" the first warning would abort the run, so relax it only around this call.
  $ErrorActionPreference = "Continue"
  $output = $prompt | & $claude.Source @arguments 2>&1 | ForEach-Object { "$_" }
  $exitCode = $LASTEXITCODE
  $ErrorActionPreference = "Stop"
  $output | ForEach-Object { Add-Content -Path $logPath -Value $_ -Encoding UTF8 }
  Write-Log "Fine esecuzione run_id=$runId (codice $exitCode)"

  # Keep the 60 most recent run logs.
  Get-ChildItem $logDirectory -Filter "aiconnector-*.log" |
    Sort-Object LastWriteTime -Descending | Select-Object -Skip 60 |
    Remove-Item -ErrorAction SilentlyContinue
  exit $exitCode
}
finally {
  $mutex.ReleaseMutex()
  $mutex.Dispose()
}
