from apscheduler.schedulers.background import BackgroundScheduler


def start_scheduler(app):
    scheduler = BackgroundScheduler()

    def job():
        with app.app_context():
            from .services import expire_pending_reservations
            count = expire_pending_reservations()
            if count:
                app.logger.info("Expired %d pending reservations.", count)

    scheduler.add_job(job, "interval", minutes=1, id="expire_reservations")
    scheduler.start()
