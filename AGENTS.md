# AGENTS.md — Catalog Service (Flask)

## Visão Geral
Serviço responsável por armazenar informações dos eventos e controlar o estoque de ingressos.
É a **única fonte da verdade** para disponibilidade de ingressos. Nenhum outro serviço deve manipular
o estoque diretamente — toda operação passa obrigatoriamente por este serviço.

## Stack
- **Runtime**: Python 3.11+
- **Framework**: Flask 3.x
- **Banco de dados**: PostgreSQL 15 (via SQLAlchemy + psycopg2)
- **Migrações**: Flask-Migrate (Alembic)
- **Testes**: pytest + pytest-flask

## Estrutura de Arquivos
```
catalog-service/
├── app/
│   ├── __init__.py          # App factory (create_app)
│   ├── models.py            # SQLAlchemy models: Event, Reservation
│   ├── routes.py            # Blueprints e endpoints REST
│   ├── services.py          # Lógica de negócio (reserva atômica)
│   └── exceptions.py        # Exceções de domínio customizadas
├── tests/
│   ├── conftest.py
│   └── test_routes.py
├── migrations/              # Gerado pelo Flask-Migrate
├── AGENTS.md
├── requirements.txt
├── .env.example
└── run.py
```

## Endpoints da API

| Método | Rota                         | Descrição                                  |
|--------|------------------------------|--------------------------------------------|
| GET    | `/events`                    | Lista todos os eventos ativos              |
| GET    | `/events/<id>`               | Detalhe de um evento                       |
| POST   | `/events/<id>/reserve`       | **Reserva atômica** de N ingressos         |
| POST   | `/reservations/<id>/confirm` | Confirma reserva após pagamento aprovado   |
| POST   | `/reservations/<id>/cancel`  | Cancela reserva e devolve estoque          |
| GET    | `/reservations/<id>`         | Consulta status de uma reserva             |

## Regras de Negócio Críticas

### Reserva Atômica (NÃO alterar sem revisão cuidadosa)
A reserva usa UPDATE atômico no banco para evitar race conditions:
```sql
UPDATE events
SET available_tickets = available_tickets - :qty,
    pending_tickets   = pending_tickets   + :qty
WHERE id = :id
  AND available_tickets >= :qty
RETURNING id, available_tickets;
```
- Se nenhuma linha for afetada → estoque insuficiente → HTTP 409.
- **Jamais** separar em SELECT + UPDATE: isso abre janela para overselling.

### Estados de uma Reserva
```
PENDING → CONFIRMED  (pagamento aprovado)
PENDING → CANCELLED  (pagamento falhou ou timeout)
PENDING → EXPIRED    (job de expiração após TTL)
```

### Expiração de Reservas
- TTL padrão: **10 minutos**.
- Um job (APScheduler ou Celery Beat) varre reservas PENDING expiradas e as cancela,
  devolvendo `available_tickets` e zerando `pending_tickets`.

## Variáveis de Ambiente
```
DATABASE_URL=postgresql://user:pass@localhost:5432/catalog
SECRET_KEY=change-me
RESERVATION_TTL_MINUTES=10
INTERNAL_API_KEY=shared-secret-with-sales-service
```

## Como Rodar Localmente
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # ajuste as vars
flask db upgrade
flask run --port 5001
```

## Orientações para o Agente de IA

- **Consistência primeiro**: qualquer alteração no fluxo de reserva deve preservar a atomicidade.
  Se precisar de mais de uma query SQL para reservar, use transações explícitas com `FOR UPDATE`.
- **Não adicione lógica de pagamento aqui.** Pagamento é responsabilidade do Sales Service.
- **Testes de concorrência**: ao modificar `services.py`, adicione testes que simulem
  múltiplos requests simultâneos para o mesmo evento.
- **Nunca exponha** `INTERNAL_API_KEY` em logs ou respostas de erro.
- Endpoints de mutação (`/reserve`, `/confirm`, `/cancel`) exigem o header
  `X-Internal-Key: <INTERNAL_API_KEY>` — apenas o Sales Service deve chamá-los.
- Endpoints de leitura (`/events`) são públicos (sem autenticação).
