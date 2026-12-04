FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_ROOT_USER_ACTION=ignore \
    MPLBACKEND=Agg \
    MPLCONFIGDIR=/tmp/matplotlib \
    XDG_CACHE_HOME=/tmp/cache \
    ASTROPY_CONFIG_DIR=/tmp/astropy-config \
    ASTROPY_CACHE_DIR=/tmp/astropy-cache \
    SUNPY_CONFIGDIR=/tmp/sunpy-config \
    SUNPY_DOWNLOADDIR=/tmp/sunpy-data \
    HOME=/tmp \
    SMC_PROFILE=service \
    SMC_RUNTIME_DIR=/var/lib/smc-runtime \
    SMC_PORT=8080 \
    JSOC_EMAIL=""

WORKDIR /app

COPY pyproject.toml LICENSE README.md ./
COPY src ./src
COPY migrations ./migrations
COPY scenarios ./scenarios
COPY schemas ./schemas
COPY tools ./tools

RUN apt-get update && \
    apt-get install -y --no-install-recommends libopenjp2-7 && \
    rm -rf /var/lib/apt/lists/* && \
    mkdir -p /var/lib/smc-runtime/private /var/lib/smc-runtime/published /tmp/matplotlib /tmp/cache /tmp/astropy-config /tmp/astropy-cache /tmp/sunpy-config /tmp/sunpy-data && \
    pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -e ".[plotting,async,service,imagery]" && \
    python -c "import astropy, sunpy, sunpy.map, reproject, glymur, sunkit_instruments; from sunpy.net import Fido, attrs, hek; print('SunPy ready:', sunpy.__version__, 'sunkit-instruments:', sunkit_instruments.__version__)" && \
    useradd --create-home --uid 10001 smc && \
    chown -R smc:smc /app /var/lib/smc-runtime /tmp/matplotlib /tmp/cache /tmp/astropy-config /tmp/astropy-cache /tmp/sunpy-config /tmp/sunpy-data && \
    chmod -R 777 /var/lib/smc-runtime /tmp/matplotlib /tmp/cache /tmp/astropy-config /tmp/astropy-cache /tmp/sunpy-config /tmp/sunpy-data

USER smc

EXPOSE 8080

CMD ["python", "-m", "solar_mission_control", "--no-psp", "--no-lyra", "serve", "--host", "0.0.0.0", "--with-worker", "--interval", "300", "--science-interval", "1800"]
