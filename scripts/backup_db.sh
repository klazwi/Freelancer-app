#!/usr/bin/env bash
# Kopia zapasowa bazy MySQL z kontenera `db` na VM.
#
# Użycie:
#   ./scripts/backup_db.sh                     # kopia do ~/backups, starsze niż 14 dni są usuwane
#   BACKUP_DIR=/mnt/kopie KEEP_DAYS=30 ./scripts/backup_db.sh
#
# Automatycznie i odtwarzanie: README.md, sekcja "Kopie zapasowe bazy".
set -euo pipefail
umask 077  # kopia zawiera dane osobowe i hasze haseł – tylko dla właściciela

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKUP_DIR="${BACKUP_DIR:-$HOME/backups}"
KEEP_DAYS="${KEEP_DAYS:-14}"
[[ "$KEEP_DAYS" =~ ^[0-9]+$ ]] || { echo "BŁĄD: KEEP_DAYS musi być liczbą dni"; exit 1; }

mkdir -p "$BACKUP_DIR"
TARGET="$BACKUP_DIR/freelancer-$(date +%Y%m%d-%H%M%S).sql.gz"
PARTIAL="$TARGET.partial"
trap 'rm -f "$PARTIAL"' EXIT

# Hasło roota jest w środowisku kontenera, więc nie trafia do argumentów ani logów.
# --single-transaction: spójny obraz bazy bez blokowania aplikacji.
docker compose -f "$APP_DIR/docker-compose.azure.yml" exec -T db sh -c \
  'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysqldump -uroot --single-transaction --quick --routines --triggers "$MYSQL_DATABASE"' \
  | gzip > "$PARTIAL"

# mysqldump kończy pełny zrzut tym wpisem; jego brak oznacza kopię urwaną w połowie
gzip -dc "$PARTIAL" | tail -n 5 | grep -q "Dump completed" \
  || { echo "BŁĄD: kopia jest niekompletna, nic nie zapisano"; exit 1; }
mv "$PARTIAL" "$TARGET"

# Stare kopie usuwamy dopiero po udanym zapisie nowej
find "$BACKUP_DIR" -maxdepth 1 -name 'freelancer-*.sql.gz' -mtime "+$KEEP_DAYS" -delete

echo "OK: $TARGET ($(du -h "$TARGET" | cut -f1))"
