# Disposable, isolated MCP sandbox runtime for testing and executing stdio MCP servers.
# Uses Debian slim (glibc) for broad compatibility with Node.js, Python, Chromium, and native binaries.
# Contains NO application code, NO database credentials, and NO backend secrets.
FROM node:22-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 \
    python3-pip \
    ca-certificates \
    curl \
    chromium \
    && mkdir -p /opt/google/chrome \
    && printf '#!/bin/sh\nexec /usr/bin/chromium --no-sandbox "$@"\n' > /opt/google/chrome/chrome \
    && chmod +x /opt/google/chrome/chrome \
    && rm -rf /var/lib/apt/lists/* \
    && pip3 install --no-cache-dir --break-system-packages uv \
    && mkdir -p /tmp/mcp-home \
    && chmod 1777 /tmp/mcp-home

# Catalog servers, installed at exact versions so they start from this frozen image without
# downloading anything at runtime. Keep in sync with backend/app/services/mcp_catalog.py, and
# only add versions published for at least two weeks (supply-chain safety).
RUN npm install --global --omit=dev \
      @modelcontextprotocol/server-sequential-thinking@2.2.0 \
      @modelcontextprotocol/server-everything@2.3.1 \
      @playwright/mcp@0.0.86 \
    && npm cache clean --force

# mcp-server-fetch needs Python >= 3.11.5, newer than Debian's: uv installs a pinned Python
# for the tools at build time.
ENV UV_TOOL_DIR=/opt/uv-tools \
    UV_TOOL_BIN_DIR=/usr/local/bin \
    UV_PYTHON_INSTALL_DIR=/opt/uv-python
# [Startup Time] Bytecode is compiled at build time: the sandbox user cannot write .pyc files
RUN uv tool install --compile-bytecode --python 3.12 mcp-server-fetch==2026.11.18 \
    && uv tool install --compile-bytecode --python 3.12 mcp-server-time==2026.11.18 \
    && for py in /opt/uv-python/*/bin/python3; do "$py" -m compileall -q -j 0 /opt/uv-python /opt/uv-tools || true; done \
    && chmod -R a+rX /opt/uv-tools /opt/uv-python \
    && uv cache clean

ENV HOME=/tmp/mcp-home
ENV NPM_CONFIG_CACHE=/tmp/mcp-home/.npm
ENV UV_CACHE_DIR=/tmp/mcp-home/.cache/uv
ENV PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH=/usr/bin/chromium

USER nobody
WORKDIR /tmp
