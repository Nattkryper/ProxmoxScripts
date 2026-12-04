# Nginx Proxy Manager deployment decision

Upstream's installation instructions use its Docker image with Compose, persistent
/data and /etc/letsencrypt, ports 80/443 and an administration listener on 81.
A supported native Debian package and native upgrade contract could not be established.
There is no native LXC apply command. Decide whether to authorize the documented image
in a dedicated Docker VM. That design needs a pinned digest, access restrictions for the
admin listener, a certificate and database backup, and a tested restore before exposure.

[Upstream setup](https://nginxproxymanager.com/setup/)
