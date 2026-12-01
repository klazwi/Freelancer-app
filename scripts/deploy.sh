#!/usr/bin/env bash
# Aktualizacja aplikacji na VM: najnowsza konfiguracja z repo + nowe obrazy z GHCR.
#
# Użycie:
#   ./scripts/deploy.sh            # wdraża obrazy z tagiem latest
#   ./scripts/deploy.sh <sha>      # wdraża konkretną wersję (SHA commita) – także jako rollback
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$APP_DIR"

TAG="${1:-latest}"
COMPOSE=(docker compose -f docker-compose.azure.yml)

[ -f .env ] || { echo "Brak pliku .env (wzór: .env.production.example)"; exit 1; }
# Adres do sprawdzenia po wdrożeniu (bez wczytywania całego .env do powłoki)
DOMAIN="$(grep -E '^DOMAIN=' .env | cut -d= -f2- | tr -d '\r')"

echo "==> Aktualizacja repozytorium"
git pull --ff-only

echo "==> Pobieranie obrazów (tag: $TAG)"
# Zmienna z powłoki ma pierwszeństwo przed IMAGE_TAG z pliku .env
export IMAGE_TAG="$TAG"
"${COMPOSE[@]}" pull

echo "==> Uruchamianie kontenerów"
"${COMPOSE[@]}" up -d --remove-orphans

echo "==> Czyszczenie nieużywanych obrazów"
docker image prune -f >/dev/null

echo "==> Sprawdzanie, czy aplikacja odpowiada (https://$DOMAIN)"
for i in $(seq 1 24); do
  code="$(curl -s -o /dev/null -w '%{http_code}' "https://$DOMAIN/" || true)"
  if [ "$code" = "200" ]; then
    echo "OK (HTTP 200)"
    "${COMPOSE[@]}" ps
    exit 0
  fi
  echo "  próba $i/24: HTTP ${code:-brak}, czekam 5 s..."
  sleep 5
done

echo "BŁĄD: aplikacja nie odpowiada. Ostatnie logi backendu:"
"${COMPOSE[@]}" logs --tail=30 backend
exit 1
