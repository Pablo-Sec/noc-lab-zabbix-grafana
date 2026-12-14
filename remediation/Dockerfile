FROM python:3.12-slim

# Cliente SSH para o Ansible alcançar os hosts
RUN apt-get update \
    && apt-get install -y --no-install-recommends openssh-client \
    && rm -rf /var/lib/apt/lists/*

# Usuário sem privilégios (uid 1000 = mesmo dono da chave SSH na VM5)
RUN useradd --uid 1000 --create-home remediator \
    && mkdir -p /var/log/remediation \
    && chown remediator /var/log/remediation

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY ansible ./ansible
COPY catalog.yml .
# O COPY preserva as permissões de origem. Pastas copiadas do Windows via scp chegam
# como 700 e o usuário remediator não consegue lê-las (lição do cenário S1).
RUN chmod -R a+rX /app

USER remediator
ENV PYTHONUNBUFFERED=1 \
    ANSIBLE_CONFIG=/app/ansible/ansible.cfg

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
