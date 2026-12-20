from collections.abc import Iterable

from aggregator.connection import Connection
from rss.model import Category


class CategoryRepository:
    def __init__(self, connection: Connection):
        self.connection = connection

    def _ensure(self, categories: Iterable[Category]) -> list[int]:
        ids = []
        for category in categories:
            domain = category.domain or ""
            self.connection.execute(
                "INSERT INTO category (domain, name) VALUES (?, ?) ON CONFLICT DO NOTHING",
                (domain, category.name),
            )
            row = self.connection.fetch_one(
                "SELECT id FROM category WHERE domain = ? AND name = ?",
                (domain, category.name),
            )
            assert row is not None
            ids.append(row["id"])
        return ids

    def set_for_channel(self, channel_id: int, categories: Iterable[Category]):
        with self.connection.transaction():
            self.connection.execute(
                "DELETE FROM channel_category WHERE channel_id = ?", (channel_id,)
            )
            self.connection.execut_emany(
                "INSERT INTO channel_category (channel_id, category_id) VALUES (?, ?)",
                ((channel_id, category_id) for category_id in self._ensure(categories)),
            )

    def set_for_item(self, item_id: int, categories: Iterable[Category]):
        with self.connection.transaction():
            self.connection.execute(
                "DELETE FROM item_category WHERE item_id = ?", (item_id,)
            )
            self.connection.execut_emany(
                "INSERT INTO item_category (item_id, category_id) VALUES (?, ?)",
                ((item_id, category_id) for category_id in self._ensure(categories)),
            )

    def of_channel(self, channel_id: int) -> set[Category]:
        rows = self.connection.fetch_all(
            """
            SELECT domain, name FROM category
            JOIN channel_category ON channel_category.category_id = category.id
            WHERE channel_category.channel_id = ?
            """,
            (channel_id,),
        )
        return {self._build(row) for row in rows}

    def of_items(self, item_ids: Iterable[int]) -> dict[int, set[Category]]:
        """Categories of each item, in one query."""
        ids = list(item_ids)
        result: dict[int, set[Category]] = {item_id: set() for item_id in ids}
        if not ids:
            return result

        placeholders = ",".join("?" * len(ids))
        rows = self.connection.fetch_all(
            f"""
            SELECT item_category.item_id, domain, name FROM category
            JOIN item_category ON item_category.category_id = category.id
            WHERE item_category.item_id IN ({placeholders})
            """,
            tuple(ids),
        )
        for row in rows:
            result[row["item_id"]].add(self._build(row))
        return result

    def delete_orphans(self):
        self.connection.execute(
            """
            DELETE FROM category
            WHERE id NOT IN (SELECT category_id FROM channel_category)
              AND id NOT IN (SELECT category_id FROM item_category)
            """
        )

    @staticmethod
    def _build(row: dict) -> Category:
        # The parser gives None when there is no domain attribute
        return Category(domain=row["domain"] or None, name=row["name"])
