# Calibre-Web-Automated deployment decision

Upstream v4.0.8 documents an image and Docker Compose for both its quick and recommended
installation methods. Its startup, ingest watcher and library modifications depend on the
image layout. An equivalent supported native Debian install could not be established.
There is no native LXC apply command. Decide whether to authorize a dedicated Docker VM
with a pinned image. Trial the ingest and conversion workflow with copies of books.
Keep configuration, library and ingest directories distinct, change initial credentials
on an isolated network and test restoring both metadata and books before migration.

[Upstream installation](https://github.com/crocodilestick/Calibre-Web-Automated/tree/v4.0.8#how-to-install-)
