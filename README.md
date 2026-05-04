# Catalog Service

Serviço responsável por armazenar informações dos eventos e controlar o estoque de ingressos de forma atômica. É a **única fonte da verdade** para disponibilidade de ingressos — nenhum outro serviço manipula o estoque diretamente.

## Stack

| Tecnologia | Versão |
|---|---|
| Python | 3.11+ |
| Flask | 3.x |
| PostgreSQL | 15 |
| SQLAlchemy + psycopg2 | — |
| Flask-Migrate (Alembic) | — |
| APScheduler | — |

## Estrutura de Arquivos

```
catalog-service/
├── app/
│   ├── __init__.py          # App factory (create_app)
│   ├── models.py            # SQLAlchemy models: Event, Reservation
│   ├── routes.py            # Blueprints e endpoints REST
│   ├── services.py          # Lógica de negócio (reserva atômica)
│   ├── scheduler.py         # Job de expiração de reservas (APScheduler)
│   └── exceptions.py        # Exceções de domínio customizadas
├── tests/
│   ├── conftest.py
│   └── test_routes.py
├── migrations/              # Gerado pelo Flask-Migrate
├── requirements.txt
├── .env.example
└── run.py
```

## Configuração

Copie o arquivo de exemplo e ajuste as variáveis:

```bash
cp .env.example .env
```

| Variável | Descrição | Padrão |
|---|---|---|
| `DATABASE_URL` | DSN do PostgreSQL | `postgresql://postgres:postgres@localhost:5432/catalog` |
| `SECRET_KEY` | Chave secreta do Flask | `dev-secret` |
| `RESERVATION_TTL_MINUTES` | Tempo de expiração de reservas pendentes | `10` |
| `INTERNAL_API_KEY` | Segredo compartilhado com o Sales Service | — |
| `CORS_ORIGINS` | Origens permitidas para CORS (separadas por vírgula) | `http://localhost:5173` |

## Como Rodar Localmente

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # ajuste as variáveis

flask db upgrade       # aplica as migrations
flask seed all         # (opcional) popula com dados de exemplo
flask run --port 5001
```

### Com Docker

```bash
docker-compose up --build
```

---

## API Reference

**Base URL:** `http://localhost:5001`

### Autenticação

Os endpoints de **leitura** (`GET /events/` e `GET /events/<id>`) são **públicos** — não requerem autenticação.

Os endpoints de **mutação de estoque** (`/reserve`, `/confirm`, `/cancel`) e de **consulta de reservas** são **internos** e exigem o header:

```
X-Internal-Key: <valor de INTERNAL_API_KEY>
```

> ⚠️ Apenas o **Sales Service** deve chamar endpoints internos. O frontend **nunca** deve enviar este header, pois a chave não deve ser exposta ao browser.

---

### `GET /events/`

Lista todos os eventos ativos, ordenados por data.

**Autenticação:** Nenhuma (público)

**Response `200 OK`:**
```json
[
  {
    "id": 1,
    "name": "Show de Rock",
    "description": "Uma noite incrível de rock clássico.",
    "venue": "Arena Central",
    "event_date": "2025-08-15T20:00:00+00:00",
    "ticket_price": 150.00,
    "total_tickets": 500,
    "available_tickets": 320
  }
]
```

---

### `GET /events/<id>`

Retorna o detalhe de um evento específico.

**Autenticação:** Nenhuma (público)

**Parâmetros de rota:**
| Parâmetro | Tipo | Descrição |
|---|---|---|
| `id` | integer | ID do evento |

**Response `200 OK`:**
```json
{
  "id": 1,
  "name": "Show de Rock",
  "description": "Uma noite incrível de rock clássico.",
  "venue": "Arena Central",
  "event_date": "2025-08-15T20:00:00+00:00",
  "ticket_price": 150.00,
  "total_tickets": 500,
  "available_tickets": 320
}
```

**Response `404 Not Found`:**
```json
{ "error": "Not found" }
```

---

### `POST /events/<id>/reserve`

Realiza a **reserva atômica** de N ingressos para um evento. Usa um único `UPDATE ... WHERE available_tickets >= qty` para prevenir overselling sob concorrência.

**Autenticação:** `X-Internal-Key` obrigatório

**Parâmetros de rota:**
| Parâmetro | Tipo | Descrição |
|---|---|---|
| `id` | integer | ID do evento |

**Request Body:**
```json
{
  "reservation_id": "550e8400-e29b-41d4-a716-446655440000",
  "quantity": 2
}
```

| Campo | Tipo | Obrigatório | Descrição |
|---|---|---|---|
| `reservation_id` | string (UUID) | ✅ | UUID gerado pelo Sales Service. Idempotente — reenvios com o mesmo UUID são seguros. |
| `quantity` | integer | ✅ | Quantidade de ingressos a reservar (mínimo 1) |

**Response `201 Created`:**
```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "event_id": 1,
  "quantity": 2,
  "status": "PENDING",
  "created_at": "2025-05-04T13:00:00+00:00",
  "expires_at": "2025-05-04T13:10:00+00:00"
}
```

**Response `400 Bad Request`:**
```json
{ "error": "reservation_id is required" }
```

**Response `401 Unauthorized`:**
```json
{ "error": "Unauthorized" }
```

**Response `409 Conflict`** (estoque insuficiente):
```json
{ "error": "Not enough tickets available for event 1." }
```

> **Nota sobre atomicidade:** A operação é implementada como um único `UPDATE` com cláusula `WHERE available_tickets >= qty AND is_active = TRUE RETURNING id`. Se nenhuma linha for afetada, o estoque é insuficiente e um `409` é retornado. **Nunca** separe isso em um `SELECT` seguido de `UPDATE`.

---

### `GET /reservations/<reservation_id>`

Consulta o status de uma reserva específica.

**Autenticação:** `X-Internal-Key` obrigatório

**Parâmetros de rota:**
| Parâmetro | Tipo | Descrição |
|---|---|---|
| `reservation_id` | string (UUID) | ID da reserva |

**Response `200 OK`:**
```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "event_id": 1,
  "quantity": 2,
  "status": "PENDING",
  "created_at": "2025-05-04T13:00:00+00:00",
  "expires_at": "2025-05-04T13:10:00+00:00"
}
```

**Response `404 Not Found`:**
```json
{ "error": "Not found" }
```

---

### `POST /reservations/<reservation_id>/confirm`

Confirma uma reserva após o pagamento ser aprovado. Move o status de `PENDING` para `CONFIRMED` e decrementa `pending_tickets`.

**Autenticação:** `X-Internal-Key` obrigatório

**Parâmetros de rota:**
| Parâmetro | Tipo | Descrição |
|---|---|---|
| `reservation_id` | string (UUID) | ID da reserva |

**Request Body:** Nenhum

**Response `200 OK`:**
```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "event_id": 1,
  "quantity": 2,
  "status": "CONFIRMED",
  "created_at": "2025-05-04T13:00:00+00:00",
  "expires_at": "2025-05-04T13:10:00+00:00"
}
```

**Response `404 Not Found`:**
```json
{ "error": "Reservation not found" }
```

**Response `409 Conflict`** (reserva não está em estado `PENDING`):
```json
{ "error": "Cannot confirm reservation in state 'CONFIRMED'." }
```

---

### `POST /reservations/<reservation_id>/cancel`

Cancela uma reserva e devolve os ingressos ao pool disponível. Aceita reservas nos estados `PENDING` ou `EXPIRED`.

**Autenticação:** `X-Internal-Key` obrigatório

**Parâmetros de rota:**
| Parâmetro | Tipo | Descrição |
|---|---|---|
| `reservation_id` | string (UUID) | ID da reserva |

**Request Body:** Nenhum

**Response `200 OK`:**
```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "event_id": 1,
  "quantity": 2,
  "status": "CANCELLED",
  "created_at": "2025-05-04T13:00:00+00:00",
  "expires_at": "2025-05-04T13:10:00+00:00"
}
```

**Response `404 Not Found`:**
```json
{ "error": "Reservation not found" }
```

**Response `409 Conflict`** (estado inválido para cancelamento):
```json
{ "error": "Cannot cancel reservation in state 'CONFIRMED'." }
```

---

## Estados de uma Reserva

```
PENDING → CONFIRMED  (pagamento aprovado — via /confirm)
PENDING → CANCELLED  (pagamento falhou — via /cancel)
PENDING → EXPIRED    (job de expiração após TTL de 10 minutos)
EXPIRED → CANCELLED  (via /cancel)
```

## Sumário dos Endpoints

| Método | Rota | Auth | Descrição |
|---|---|---|---|
| `GET` | `/events/` | Público | Lista todos os eventos ativos |
| `GET` | `/events/<id>` | Público | Detalhe de um evento |
| `POST` | `/events/<id>/reserve` | `X-Internal-Key` | Reserva atômica de N ingressos |
| `GET` | `/reservations/<id>` | `X-Internal-Key` | Consulta status de uma reserva |
| `POST` | `/reservations/<id>/confirm` | `X-Internal-Key` | Confirma reserva após pagamento |
| `POST` | `/reservations/<id>/cancel` | `X-Internal-Key` | Cancela reserva e devolve estoque |

## Testes

```bash
pytest
pytest --cov=app        # com cobertura
```
