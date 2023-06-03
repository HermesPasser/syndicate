import unittest
from collections.abc import Sequence
from datetime import datetime

from rss.model import FeedChannel, FeedItem
from rss.parser.tests.test_document import *
from rss.parser.tests.test_item import *
from syndicate import ChannelList, FeedError, uuid_from_url


def make_item(
    title: str, link: str, description: str = "", pub_date: datetime | None = None
) -> FeedItem:
    return FeedItem(
        title=title,
        description=description,
        link=link,
        author=None,
        comments=None,
        guid=(link, True),
        source=None,
        pub_date=pub_date,
        enclosure=None,
        categories=set(),
        errors=[],
    )


def make_channel(
    title: str, link: str, items: Sequence[FeedItem] = ()
) -> FeedChannel:
    return FeedChannel(
        title=title,
        link=link,
        description="",
        items={item.link: item for item in items},
        language=None,
        copyright=None,
        managing_editor=None,
        webmaster=None,
        generator=None,
        docs=None,
        ttl=None,
        skip_hours=None,
        skip_days=None,
        cloud=None,
        pub_date=None,
        last_build_date=None,
        categories=set(),
        image=None,
        text_input=None,
        rating=None,
    )
class ChannelListTest(unittest.TestCase):
    feed: ChannelList

    def setUp(self):
        self.feed = ChannelList(":memory:")
        self.feed.open()

    def tearDown(self):
        self.feed.close()

    def add_channel(self, name: str, url: str, items: Sequence[FeedItem] = (), notify=False):
        # The channel title is the key used by the DAOs, so it must match the
        # display name (see ChannelList.get_feed)
        return self.feed.add_channel(
            name, url, make_channel(name, "https://site.example", items), notify
        )

    def test_add_channel(self):
        test_url = "test url"
        ch_id = self.add_channel("test channel", test_url)

        self.assertEqual(ch_id, uuid_from_url(test_url))
        self.assertTrue(self.feed.channel_exists(ch_id))
        self.assertEqual(self.feed.channel_id_and_title, [(ch_id, "test channel")])
        self.assertEqual(self.feed.channel_links, [test_url])

    def test_add_channel_not_exists(self):
        self.add_channel("test channel", "test url")

        ch_id = uuid_from_url("anothertest url")
        self.assertFalse(self.feed.channel_exists(ch_id))

    def test_add_channel_twice_raises(self):
        self.add_channel("test channel", "test url")

        with self.assertRaises(FeedError):
            self.add_channel("test channel", "test url")

    def test_add_item(self):
        date = datetime(2024, 1, 2, 3, 4, 5)
        ch_id = self.add_channel(
            "test channel",
            "test url",
            [make_item("item1", "link", "content1", pub_date=date)],
        )

        items = self.feed.get_feed(ch_id)

        self.assertEqual(len(items), 1)
        item = items[0]
        self.assertFalse(item.read)
        self.assertEqual(item.item.title, "item1")
        self.assertEqual(item.item.description, "content1")
        self.assertEqual(item.item.link, "link")
        self.assertEqual(item.item.guid, ("link", True))
        self.assertEqual(item.item.pub_date, date)

    def test_mark_item_as_read(self):
        ch_id = self.add_channel(
            "test channel", "test url", [make_item("item1", "link", "content1")]
        )

        [item] = self.feed.get_feed(ch_id)
        self.feed.mark_feed_item_as(item, True)
        self.assertTrue(item.read)

        # Persisted, not only changed in memory
        [reloaded] = self.feed.get_feed(ch_id)
        self.assertTrue(reloaded.read)

        self.feed.mark_feed_item_as(reloaded, False)
        [reloaded] = self.feed.get_feed(ch_id)
        self.assertFalse(reloaded.read)

    def test_subscribe(self):
        received = []
        self.feed.subscribe(received.append)

        self.add_channel(
            "test channel",
            "test url",
            [make_item("item1", "link1"), make_item("item2", "link2")],
            notify=True,
        )

        self.assertEqual(sorted(item.title for item in received), ["item1", "item2"])

    def test_subscribe_without_notify(self):
        received = []
        self.feed.subscribe(received.append)

        self.add_channel("test channel", "test url", [make_item("item1", "link1")])

        self.assertEqual(received, [])

    def test_multiple_channels_with_items(self):
        ch1_id = self.add_channel(
            "test channel",
            "test url",
            [make_item("ch1 item1", "1"), make_item("ch1 item2", "2")],
        )
        ch2_id = self.add_channel(
            "test channel2", "test url2", [make_item("ch2 item1", "3")]
        )

        ch1_items = {item.item.link: item for item in self.feed.get_feed(ch1_id)}
        ch2_items = {item.item.link: item for item in self.feed.get_feed(ch2_id)}

        self.assertEqual(ch1_items.keys(), {"1", "2"})
        self.assertEqual(ch2_items.keys(), {"3"})
        self.assertEqual(ch1_items["2"].item.title, "ch1 item2")

    def test_in_memory_databases_are_isolated(self):
        # Regression: the DAOs used to ignore the db file and always write
        # to the user database (~/syndicate/syndicate.db)
        self.add_channel("test channel", "test url")

        other = ChannelList(":memory:")
        other.open()
        try:
            self.assertIsNone(other.channel.get("test channel"))
            self.assertIsNotNone(self.feed.channel.get("test channel"))
        finally:
            other.close()


if __name__ == "__main__":
    unittest.main()
