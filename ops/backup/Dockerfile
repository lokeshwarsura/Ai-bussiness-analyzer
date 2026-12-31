# Built from the folder `ops`.
# Tools for making and restoring a backup. See docs/restore-drill.md.
FROM postgres:17-alpine
RUN apk add --no-cache age
COPY backup/backup.sh /usr/local/bin/backup
COPY backup/restore.sh /usr/local/bin/restore
# For sslmode=verify-full with a hosted database
COPY production/database-ca.crt /etc/database-ca.crt
RUN chmod 755 /usr/local/bin/backup /usr/local/bin/restore
ENTRYPOINT []
