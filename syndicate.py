from pathlib import Path

from aggregator.service import FeedService

DB_FOLDER = Path.home().joinpath("syndicate")
DB_FILE = DB_FOLDER.joinpath("syndicate.db")


def open_feed_service() -> FeedService:
    DB_FOLDER.mkdir(exist_ok=True)
    return FeedService(DB_FILE)
