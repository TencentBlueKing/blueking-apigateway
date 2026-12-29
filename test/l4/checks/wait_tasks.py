"""Check the single L4 worker and its Redis broker, including delayed tasks."""

from time import monotonic, sleep

import django
from redis import Redis


def main():
    django.setup()

    from apigateway.apigateway import celery_app

    broker = Redis.from_url(celery_app.conf.broker_url)
    deadline = monotonic() + 190
    # A scheduled task may become active between separate inspect replies.
    idle = False
    while True:
        inspector = celery_app.control.inspect(timeout=1)
        counts = {}
        for state in ("scheduled", "reserved", "active"):
            response = getattr(inspector, state)()
            if not response or len(response) != 1:
                raise RuntimeError(f"Expected one worker reply for {state}")
            counts[state] = len(next(iter(response.values())))
        counts["queued"] = broker.llen(celery_app.conf.task_default_queue)
        counts["unacked"] = broker.hlen("unacked")
        counts["unacked_index"] = broker.zcard("unacked_index")
        print("Celery tasks", counts)
        empty = not any(counts.values())
        if idle and empty:
            break
        idle = empty
        if monotonic() >= deadline:
            raise TimeoutError("Celery tasks did not drain")
        sleep(3)


if __name__ == "__main__":
    main()
