# Vendored forwardproxy

Source: https://github.com/klzgrad/forwardproxy (branch `naive`), the NaiveProxy
fork of caddy-forwardproxy. Vendored here so the Caddy image builds without
cloning from GitHub on every build.

## Local modification (traffic accounting)

`forwardproxy.go` is patched to emit a per-connection JSON log entry on the
`http.handlers.forward_proxy` logger when a proxied tunnel closes:

    {"msg":"traffic","user":"<basic-auth user>","up":<bytes>,"down":<bytes>}

Changes:
- `checkCredentials` now returns `(username, error)` and reports the
  authenticated user on every path.
- `serveHijack` / `dualStream` return `(up, down int64, err error)` byte counts.
- the CONNECT handler logs `user`/`up`/`down` via `h.logger` after streaming.

The FastAPI panel tails this log to attribute traffic to clients.
To re-sync with upstream, re-apply the equivalent edits to a fresh checkout.
