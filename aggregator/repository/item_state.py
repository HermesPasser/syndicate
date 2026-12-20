from datetime import UTC, datetime

from aggregator.connection import Connection


class ItemStateRepository:
    """What the user did with the items. An item without a row is unread."""

    def __init__(self, connection: Connection):
        self.connection = connection

    def mark(self, item_id: int, read: bool) -> datetime | None:
        """Returns the read_at saved."""
        read_at = datetime.now(UTC) if read else None
        self.connection.execute(
            """
            INSERT INTO item_state (item_id, read, read_at) VALUES (?, ?, ?)
            ON CONFLICT (item_id) DO UPDATE SET read = excluded.read, read_at = excluded.read_at
            """,
            (item_id, read, read_at),
        )
        return read_at

    def mark_channel(self, channel_id: int, read: bool):
        self.connection.execute(
            """
            INSERT INTO item_state (item_id, read, read_at)
            SELECT id, :read, :read_at FROM item WHERE channel_id = :channel_id
            ON CONFLICT (item_id) DO UPDATE SET read = excluded.read, read_at = excluded.read_at
            """,
            {
                "channel_id": channel_id,
                "read": read,
                "read_at": datetime.now(UTC) if read else None,
            },
        )

    def star(self, item_id: int, starred: bool):
        self.connection.execute(
            """
            INSERT INTO item_state (item_id, starred) VALUES (?, ?)
            ON CONFLICT (item_id) DO UPDATE SET starred = excluded.starred
            """,
            (item_id, starred),
        )
