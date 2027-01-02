# Freelancer App – zarządzanie finansami freelancera

Aplikacja webowa dla osób prowadzących jednoosobową działalność gospodarczą (JDG):
wystawianie faktur, baza kontrahentów (z pobieraniem danych z GUS po NIP), ewidencja
wydatków oraz pulpit z podsumowaniem przychodów i szacunkiem podatku i składki zdrowotnej.

## Funkcje

- **Faktury** – tworzenie, edycja, usuwanie (soft delete), numeracja, oznaczanie jako opłacone,
  generowanie PDF, filtry i paginacja.
- **Kontrahenci** – dane firmy pobierane z GUS BIR 1.1 na podstawie NIP.
- **Wydatki** – ewidencja kosztów.
- **Pulpit** – podsumowanie oraz szacunek PIT (liniowy / ryczałt) i składki zdrowotnej
  (parametry w [`backend/core/tax_config.py`](backend/core/tax_config.py)).
- **Profil sprzedawcy** – dane wystawcy na fakturach.
- **Konta użytkowników** – rejestracja, logowanie JWT, wylogowanie z unieważnieniem tokenu,
  hasła haszowane bcrypt.

## Technologie

| Warstwa | Stos |
|---|---|
| Backend | Python 3.12, Django 5.2, Django REST Framework, SimpleJWT, drf-spectacular, gunicorn |
| Baza danych | MySQL 8.4 |
| Frontend | React 18, React Router, Recharts, Vite 5 (produkcyjnie: nginx) |
| Infrastruktura | Docker Compose, Caddy (HTTPS), GitHub Actions + GHCR, VM w Azure |

## Struktura repozytorium

```
backend/                  Django (projekt `config`, aplikacja `core`)
frontend/                 React + Vite, Dockerfile produkcyjny z nginx
scripts/deploy.sh         aktualizacja aplikacji na serwerze
scripts/backup_db.sh      kopia zapasowa bazy na serwerze
docker-compose.yml        środowisko deweloperskie
docker-compose.prod.yml   nakładka: produkcyjny build frontendu lokalnie
docker-compose.azure.yml  wdrożenie produkcyjne (VM w Azure)
Caddyfile                 reverse proxy z automatycznym HTTPS
.github/workflows/        budowanie i publikacja obrazów do GHCR
```

## Uruchomienie lokalne (deweloperskie)

Wymagania: Docker z Docker Compose 2.24+.

1. Skopiuj `.env.example` jako `.env` i uzupełnij wartości
   (dla Dockera `MYSQL_HOST=db`).
2. Utwórz wolumen bazy (w `docker-compose.yml` jest oznaczony jako `external`):

   ```bash
   docker volume create mysql_data
   ```

3. Uruchom kontenery:

   ```bash
   docker compose up -d
   docker compose exec backend python manage.py migrate
   docker compose exec backend python manage.py createsuperuser
   ```

4. Opcjonalnie dane przykładowe (użytkownicy `user_a` i `user_b`, hasło z `SEED_USER_PASSWORD`):

   ```bash
   docker compose exec backend python manage.py seed_db
   ```

| Usługa | Adres |
|---|---|
| Frontend (Vite dev server) | http://localhost:3000 |
| API | http://localhost:8000/api/ |
| Dokumentacja API (Swagger) | http://localhost:8000/api/docs/ |
| Panel admina Django | http://localhost:8000/admin/ |
| phpMyAdmin | http://localhost:5050 |

### Produkcyjny build frontendu lokalnie

```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
```

Frontend jest wtedy budowany przez `vite build` i serwowany przez nginx na porcie 3000.
`VITE_API_URL` jest wstawiany do kodu podczas budowania – zmiana adresu API wymaga przebudowania obrazu.

## Testy

```bash
docker compose exec backend python manage.py test core
```

## Wdrożenie produkcyjne (Azure)

```
push do main ──> GitHub Actions ──> obrazy w GHCR ──> VM: scripts/deploy.sh
                                                      └─ Caddy (HTTPS) ─┬─ /api, /admin ─> backend (gunicorn)
                                                                        ├─ /static ──────> pliki z collectstatic
                                                                        └─ reszta ───────> frontend (nginx)
```

1. **Obrazy** – workflow [`build-push.yml`](.github/workflows/build-push.yml) przy każdym pushu do `main`
   (lub ręcznie) buduje obrazy `freelancer-app-backend` i `freelancer-app-frontend` i publikuje je w GHCR
   z tagami `latest` oraz SHA commita. Adres API dla frontendu pochodzi ze zmiennej repozytorium
   `PUBLIC_URL` (Settings → Secrets and variables → Actions → Variables), np.
   `https://app-inz.spaincentral.cloudapp.azure.com`.
2. **Serwer** – na VM potrzebne są Docker, klon repozytorium i plik `.env` utworzony na podstawie
   [`.env.production.example`](.env.production.example). Porty 80 i 443 muszą być otwarte.
   Jeśli pakiety w GHCR są prywatne, VM musi się zalogować: `docker login ghcr.io`.
3. **Wdrożenie / aktualizacja**:

   ```bash
   ./scripts/deploy.sh          # obrazy z tagiem latest
   ./scripts/deploy.sh <sha>    # konkretna wersja, także jako rollback
   ```

   Skrypt pobiera zmiany z repo i obrazy, restartuje kontenery (migracje i `collectstatic` wykonują się
   przy starcie backendu) i sprawdza, czy strona odpowiada HTTP 200.

phpMyAdmin jest w produkcji domyślnie wyłączony; po włączeniu (`--profile tools`) nasłuchuje tylko na
localhost VM i jest dostępny przez tunel SSH (`ssh -L 5050:localhost:5050 ...`).

### Kopie zapasowe bazy

```bash
./scripts/backup_db.sh    # zapisuje ~/backups/freelancer-<data>.sql.gz, trzyma 14 dni
```

Codziennie o 3:00 – wpis w `crontab -e` na VM (ścieżka do klonu repozytorium):

```
0 3 * * * $HOME/app/scripts/backup_db.sh >> $HOME/backup.log 2>&1
```

Kopia na tej samej maszynie nie chroni przed utratą VM, więc regularnie pobieraj ją na inny dysk
(`scp <użytkownik>@<domena>:backups/<plik> .`). Plik zawiera dane osobowe.

Odtworzenie **nadpisuje obecne dane**; najpierw zrób świeżą kopię i zatrzymaj backend:

```bash
docker compose -f docker-compose.azure.yml stop backend
gzip -dc ~/backups/<plik> | docker compose -f docker-compose.azure.yml exec -T db \
  sh -c 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql -uroot "$MYSQL_DATABASE"'
docker compose -f docker-compose.azure.yml start backend
```

### Limity zapytań i nagłówki bezpieczeństwa

Limity są w `REST_FRAMEWORK['DEFAULT_THROTTLE_RATES']` (`backend/config/settings.py`): ogólne na konto
i adres IP oraz ostrzejsze dla logowania, rejestracji, PDF, GUS i KSeF. Przekroczenie zwraca HTTP 429.
Nagłówki (HSTS, CSP i inne) ustawia `Caddyfile`; po jego zmianie zwiększ `caddyfile.revision`
w `docker-compose.azure.yml`, żeby wdrożenie odtworzyło kontener.
