# Launcher RX 580 + Ivy Bridge (sem AVX2): perfil JSON + rx580/run_rx580.ps1.
#
#   .\rx580-ivybridge\run_rx580_ivybridge.ps1 -GameDir D:\path\to\game `
#       -Exe C:\victory-rx580-noavx2\victory.exe
#   .\rx580-ivybridge\run_rx580_ivybridge.ps1 -GameDir D:\path\to\game -DryRun
#
# IMPORTANTE: -Exe precisa ser um build COM tradução AVX2->AVX1
# (Shiney-X/victory-rx580-noavx2, que junta o Old Wolf ao unlarp-ivybridge).
# O victory.exe comum deste repo aborta na checagem de AVX2, e pular a
# checagem sem tradutor crasha com instrução ilegal no Xeon v2. Este script
# não traduz nada: ele aplica o perfil (settings/skip/cpu-profile) sobre o
# launcher testado da RX 580.
param(
    [Parameter(Mandatory)][string]$GameDir,
    [string]$Exe = '',
    [string]$Profile = "$PSScriptRoot\profiles\rx580-2048sp-ivybridge.json",
    [string]$Output = '',          # sobrescreve o OUTPUT do perfil
    [switch]$Sound,
    [switch]$SunShadow,
    [switch]$NoMenu,
    [switch]$NoSkipCpuCheck,       # CPU com AVX2: não pular a checagem
    [switch]$ForceSeedSkip,        # re-semear o skip.txt mesmo se já existir
    [switch]$DryRun
)
$ErrorActionPreference = 'Stop'

if (-not $Exe) {
    # Layout do artefato: victory.exe na raiz do pacote (pai de rx580-ivybridge\);
    # no checkout do fonte ele fica em target\release.
    $Exe = @(
        (Join-Path $PSScriptRoot '..\victory.exe'),
        (Join-Path $PSScriptRoot '..\target\release\victory.exe'),
        (Join-Path $PSScriptRoot 'victory.exe')
    ) | Where-Object { Test-Path $_ } | Select-Object -First 1
    if (-not $Exe) { $Exe = Join-Path $PSScriptRoot '..\victory.exe' }
}

if (-not (Test-Path $Profile)) { throw "perfil não encontrado: $Profile" }
$p = Get-Content $Profile -Raw | ConvertFrom-Json
"Perfil: $($p.name) - $($p.description)"

$extra = @{}
foreach ($prop in $p.victory_env.PSObject.Properties) {
    if ($prop.Name -ne 'OUTPUT') { $extra[$prop.Name] = [string]$prop.Value }
}
$out = if ($Output) { $Output } elseif ($p.launcher.output) { $p.launcher.output } else { '1280x720' }

# Semeia o skip.txt do perfil (grupos + linhas @live) se ainda não houver
# estado salvo do mod menu; o run_rx580.ps1 não sobrescreve um skip.txt
# existente. Depois que o menu salvar o modmenu.json, quem manda é ele.
$state = Join-Path $env:LOCALAPPDATA 'victory-rx580'
$skipFile = Join-Path $state 'skip.txt'
$menuState = Join-Path $state 'modmenu.json'
if ($ForceSeedSkip -or (-not (Test-Path $menuState) -and -not (Test-Path $skipFile))) {
    New-Item -ItemType Directory -Force $state | Out-Null
    $groups = @($p.skip_groups | Where-Object { $_ })
    $live = @($p.live_lines | Where-Object { $_ })
    $lines = @()
    foreach ($g in $groups) {
        $f = Join-Path $PSScriptRoot "..\rx580\skip\skip_$g.txt"
        if (Test-Path $f) { $lines += '%0'; $lines += Get-Content $f }
        else { Write-Warning "grupo de skip não encontrado: $g ($f)" }
    }
    $lines += $live
    Set-Content $skipFile $lines
    "skip.txt semeado em $skipFile ($($groups.Count) grupos + $($live.Count) linhas live)"
} elseif (Test-Path $menuState) {
    "modmenu.json já existe: o mod menu manda no skip.txt (ajuste os grupos na página PASSES, ou apague $menuState e rode com -ForceSeedSkip)"
}

$skipCpu = [bool]$p.launcher.skip_cpu_check -and -not $NoSkipCpuCheck
if ($skipCpu) {
    Write-Warning "SkipCpuCheck ligado: só funciona com build com tradutor AVX2->AVX1 (victory-rx580-noavx2). Com o victory.exe comum o jogo crasha no Xeon sem AVX2."
}

$launcher = Join-Path $PSScriptRoot '..\rx580\run_rx580.ps1'
& $launcher -GameDir $GameDir -Exe $Exe -Output $out `
    -Sound:($Sound -or [bool]$p.launcher.sound) `
    -SunShadow:($SunShadow -or [bool]$p.launcher.sun_shadow) `
    -NoMenu:$NoMenu -DryRun:$DryRun `
    -CpuProfile:([bool]$p.launcher.cpu_profile) `
    -SkipCpuCheck:$skipCpu `
    -ExtraSettings $extra
