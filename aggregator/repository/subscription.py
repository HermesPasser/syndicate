from datetime import UTC, datetime

from aggregator.connection import Connection, Row
from aggregator.model import Subscription

_SELECT = """
    SELECT subscription.*, channel.title AS title
    FROM subscription
    JOIN channel ON channel.subscription_id = subscription.id
"""


class SubscriptionRepository:
    def __init__(self, connection: Connection):
        self.connection = connection

    def insert(self, feed_url: str, display_name: str | None = None) -> int:
        cursor = self.connection.execute(
            "INSERT INTO subscription (feed_url, display_name, created_at) VALUES (?, ?, ?)",
            (feed_url, display_name, datetime.now(UTC)),
        )
        assert cursor.lastrowid is not None
        return cursor.lastrowid

    def exists(self, feed_url: str) -> bool:
        return (
            self.connection.fetch_one(
                "SELECT 1 FROM subscription WHERE feed_url = ?", (feed_url,)
            )
            is not None
        )

    def get(self, subscription_id: int) -> Subscription | None:
        row = self.connection.fetch_one(
            _SELECT + " WHERE subscription.id = ?", (subscription_id,)
        )
        return self._build(row) if row else None

    def find(self, identifier: str) -> Subscription | None:
        """By feed url, display name or channel title (in this order)."""
        row = self.connection.fetch_one(
            _SELECT
            + """
            WHERE subscription.feed_url = :id
               OR subscription.display_name = :id
               OR channel.title = :id
            ORDER BY subscription.feed_url = :id DESC,
                     subscription.display_name = :id DESC,
                     subscription.id
            LIMIT 1
            """,
            {"id": identifier},
        )
        return self._build(row) if row else None

    def list(self) -> list[Subscription]:
        rows = self.connection.fetch_all(
            _SELECT + " ORDER BY COALESCE(subscription.display_name, channel.title)"
        )
        return [self._build(row) for row in rows]

    def rename(self, subscription_id: int, display_name: str | None):
        self.connection.execute(
            "UPDATE subscription SET display_name = ? WHERE id = ?",
            (display_name, subscription_id),
        )

    def mark_fetched(self, subscription_id: int):
        self.connection.execute(
            "UPDATE subscription SET last_fetched_at = ? WHERE id = ?",
            (datetime.now(UTC), subscription_id),
        )

    def delete(self, subscription_id: int):
        # Cascades to the channel, its items, their state and category links
        self.connection.execute(
            "DELETE FROM subscription WHERE id = ?", (subscription_id,)
        )

    @staticmethod
    def _build(row: Row) -> Subscription:
        return Subscription(**row)
