# Build Caddy with the NaiveProxy forward_proxy plugin (vendored klzgrad fork,
# patched for traffic accounting — see forwardproxy/PROVENANCE.md).
FROM caddy:2-builder AS builder

# Use the vendored fork so builds don't clone from GitHub every time.
COPY forwardproxy/ /src/forwardproxy/

RUN xcaddy build \
    --with github.com/caddyserver/forwardproxy=/src/forwardproxy

FROM caddy:2
COPY --from=builder /usr/bin/caddy /usr/bin/caddy
