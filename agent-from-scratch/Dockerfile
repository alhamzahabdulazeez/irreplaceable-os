# Hardened Sandbox Container for Atlas Commerce Coding Agent (Chapter 17 — 2027 Edition)
# Run with zero network access, read-only root filesystem, and dropped Linux capabilities:
#   docker build -t atlas-coding-agent .
#   docker run --rm --network=none --read-only --cap-drop=ALL \
#     --tmpfs /tmp:rw,noexec,nosuid,size=64m \
#     -v "$(pwd)/sandbox_workspace:/workspace:rw" \
#     atlas-coding-agent --workspace /workspace --checkpoints /tmp/checkpoints --task "Run pytest"

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

# Create unprivileged user and isolated directories
RUN groupadd --gid 10001 agentgroup \
    && useradd --uid 10001 --gid agentgroup --create-home --shell /usr/sbin/nologin agentuser \
    && mkdir -p /app /workspace /tmp/checkpoints \
    && chown -R agentuser:agentgroup /app /workspace /tmp/checkpoints

WORKDIR /app
COPY --chown=agentuser:agentgroup agent.py /app/agent.py

# Install minimal runtime test runner (optional: pin anthropic SDK when running with live API)
RUN pip install --no-cache-dir pytest==8.3.5

USER agentuser
WORKDIR /workspace

ENTRYPOINT ["python", "/app/agent.py"]
CMD ["--help"]
