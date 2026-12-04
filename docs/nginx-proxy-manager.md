# Nginx Proxy Manager deployment decision

Upstream's installation instructions use its Docker image with Compose, persistent
/data and /etc/letsencrypt, ports 80/443 and an administration listener on 81.
A supported native Debian package and native upgrade contract could not be established.
There is no native LXC apply command. Decide whether to authorize the documented image
in a dedicated Docker VM. That design needs a pinned digest, access restrictions for the
admin listener, a certificate and database backup, and a tested restore before exposure.

[Upstream setup](https://nginxproxymanager.com/setup/)

The upstream FAQ explicitly requires Docker for its supported distribution. The
2.17.1 build uses its own `nginx-full:certbot-node` base, a prebuilt frontend and an
s6 supervisor. Its startup scripts prepare configuration paths, identity and
permissions for the backend and Nginx. Replacing that integration with Debian's
stock packages and systemd would require maintaining a separate port. A future
native proof of concept would need disposable-guest coverage for configuration
generation, reload, certificate issuance and renewal, database migrations and
restore. This evaluation inspected upstream sources and performed no deployment.

[Upstream FAQ](https://nginxproxymanager.com/faq/) ·
[2.17.1 build definition](https://github.com/NginxProxyManager/nginx-proxy-manager/blob/89c43f564422a78bd0732046b636cbcd5e566b03/docker/Dockerfile)
