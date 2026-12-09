FROM mcr.microsoft.com/devcontainers/python:1-3.12-bookworm
# Yarn is not used by this Python lab. Disable its stale repository before
# devcontainer features run apt-get update; preserve APT signature verification.
RUN set -eu; \
    for f in /etc/apt/sources.list.d/*.list /etc/apt/sources.list.d/*.sources; do \
        [ -f "$f" ] || continue; \
        if grep -q 'dl.yarnpkg.com/debian' "$f"; then \
            mv "$f" "$f.disabled"; \
        fi; \
    done; \
    if [ -f /etc/apt/sources.list ]; then \
        sed -i '/dl\.yarnpkg\.com\/debian/s/^/# disabled: /' /etc/apt/sources.list; \
    fi
