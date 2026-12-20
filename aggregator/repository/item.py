import hashlib
from collections.abc import Iterable
from typing import Any

from aggregator.connection import Connection, Row
from aggregator.model import Item
from aggregator.repository.category import CategoryRepository
from rss.model import Enclosure, FeedItem

_SCALARS = ("title", "description", "link", "author", "comments", "pub_date")

COLUMNS = (
    *_SCALARS,
    "guid",
    "guid_is_permalink",
    "source_name",
    "source_url",
    "enclosure_url",
    "enclosure_type",
    "enclosure_length",
)


def dedup_key(item: FeedItem) -> str:
    """Identifies an item inside its channel across refreshes."""
    if item.guid and item.guid[0]:
        return item.guid[0]
    if item.link:
        return item.link
    digest = hashlib.sha256(f"{item.title}\0{item.description}".encode()).hexdigest()
    return f"sha256:{digest}"


def to_row(item: FeedItem) -> dict[str, Any]:
    row: dict[str, Any] = {column: getattr(item, column) for column in _SCALARS}
    guid, is_permalink = item.guid or (None, None)
    source_name, source_url = item.source or (None, None)
    enclosure = item.enclosure
    row.update(
        guid=guid,
        guid_is_permalink=is_permalink,
        source_name=source_name,
        source_url=source_url,
        enclosure_url=enclosure.url if enclosure else None,
        enclosure_type=enclosure.mime_type if enclosure else None,
        enclosure_length=enclosure.length if enclosure else None,
    )
    return row


def from_row(row: Row, categories: set) -> FeedItem:
    guid = None
    if row["guid"] is not None:
        guid = (row["guid"], bool(row["guid_is_permalink"]))

    source = None
    source_name: str | None = row["source_name"]
    if source_name is not None:
        # The parser always gives the url, "" when the attribute is absent
        source = (source_name, row["source_url"] or "")

    enclosure = None
    if any(row[f"enclosure_{field}"] is not None for field in ("url", "type", "length")):
        enclosure = Enclosure(
            url=row["enclosure_url"],
            mime_type=row["enclosure_type"],
            length=row["enclosure_length"],
        )

    return FeedItem(
        **{column: row[column] for column in _SCALARS},
        guid=guid,
        source=source,
        enclosure=enclosure,
        categories=categories,
        errors=[],  # parser diagnostics, not part of the feed
    )


class ItemRepository:
    def __init__(self, connection: Connection):
        self.connection = connection
        self.category = CategoryRepository(connection)

    def upsert_many(self, channel_id: int, items: Iterable[FeedItem]) -> list[Item]:
        """Saves the items of a channel, updating the ones already stored.

        Returns only the items that were not stored before.
        """
        existing = {
            row["dedup_key"]: row["id"]
            for row in self.connection.fetch_all(
                "SELECT id, dedup_key FROM item WHERE channel_id = ?", (channel_id,)
            )
        }
        columns = ", ".join(COLUMNS)
        placeholders = ", ".join(f":{column}" for column in COLUMNS)
        updates = ", ".join(f"{column} = :{column}" for column in COLUMNS)

        new_items = []
        with self.connection.transaction():
            for feed_item in items:
                key = dedup_key(feed_item)
                row = to_row(feed_item)

                if key in existing:
                    item_id = existing[key]
                    self.connection.execute(
                        f"UPDATE item SET {updates} WHERE id = :id", {"id": item_id, **row}
                    )
                else:
                    cursor = self.connection.execute(
                        f"""
                        INSERT INTO item (channel_id, dedup_key, {columns})
                        VALUES (:channel_id, :dedup_key, {placeholders})
                        """,
                        {"channel_id": channel_id, "dedup_key": key, **row},
                    )
                    item_id = cursor.lastrowid
                    assert item_id is not None
                    existing[key] = item_id
                    new_items.append(Item(item_id, channel_id, feed_item))

                self.category.set_for_item(item_id, feed_item.categories or ())

        return new_items

    def list(
        self, channel_id: int, only_unread=False, limit: int | None = None
    ) -> list[Item]:
        """Items of a channel with their state, newest first."""
        query = """
            SELECT item.*,
                   COALESCE(item_state.read, 0) AS state_read,
                   item_state.read_at AS state_read_at,
                   COALESCE(item_state.starred, 0) AS state_starred
            FROM item
            LEFT JOIN item_state ON item_state.item_id = item.id
            WHERE item.channel_id = :channel_id
        """
        if only_unread:
            query += " AND COALESCE(item_state.read, 0) = 0"
        query += " ORDER BY datetime(item.pub_date) DESC NULLS LAST, item.id DESC"
        if limit is not None:
            query += " LIMIT :limit"

        rows = self.connection.fetch_all(query, {"channel_id": channel_id, "limit": limit})
        categories = self.category.of_items(row["id"] for row in rows)
        return [self._build(row, categories[row["id"]]) for row in rows]

    def get(self, item_id: int) -> Item | None:
        row = self.connection.fetch_one(
            """
            SELECT item.*,
                   COALESCE(item_state.read, 0) AS state_read,
                   item_state.read_at AS state_read_at,
                   COALESCE(item_state.starred, 0) AS state_starred
            FROM item
            LEFT JOIN item_state ON item_state.item_id = item.id
            WHERE item.id = ?
            """,
            (item_id,),
        )
        if row is None:
            return None
        return self._build(row, self.category.of_items([item_id])[item_id])

    @staticmethod
    def _build(row: Row, categories: set) -> Item:
        return Item(
            id=row["id"],
            channel_id=row["channel_id"],
            feed_item=from_row(row, categories),
            read=bool(row["state_read"]),
            read_at=row["state_read_at"],
            starred=bool(row["state_starred"]),
        )
