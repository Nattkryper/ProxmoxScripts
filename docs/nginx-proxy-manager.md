# Nginx Proxy Manager native preflight

The upstream 2.17.1 build bundles `nginx-full:certbot-node`, a compiled
frontend and an s6 service graph. Its backend writes application and proxy
state under /data, checks configuration with /usr/sbin/nginx and signals
Nginx to reload. The frontend needs Nginx to serve its static files and proxy
/api to the backend. The current listener, certificate and permission setup
therefore needs its own integration and tests for native Debian.

The owner's historical experiment uses OpenResty, NodeSource and a hand-written
service. It resolves the latest source dynamically, uses npm without upstream's
Yarn locks and starts the proxy and backend before verifying the generated
configuration. It was inspected as a reference.

## Read-only probe

Clone the official sources into a new disposable working directory and check
the exact revision and local toolchain. The diagnostic has no install mode and
does not create a guest, download code, or start any services.

```bash
git clone --branch v2.17.1 --depth 1 https://github.com/NginxProxyManager/nginx-proxy-manager.git npm-upstream
bash lxc/nginx-proxy-manager-preflight.sh npm-upstream
```

For a build probe on amd64 Debian 13 use Node 24.23.0, Yarn Classic 1.22.22,
a writable build cache, a C++ toolchain and Python. Use the immutable checkout
above. In `backend`, run `yarn install --frozen-lockfile --non-interactive`
and load the native SQLite binding with
`node -e 'new (require("better-sqlite3"))(":memory:").close()'`.
In `frontend` run the same frozen install followed by `yarn build`.
If using the official npm registry in place of the Yarn CDN, preserve the
lockfile integrity values and change only the transport origin in a scratch
copy. Build output in an unprivileged account using temporary data and ports.

The first Cloud probe encountered package download retries on the Yarn CDN.
Registry retrying reached the C++ build for better-sqlite3. Debian-native Nginx
still needs validation with a generated proxy host, loopback-only backend,
restricted admin access, reload, and certificate management. Upstream's
documented distribution is Docker, and this project has no NPM apply command.

[Owner's experiment](https://github.com/Nattkryper/npm-native-installer/tree/fb135fcd17eed68f571f36a3e01ee2b0a76d087e) ·
[Upstream FAQ](https://nginxproxymanager.com/faq/) ·
[Upstream build](https://github.com/NginxProxyManager/nginx-proxy-manager/blob/89c43f564422a78bd0732046b636cbcd5e566b03/docker/Dockerfile)
