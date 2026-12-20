"""Entities of the application side (what the user owns), wrapping the feed data."""

from dataclasses import dataclass
from datetime import datetime

from rss.model import FeedItem


@dataclass
class Subscription:
    id: int
    feed_url: str
    title: str  # from the feed (channel.title)
    display_name: str | None
    folder: str | None
    etag: str | None
    last_modified: str | None
    last_fetched_at: datetime | None
    created_at: datetime

    @property
    def name(self) -> str:
        return self.display_name or self.title


@dataclass
class Item:
    id: int
    channel_id: int  # same as the Subscription.id
    feed_item: FeedItem
    read: bool = False
    read_at: datetime | None = None
    starred: bool = False
