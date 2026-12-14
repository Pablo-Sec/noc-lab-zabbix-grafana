# Cenário S3 — rodar na VM2 (win-srv01) como Administrador. Para o serviço de hora.
# Esperado: trigger "Windows Time parado" -> ação do Zabbix executa 'net start W32Time'
# direto pelo agente (sem webhook, sem Ansible) -> problema resolve.
Write-Host "[$(Get-Date -Format HH:mm:ss)] parando W32Time..."
Stop-Service -Name W32Time -Force
Write-Host 'Observando a cada 10s (Ctrl+C para sair):'
while ($true) {
    $s = (Get-Service W32Time).Status
    Write-Host "[$(Get-Date -Format HH:mm:ss)] W32Time=$s"
    Start-Sleep -Seconds 10
}
