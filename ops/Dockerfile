# Public Python3.13.18 image already verified by the local sandbox acceptance.
FROM python@sha256:1284ed9f6807edb3fb05db99bce501971395b964ea445bc6d19d4eb5712ffeb6
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/opt/desk/src AWS_EC2_METADATA_DISABLED=true DESK_TRACE_ROOT=/tmp/desk-traces HOME=/tmp/desk-home
WORKDIR /opt/desk
# Docker is only a worker-side control client. No daemon starts in this image;
# generated code uses a different no-network image and never gets this socket.
RUN apt-get update && apt-get install -y --no-install-recommends docker.io && rm -rf /var/lib/apt/lists/*
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt && python -m pip check
COPY src/ ./src/
COPY skills/ ./skills/
COPY AGENTS.md ./
COPY tests/test_session_integrity.py tests/test_gateway_protocol.py tests/test_release_contract.py tests/test_managed_deployment.py ./tests/
COPY .desk/models/ ./.desk/models/
COPY ops/entrypoint.py ops/preflight.py ops/migrate.py ops/release.py ops/runtime_prepare.py ops/managed_prepare.py ops/runtime_bootstrap.py ./ops/
RUN python -m compileall -q src skills ops && python -m pip freeze > /opt/desk/installed-runtime.txt
ENTRYPOINT ["python","-B","-X","utf8","/opt/desk/ops/entrypoint.py"]
