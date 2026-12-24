#!/usr/bin/env bash
# Copy the Hidden database from its current MySQL host to a new one (e.g. Oracle HeatWave).
#
# Needs the mysql and mysqldump clients, and these variables set in your shell:
#   SRC_HOST SRC_PORT SRC_USER SRC_PASSWORD SRC_DB
#   DST_HOST DST_PORT DST_USER DST_PASSWORD DST_DB
# Optional: SRC_SSL=1 / DST_SSL=1 to require TLS on that host, and
# SRC_SSL_CA / DST_SSL_CA with a CA certificate file to verify the server's identity. This needs a MySQL 8 client;
# MariaDB clients do not accept --ssl-mode.
#
# The dump is written to a file in the current folder first, so you keep a backup
# even if the restore fails. Check the dump before you point the app at the new host.
set -euo pipefail

: "${SRC_HOST:?}" "${SRC_PORT:=3306}" "${SRC_USER:?}" "${SRC_PASSWORD:?}" "${SRC_DB:?}"
: "${DST_HOST:?}" "${DST_PORT:=3306}" "${DST_USER:?}" "${DST_PASSWORD:?}" "${DST_DB:?}"

# Set DST_SSL=1 for hosts that require TLS (TiDB Cloud does). Source host: set SRC_SSL=1.
ssl_src=""; ssl_dst=""
[ "${SRC_SSL:-}" = "1" ] && ssl_src="--ssl-mode=REQUIRED"
[ "${DST_SSL:-}" = "1" ] && ssl_dst="--ssl-mode=REQUIRED"
[ -n "${SRC_SSL_CA:-}" ] && ssl_src="--ssl-mode=VERIFY_CA --ssl-ca=$SRC_SSL_CA"
[ -n "${DST_SSL_CA:-}" ] && ssl_dst="--ssl-mode=VERIFY_CA --ssl-ca=$DST_SSL_CA"

# MySQL needs --set-gtid-purged=OFF to dump cleanly; MariaDB doesn't know the flag.
gtid_flag=""
mysqldump --help 2>/dev/null | grep -q -- "--set-gtid-purged" && gtid_flag="--set-gtid-purged=OFF"

stamp=$(date -u +%Y%m%dT%H%M%SZ)
dump="hidden-${stamp}.sql.gz"

echo "1/3 Dumping ${SRC_DB} from ${SRC_HOST}..."
MYSQL_PWD="$SRC_PASSWORD" mysqldump \
  --host="$SRC_HOST" --port="$SRC_PORT" --user="$SRC_USER" \
  --single-transaction --routines --triggers $gtid_flag $ssl_src \
  "$SRC_DB" | gzip > "$dump"
echo "    saved $(du -h "$dump" | cut -f1) to $dump"

echo "2/3 Loading into ${DST_DB} on ${DST_HOST}..."
gunzip -c "$dump" | MYSQL_PWD="$DST_PASSWORD" mysql $ssl_dst \
  --host="$DST_HOST" --port="$DST_PORT" --user="$DST_USER" "$DST_DB"

echo "3/3 Comparing table row counts..."
tables=$(gunzip -c "$dump" | grep -o '^CREATE TABLE `[^`]*`' | sed 's/.*`\(.*\)`/\1/' | sort -u)
for t in $tables; do
  s=$(MYSQL_PWD="$SRC_PASSWORD" mysql $ssl_src -N --host="$SRC_HOST" --port="$SRC_PORT" --user="$SRC_USER" "$SRC_DB" -e "SELECT COUNT(*) FROM \`$t\`")
  d=$(MYSQL_PWD="$DST_PASSWORD" mysql $ssl_dst -N --host="$DST_HOST" --port="$DST_PORT" --user="$DST_USER" "$DST_DB" -e "SELECT COUNT(*) FROM \`$t\`")
  flag=$([ "$s" = "$d" ] && echo ok || echo MISMATCH)
  printf '    %-20s source=%-8s target=%-8s %s\n' "$t" "$s" "$d" "$flag"
done
echo "Done. Then update DB_HOST, DB_PORT, DB_USER, DB_PASSWORD and DB_NAME in the app's secrets."
