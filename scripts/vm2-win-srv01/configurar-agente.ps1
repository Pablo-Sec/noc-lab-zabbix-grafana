# VM2 (win-srv01, 192.168.100.20) — configura o Zabbix Agent 2 DEPOIS de instalar o MSI.
# Rode no PowerShell como Administrador:
#   Set-ExecutionPolicy -Scope Process Bypass; .\configurar-agente.ps1
#
# Instalação do MSI (baixe o "Zabbix agent 2 v7.0.x, Windows amd64, OpenSSL, MSI" em
# https://www.zabbix.com/download_agents e rode, na pasta do download):
#   msiexec /i zabbix_agent2-7.0.<x>-windows-amd64-openssl.msi /qn `
#     SERVER=192.168.100.40 SERVERACTIVE=192.168.100.40 HOSTNAME=win-srv01

$ErrorActionPreference = 'Stop'
$conf = 'C:\Program Files\Zabbix Agent 2\zabbix_agent2.conf'
if (-not (Test-Path $conf)) { throw "Agente não encontrado em $conf. Instale o MSI primeiro." }

# 1) Remediação nativa: libera SOMENTE o comando 'net start W32Time' (allowlist).
#    Sem esta linha, todo system.run é negado — que é o padrão seguro do agente.
#    O servidor envia o comando como system.run[<comando>,<modo>] — DOIS parâmetros.
#    O curinga do AllowKey não atravessa a vírgula: 'system.run[net start W32Time*]'
#    recusa tudo ("Unknown metric system.run", lição do cenário S3). O certo é ',*'.
$allow = 'AllowKey=system.run[net start W32Time,*]'
if (-not (Select-String -Path $conf -SimpleMatch $allow -Quiet)) {
    Add-Content -Path $conf -Value "`r`n# NOC Lab - remediação nativa (somente este comando)`r`n$allow"
}

# 2) Firewall: porta 10050 aceita conexões SOMENTE do servidor Zabbix
if (-not (Get-NetFirewallRule -DisplayName 'Zabbix Agent (NOC Lab)' -ErrorAction SilentlyContinue)) {
    New-NetFirewallRule -DisplayName 'Zabbix Agent (NOC Lab)' -Direction Inbound -Protocol TCP `
        -LocalPort 10050 -RemoteAddress 192.168.100.40 -Action Allow | Out-Null
}

# 3) W32Time: em servidor fora de domínio ele é "Manual (gatilho)" e pode parar sozinho.
#    Deixamos Automático para que "parado" signifique incidente de verdade (sem falso positivo).
Set-Service -Name W32Time -StartupType Automatic
Start-Service -Name W32Time

Restart-Service -Name 'Zabbix Agent 2'
Get-Service 'Zabbix Agent 2', W32Time | Format-Table Name, Status, StartType
Select-String -Path $conf -Pattern '^(Server|ServerActive|Hostname|AllowKey)='
Write-Host '[OK] agente configurado' -ForegroundColor Green
