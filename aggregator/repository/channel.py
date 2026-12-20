from typing import Any

from aggregator.connection import Connection, Row
from aggregator.repository.category import CategoryRepository
from rss.model import Cloud, FeedChannel, Image, TextInput

_GROUPS = {
    "cloud": ("domain", "port", "path", "register_procedure", "protocol"),
    "image": ("url", "title", "link", "description", "width", "height"),
    "text_input": ("title", "description", "name", "link"),
}

_SCALARS = (
    "title",
    "link",
    "description",
    "language",
    "copyright",
    "managing_editor",
    "webmaster",
    "generator",
    "docs",
    "rating",
    "ttl",
    "skip_hours",
    "skip_days",
    "pub_date",
    "last_build_date",
)

COLUMNS = (
    *_SCALARS,
    *(f"{group}_{field}" for group, fields in _GROUPS.items() for field in fields),
)


def to_row(channel: FeedChannel) -> dict[str, Any]:
    """Flattens a channel into the columns of the channel table (no items/categories)."""
    row: dict[str, Any] = {column: getattr(channel, column) for column in _SCALARS}
    for group, fields in _GROUPS.items():
        value = getattr(channel, group)
        for field in fields:
            row[f"{group}_{field}"] = getattr(value, field) if value else None
    return row


def _group(row: Row, group: str, cls: type) -> Any:
    values = {field: row[f"{group}_{field}"] for field in _GROUPS[group]}
    if all(value is None for value in values.values()):
        return None
    return cls(**values)


def from_row(row: Row, categories: set, items: dict | None = None) -> FeedChannel:
    return FeedChannel(
        **{column: row[column] for column in _SCALARS},
        cloud=_group(row, "cloud", Cloud),
        image=_group(row, "image", Image),
        text_input=_group(row, "text_input", TextInput),
        categories=categories,
        items=items or {},
    )


class ChannelRepository:
    def __init__(self, connection: Connection):
        self.connection = connection
        self.category = CategoryRepository(connection)

    def upsert(self, subscription_id: int, channel: FeedChannel):
        """Saves the channel data (not its items) replacing what was stored."""
        row = to_row(channel)
        columns = ", ".join(row)
        placeholders = ", ".join(f":{column}" for column in row)
        updates = ", ".join(f"{column} = excluded.{column}" for column in row)

        with self.connection.transaction():
            self.connection.execute(
                f"""
                INSERT INTO channel (subscription_id, {columns})
                VALUES (:subscription_id, {placeholders})
                ON CONFLICT (subscription_id) DO UPDATE SET {updates}
                """,
                {"subscription_id": subscription_id, **row},
            )
            self.category.set_for_channel(subscription_id, channel.categories or ())

    def get(self, subscription_id: int) -> FeedChannel | None:
        """The channel without its items (see ItemRepository)."""
        row = self.connection.fetch_one(
            "SELECT * FROM channel WHERE subscription_id = ?", (subscription_id,)
        )
        if row is None:
            return None
        return from_row(row, self.category.of_channel(subscription_id))
