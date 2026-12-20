import unittest
from datetime import datetime

from aggregator.connection import Connection
from aggregator.repository import channel as channel_mapping
from aggregator.repository import item as item_mapping
from aggregator.repository.channel import ChannelRepository
from aggregator.repository.item import ItemRepository, dedup_key
from aggregator.repository.subscription import SubscriptionRepository
from aggregator.schema import migrate
from aggregator.tests.factories import full_channel, full_item, make_channel, make_item
from rss.model import Category, FeedChannel, FeedItem


class RepositoryTestCase(unittest.TestCase):
    def setUp(self):
        self.connection = Connection(":memory:")
        migrate(self.connection)
        self.subscriptions = SubscriptionRepository(self.connection)
        self.channels = ChannelRepository(self.connection)
        self.items = ItemRepository(self.connection)

    def tearDown(self):
        self.connection.close()

    def store_channel(self, channel: FeedChannel, url="https://site.example/feed") -> int:
        subscription_id = self.subscriptions.insert(url)
        self.channels.upsert(subscription_id, channel)
        return subscription_id


class MappingTest(unittest.TestCase):
    def test_every_channel_field_has_a_column(self):
        # The nested values are flattened in "<field>_<subfield>" columns
        nested = {"cloud", "image", "text_input"}
        stored_apart = {"items", "categories"}
        columns = set(channel_mapping.COLUMNS)

        for field in set(FeedChannel._fields) - nested - stored_apart:
            self.assertIn(field, columns)
        for field in nested:
            self.assertTrue(any(column.startswith(f"{field}_") for column in columns))

    def test_every_item_field_has_a_column(self):
        nested = {"guid", "source", "enclosure"}
        stored_apart = {"categories"}
        not_from_the_feed = {"errors"}
        columns = set(item_mapping.COLUMNS)

        for field in set(FeedItem._fields) - nested - stored_apart - not_from_the_feed:
            self.assertIn(field, columns)
        for field in nested:
            self.assertTrue(any(column.startswith(field) for column in columns))


class ChannelRepositoryTest(RepositoryTestCase):
    def test_round_trip_with_every_field(self):
        channel = full_channel()
        subscription_id = self.store_channel(channel)

        self.assertEqual(self.channels.get(subscription_id), channel._replace(items={}))

    def test_round_trip_with_only_required_fields(self):
        channel = make_channel("Minimal")
        subscription_id = self.store_channel(channel)

        self.assertEqual(self.channels.get(subscription_id), channel)

    def test_upsert_replaces_the_feed_data(self):
        subscription_id = self.store_channel(full_channel())
        updated = make_channel("Renamed by the feed")

        self.channels.upsert(subscription_id, updated)

        self.assertEqual(self.channels.get(subscription_id), updated)

    def test_get_unknown(self):
        self.assertIsNone(self.channels.get(42))


class ItemRepositoryTest(RepositoryTestCase):
    def setUp(self):
        super().setUp()
        self.channel_id = self.store_channel(make_channel("Channel"))

    def test_round_trip_with_every_field(self):
        item = full_item()
        [stored] = self.items.upsert_many(self.channel_id, [item])

        loaded = self.items.get(stored.id)

        assert loaded is not None
        self.assertEqual(loaded.feed_item, item)
        # Same instant and same offset
        loaded_date, original_date = loaded.feed_item.pub_date, item.pub_date
        assert loaded_date is not None and original_date is not None
        self.assertEqual(loaded_date.utcoffset(), original_date.utcoffset())
        self.assertFalse(loaded.read)
        self.assertFalse(loaded.starred)

    def test_round_trip_with_only_required_fields(self):
        item = make_item("Minimal", "https://site.example/minimal")
        [stored] = self.items.upsert_many(self.channel_id, [item])

        loaded = self.items.get(stored.id)

        assert loaded is not None
        self.assertEqual(loaded.feed_item, item)

    def test_categories_without_domain_are_not_duplicated(self):
        category = Category(domain=None, name="Python")
        first = make_item("1", "https://site.example/1")._replace(categories={category})
        second = make_item("2", "https://site.example/2")._replace(categories={category})

        self.items.upsert_many(self.channel_id, [first, second])

        row = self.connection.fetch_one("SELECT COUNT(*) AS total FROM category")
        assert row is not None
        self.assertEqual(row["total"], 1)

    def test_upsert_returns_only_new_items_and_updates_the_others(self):
        first = make_item("First", "https://site.example/1")
        self.items.upsert_many(self.channel_id, [first])

        edited = first._replace(title="First (edited)")
        second = make_item("Second", "https://site.example/2")
        new_items = self.items.upsert_many(self.channel_id, [edited, second])

        self.assertEqual([item.feed_item for item in new_items], [second])
        titles = {item.feed_item.title for item in self.items.list(self.channel_id)}
        self.assertEqual(titles, {"First (edited)", "Second"})

    def test_list_newest_first_with_undated_last(self):
        undated = make_item("Undated", "https://site.example/undated")
        old = make_item("Old", "https://site.example/old", pub_date=datetime(2020, 1, 1))
        new = make_item("New", "https://site.example/new", pub_date=datetime(2024, 1, 1))
        self.items.upsert_many(self.channel_id, [undated, old, new])

        titles = [item.feed_item.title for item in self.items.list(self.channel_id)]

        self.assertEqual(titles, ["New", "Old", "Undated"])

    def test_list_limit(self):
        self.items.upsert_many(
            self.channel_id,
            [make_item(str(n), f"https://site.example/{n}") for n in range(5)],
        )

        self.assertEqual(len(self.items.list(self.channel_id, limit=2)), 2)


class DedupKeyTest(unittest.TestCase):
    def test_uses_guid_first(self):
        item = make_item("t", "https://site.example/link")._replace(guid=("urn:1", False))
        self.assertEqual(dedup_key(item), "urn:1")

    def test_falls_back_to_link(self):
        item = make_item("t", "https://site.example/link")._replace(guid=None)
        self.assertEqual(dedup_key(item), "https://site.example/link")

    def test_falls_back_to_content_hash(self):
        item = make_item("t", "", "description")._replace(guid=("", False))
        other = make_item("t", "", "other description")._replace(guid=("", False))

        self.assertTrue(dedup_key(item).startswith("sha256:"))
        self.assertNotEqual(dedup_key(item), dedup_key(other))
