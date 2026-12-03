# Imagen de la ingesta de BiciMAD Radar.
# Se construye desde la RAÍZ del repositorio (ver docker-compose.yml):
#   docker build -f backend/Dockerfile .

FROM python:3.12-slim

# PYTHONDONTWRITEBYTECODE: no crear archivos .pyc
# PYTHONUNBUFFERED: los logs salen al momento (sin esto, docker compose logs va con retraso)
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Usuario sin privilegios: si alguien aprovechara un fallo del programa,
# no tendría permisos de administrador (root) dentro del contenedor.
RUN useradd --create-home --uid 10001 bicimad

# 1º las dependencias y 2º el código: Docker guarda cada paso como una "capa" en caché.
# Si solo cambia el código, no se vuelven a instalar las dependencias (mucho más rápido).
COPY backend/requirements.txt backend/requirements.txt
RUN pip install -r backend/requirements.txt

COPY backend/ backend/

# Carpeta de datos brutos, propiedad del usuario sin privilegios.
RUN mkdir -p /app/data/raw && chown -R bicimad:bicimad /app/data

USER bicimad

CMD ["python", "-m", "backend.ingesta.programador"]
