from datetime import datetime, timezone
from decimal import Decimal
from .models import Event
from .extensions import db


def seed_events():
    if Event.query.count() > 0:
        print("Eventos já existem, pulando seed.")
        return

    events = [
        Event(
            name="Workshop de Inteligência Artificial",
            description="Aprenda os fundamentos de IA com especialistas da área.",
            venue="Auditório Central Tech",
            event_date=datetime(2026, 9, 20, 9, 0, tzinfo=timezone.utc),
            ticket_price=Decimal("80.00"),
            total_tickets=20,
            available_tickets=20,
            pending_tickets=0,
            is_active=True,
        ),
        Event(
            name="Show de Jazz no Parque",
            description="Uma noite relaxante com os melhores músicos locais.",
            venue="Parque Central",
            event_date=datetime(2026, 6, 10, 19, 30, tzinfo=timezone.utc),
            ticket_price=Decimal("45.50"),
            total_tickets=40,
            available_tickets=40,
            pending_tickets=0,
            is_active=True,
        ),
        Event(
            name="Festival de Tecnologia 2026",
            description="Um grande festival focado em inovação e o futuro do desenvolvimento.",
            venue="Centro de Convenções Tech",
            event_date=datetime(2026, 8, 15, 14, 0, tzinfo=timezone.utc),
            ticket_price=Decimal("150.00"),
            total_tickets=90,
            available_tickets=90,
            pending_tickets=0,
            is_active=True,
        ),
    ]

    db.session.add_all(events)
    db.session.commit()
    print(f"✅ {len(events)} eventos inseridos com sucesso!")


def undo_events():
    db.session.execute(db.delete(Event))
    db.session.commit()
    print("🗑️  Seeds removidos!")