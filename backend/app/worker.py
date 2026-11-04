"""运行方式：python -m app.worker；与API独立进程，数据库是唯一任务状态源。"""

import argparse
import logging
import time

from sqlalchemy.exc import SQLAlchemyError

from app.db import SessionLocal, engine
from app.services.ai_runs import worker_once as ai_worker_once
from app.services.embeddings import worker_once as embedding_worker_once
from app.services.knowledge import worker_once


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    try:
        while True:
            try:
                knowledge_worked = worker_once(SessionLocal)
                ai_worked = ai_worker_once(SessionLocal)
                embedding_worked = embedding_worker_once(SessionLocal)
                worked = knowledge_worked or ai_worked or embedding_worked
            except SQLAlchemyError:
                logging.warning("数据库暂不可用，worker稍后重试")
                worked = False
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
