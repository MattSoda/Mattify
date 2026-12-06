import asyncio

from arq.worker import run_worker

from app.workers.jobs import WorkerSettings


def main() -> None:
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    run_worker(WorkerSettings)


if __name__ == "__main__":
    main()
