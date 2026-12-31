# Tools for making and restoring a backup. See docs/restore-drill.md.
FROM postgres:17-alpine
RUN apk add --no-cache age
COPY backup.sh /usr/local/bin/backup
COPY restore.sh /usr/local/bin/restore
ENTRYPOINT []
