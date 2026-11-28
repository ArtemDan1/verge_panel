FROM ghcr.io/sagernet/sing-box:v1.12.9 AS singbox

FROM alpine:3.20
RUN apk add --no-cache jq coreutils curl ca-certificates wireguard-tools \
    && ARCH=$(uname -m | sed 's/aarch64/arm64/; s/x86_64/amd64/') \
    && wget -O /usr/bin/wgcf "https://github.com/ViRb3/wgcf/releases/download/v2.2.31/wgcf_2.2.31_linux_${ARCH}" \
    && chmod +x /usr/bin/wgcf \
    && mkdir -p /etc/sing-box
COPY --from=singbox /usr/local/bin/sing-box /usr/bin/sing-box
COPY entrypoint.sh /entrypoint.sh
COPY render-config.sh /render-config.sh
COPY render-rules.sh /render-rules.sh
RUN chmod +x /entrypoint.sh /render-config.sh /render-rules.sh
ENTRYPOINT ["/entrypoint.sh"]
