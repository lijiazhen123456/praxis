"""运行方式：python -m app.worker；与API独立进程，数据库是唯一任务状态源。"""

import argparse
import logging
import time

from sqlalchemy.exc import SQLAlchemyError

from app.db import BackgroundSession, engine
from app.services.ai_runs import worker_once as ai_worker_once
from app.services.embeddings import worker_once as embedding_worker_once
from app.services.knowledge import worker_once
from app.services.recruitment import worker_once as recruitment_worker
from app.services.search_runs import worker_once as search_worker_once


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true")
    workers = {
        "documents": worker_once,
        "chat": ai_worker_once,
        "embeddings": embedding_worker_once,
        "search": search_worker_once,
        "recruitment": recruitment_worker,
    }
    parser.add_argument("--queue", choices=["all", *workers], default="all")
    args = parser.parse_args()
    selected = workers.items() if args.queue == "all" else [(args.queue, workers[args.queue])]
    try:
        while True:
            worked = False
            for queue, run in selected:
                start = time.perf_counter()
                try:
                    if run(BackgroundSession):
                        worked = True
                        logging.info(
                            "worker queue=%s elapsed_ms=%d",
                            queue,
                            (time.perf_counter() - start) * 1000,
                        )
                except SQLAlchemyError as exc:
                    logging.warning("worker queue=%s database_error=%s", queue, type(exc).__name__)
            if args.once:
                break
            if not worked:
                time.sleep(2)
    except KeyboardInterrupt:
        pass
    finally:
        engine.dispose()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()
