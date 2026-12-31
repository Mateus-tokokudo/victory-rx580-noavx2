# Correcao "Memoria da placa (8 GB)" / Resizable BAR em Polaris no Windows,
# as mesmas tres chaves do driver AMD usadas pelo Acontese AMD Legacy
# (Equipe Acontese, GPL-3.0-or-later). OPCIONAL e reversivel.
#
#   .\rebar_rx580.ps1 -Status    # so mostra o estado atual
#   .\rebar_rx580.ps1 -Enable    # liga (pede aceite, admin, reboot depois)
#   .\rebar_rx580.ps1 -Disable   # desfaz
#
# Exige na BIOS: Above 4G Decoding + Resizable BAR ligados. Sem isso as
# chaves nao fazem efeito. Placa-mae X79 frequentemente nao tem a opcao.
# Risco: mexer no registro do driver pode exigir reinstalar o driver se
# algo der errado; o -Disable desfaz exatamente o que o -Enable fez.
param([switch]$Status, [switch]$Enable, [switch]$Disable)
$ErrorActionPreference = 'Stop'
$keys = 'KMD_EnableReBarForLegacyASIC', 'KMD_RebarControlMode', 'KMD_RebarControlSupport'
$class = 'HKLM:\SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}'

function Get-AmdKeys {
    Get-ChildItem $class -ErrorAction SilentlyContinue | Where-Object {
        (Get-ItemProperty $_.PSPath -Name DriverDesc -ErrorAction SilentlyContinue).DriverDesc -match 'Radeon RX 580|AMD Radeon'
    }
}
function Show-Status {
    foreach ($dev in Get-AmdKeys) {
        $p = Get-ItemProperty $dev.PSPath
        "$($p.DriverDesc) [$($dev.PSChildName)]"
        foreach ($k in $keys) { "  $k = $($p.$k)" }
    }
}
if ($Status -or (-not $Enable -and -not $Disable)) { Show-Status; return }

$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
    ).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $admin) { throw 'rode o PowerShell como administrador' }
if ($Enable) {
    $r = Read-Host 'BIOS com Above 4G Decoding + Resizable BAR ligados? Digite SIM para ligar as chaves'
    if ($r -ne 'SIM') { 'cancelado'; return }
}
foreach ($dev in Get-AmdKeys) {
    foreach ($k in $keys) {
        if ($Enable) { Set-ItemProperty $dev.PSPath -Name $k -Value 1 -Type DWord }
        else { Remove-ItemProperty $dev.PSPath -Name $k -ErrorAction SilentlyContinue }
    }
}
Show-Status
'Reinicie o PC para valer.'
