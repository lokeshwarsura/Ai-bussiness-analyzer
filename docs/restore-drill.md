# Backup and restore

A backup is one encrypted file with everything that cannot be made again: all tables of the product, and the accounts for signing in with their passwords in the form in which the sign-in service stores them. Open sessions are not in it, so people sign in again after a restore.

**Proof:** `python ops/backup/drill.py` fills two companies, makes a backup, restores it into a second, empty copy of the product, and compares the number of rows of each table and the answers of the screens. It also signs in with the old password and imports a new file. It runs on each pull request.

| Last drill | Result |
|---|---|
| 31 December 2026, local copy | 95,629 rows in 15 tables. The file has 2.5 MB. Restored in 21 seconds, with all answers the same |

## Once: make a key

```
docker build -t business-analyzer-backup -f ops/backup/Dockerfile ops
docker run --rm business-analyzer-backup age-keygen
```

The line with `public key: age1...` is the key for making backups. The line with `AGE-SECRET-KEY-` opens them. **Without it no backup can be read**, so keep it in a password manager, and not where the backups are.

## Make a backup

On a trusted computer, not on the server, because it needs the password of the database's owner:

```
docker run --rm -v "$PWD/backups:/backups" -e DATABASE_URL -e RECIPIENT business-analyzer-backup backup
```

Before that, set `DATABASE_URL` to the owner's address (`postgresql://postgres.<project>:<password>@...?sslmode=verify-full&sslrootcert=/etc/database-ca.crt`) and `RECIPIENT` to the public key. In the local copy the accounts are in a database of their own. For that, `ACCOUNTS_DATABASE_URL` exists.

Keep the file somewhere else than the database, for example in the storage of another provider. The free plans have no backups, so nothing else makes one. A computer that is always on can run this every day.

## Restore

Into a **new, empty** database. The script refuses one that already holds something.

1. Make a new Supabase project, with the [same settings](deployment.md).
2. Put the private key into a file named `key`, and restore the data:
   ```
   docker run --rm -v "$PWD/backups:/backups" -v "$PWD/key:/key:ro" -e DATABASE_URL -e BACKUP=<file> business-analyzer-backup restore data
   ```
3. In `apps/api`, run `python -m app.core.setup_db` with the settings of the new project. It gives the roles their passwords, closes the tables to the host's web interface, and brings an older backup up to date.
4. The same command as in step 2, with `restore accounts` at the end.
5. Give the container the new addresses, start it, and run `bash ops/check-site.sh`.
6. Sign in and compare a figure with a report from before.
7. Delete the file `key` from the computer.

What was added after the backup is lost. Tell the companies the time of the backup, so that they can upload their newer files again.
