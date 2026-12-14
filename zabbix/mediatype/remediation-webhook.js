// Media type "Remediation API (webhook)" — Zabbix 7.0
// Executado pelo Zabbix server quando a ação de remediação dispara.
// Só repassa o evento: quem decide e executa é a API de remediação (com guardrails).
try {
    var params = JSON.parse(value);
    var tags = [];
    try {
        tags = JSON.parse(params.tags);
    } catch (e) {
        tags = [];
    }

    var payload = {
        event_id: params.event_id,
        event_value: params.event_value,   // 1 = problema, 0 = recuperação
        host: params.host,
        host_ip: params.host_ip,
        trigger_name: params.trigger_name,
        severity: params.severity,
        event_time: params.event_time,
        tags: tags
    };

    var req = new HttpRequest();
    req.addHeader('Content-Type: application/json');
    req.addHeader('X-Remediation-Token: ' + params.token);

    var resp = req.post(params.url, JSON.stringify(payload));
    var status = req.getStatus();
    Zabbix.log(4, '[remediation-webhook] HTTP ' + status + ' -> ' + resp);

    if (status < 200 || status >= 300) {
        throw 'HTTP ' + status + ': ' + resp;
    }
    return 'OK';
} catch (error) {
    Zabbix.log(3, '[remediation-webhook] falha: ' + error);
    throw 'Falha ao chamar a API de remediação: ' + error;
}
