# Imagem da ingestão para o Cloud Run Job. Contexto do build: a pasta ingestion/.
#   docker build -t ingestao ingestion
FROM python:3.12-slim

# Logs saem na hora (sem buffer), para o Cloud Logging receber cada linha JSON; sem .pyc.
# TZ: no Cloud Run o relógio é UTC, e a partir das 21h de Brasília o date.today() já cairia no
# dia seguinte, gravando a ingestion_date errada.
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    TZ=America/Sao_Paulo

WORKDIR /app

# As dependências vêm antes do código: mudar só o código reaproveita esta camada no build.
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY src/ src/

# Sem root: se o código fosse explorado, não teria poder sobre o container.
RUN useradd --create-home --uid 10001 ingestao
USER ingestao

# O bruto local vai para /tmp, que o usuário sem root pode escrever. No Cloud Run o disco é
# memória e some ao fim da execução; o que vale é o bucket e a bronze.
ENTRYPOINT ["python", "-m", "src.main"]
CMD ["--saida", "/tmp/data/raw"]
