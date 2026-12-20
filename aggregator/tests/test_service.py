import unittest
from collections.abc import Sequence

from aggregator.model import Subscription
from aggregator.service import (
    FeedService,
    SubscriptionExistsError,
    SubscriptionNotFoundError,
)
from aggregator.tests.factories import rss, rss_item
from rss.model import FeedItem
from rss.parser import RssParser


class FakeFetch:
    """Serves the feeds from a dict instead of the network."""

    def __init__(self):
        self.feeds: dict[str, str] = {}

    def __call__(self, url: str) -> str:
        if url not in self.feeds:
            raise ConnectionError(f"unreachable: {url}")
        return self.feeds[url]


class FeedServiceTest(unittest.TestCase):
    def setUp(self):
        self.fetch = FakeFetch()
        self.service = FeedService(":memory:", fetch=self.fetch)

    def tearDown(self):
        self.service.close()

    def add(
        self, url: str, guids: Sequence[str] = (), title="Channel", **kwargs
    ) -> Subscription:
        self.fetch.feeds[url] = rss(*(rss_item(guid) for guid in guids), title=title)
        return self.service.add_subscription(url, **kwargs)

    def guids(self, subscription: Subscription, only_unread=False) -> set[str]:
        return {
            item.feed_item.guid[0]
            for item in self.service.items(subscription.id, only_unread)
            if item.feed_item.guid
        }

    def test_add_subscription(self):
        subscription = self.add("https://a/feed", ["1", "2"], title="A")

        self.assertEqual(subscription.feed_url, "https://a/feed")
        self.assertEqual(subscription.name, "A")
        self.assertIsNotNone(subscription.last_fetched_at)
        self.assertEqual(self.service.subscriptions(), [subscription])
        self.assertEqual(self.guids(subscription), {"1", "2"})

    def test_add_subscription_twice_raises(self):
        self.add("https://a/feed")

        with self.assertRaises(SubscriptionExistsError):
            self.add("https://a/feed")

    def test_add_subscription_with_given_xml_does_not_fetch(self):
        subscription = self.service.add_subscription(
            "https://offline/feed", xml=rss(rss_item("1"))
        )

        self.assertEqual(self.guids(subscription), {"1"})

    def test_display_name(self):
        renamed = self.add("https://a/feed", title="A", display_name="My A")
        same_as_title = self.add("https://b/feed", title="B", display_name="B")

        self.assertEqual(renamed.name, "My A")
        self.assertIsNone(same_as_title.display_name)
        self.assertEqual(same_as_title.name, "B")

    def test_rename(self):
        subscription = self.add("https://a/feed", title="A")

        self.service.rename(subscription, "New name")
        self.assertEqual(self.service.get_subscription(subscription.id).name, "New name")

        self.service.rename(subscription, None)
        self.assertEqual(self.service.get_subscription(subscription.id).name, "A")

    def test_find_subscription(self):
        subscription = self.add("https://a/feed", title="A", display_name="My A")

        for identifier in ("https://a/feed", "My A", "A"):
            self.assertEqual(self.service.find_subscription(identifier), subscription)

        with self.assertRaises(SubscriptionNotFoundError):
            self.service.find_subscription("unknown")

    def test_mark_item_as_read(self):
        subscription = self.add("https://a/feed", ["1"])

        [item] = self.service.items(subscription.id)
        self.service.mark(item, True)
        self.assertTrue(item.read)
        self.assertIsNotNone(item.read_at)

        # Persisted, not only changed in memory
        [reloaded] = self.service.items(subscription.id)
        self.assertTrue(reloaded.read)
        self.assertIsNotNone(reloaded.read_at)

        self.service.mark(reloaded, False)
        [reloaded] = self.service.items(subscription.id)
        self.assertFalse(reloaded.read)
        self.assertIsNone(reloaded.read_at)

    def test_only_unread(self):
        subscription = self.add("https://a/feed", ["1", "2"])
        item = next(
            item
            for item in self.service.items(subscription.id)
            if item.feed_item.guid == ("1", False)
        )

        self.service.mark(item, True)

        self.assertEqual(self.guids(subscription, only_unread=True), {"2"})

    def test_mark_all(self):
        a = self.add("https://a/feed", ["1", "2"])
        b = self.add("https://b/feed", ["3"])

        self.service.mark_all(a)

        self.assertEqual(self.guids(a, only_unread=True), set())
        self.assertEqual(self.guids(b, only_unread=True), {"3"})

    def test_star(self):
        subscription = self.add("https://a/feed", ["1"])
        [item] = self.service.items(subscription.id)

        self.service.star(item, True)

        [reloaded] = self.service.items(subscription.id)
        self.assertTrue(reloaded.starred)
        self.assertFalse(reloaded.read)

    def test_subscribe(self):
        received: list[FeedItem] = []
        self.service.subscribe(received.append)

        self.add("https://a/feed", ["1", "2"], notify=True)

        self.assertEqual(sorted(item.title for item in received), ["1", "2"])

    def test_subscribe_without_notify(self):
        received: list[FeedItem] = []
        self.service.subscribe(received.append)

        self.add("https://a/feed", ["1"])

        self.assertEqual(received, [])

    def test_refresh_returns_and_notifies_only_new_items(self):
        subscription = self.add("https://a/feed", ["1"])
        received: list[FeedItem] = []
        self.service.subscribe(received.append)

        self.fetch.feeds["https://a/feed"] = rss(rss_item("1"), rss_item("2"))
        new_items = self.service.refresh(subscription)

        self.assertEqual([item.feed_item.title for item in new_items], ["2"])
        self.assertEqual([item.title for item in received], ["2"])

    def test_refresh_keeps_the_user_state_and_old_items(self):
        subscription = self.add("https://a/feed", ["1"])
        [item] = self.service.items(subscription.id)
        self.service.mark(item, True)

        # The feed edits item 1 and drops it out of the document later
        self.fetch.feeds["https://a/feed"] = rss(rss_item("1", title="Edited"))
        self.service.refresh(subscription)
        self.fetch.feeds["https://a/feed"] = rss(rss_item("2"))
        self.service.refresh(subscription)

        items = {item.feed_item.title: item for item in self.service.items(subscription.id)}
        self.assertEqual(items.keys(), {"Edited", "2"})
        self.assertTrue(items["Edited"].read)
        self.assertFalse(items["2"].read)

    def test_refresh_all_isolates_failures(self):
        a = self.add("https://a/feed", ["1"], title="A")
        b = self.add("https://b/feed", ["2"], title="B")
        self.fetch.feeds["https://a/feed"] = rss(rss_item("1"), rss_item("new"))
        del self.fetch.feeds["https://b/feed"]

        results = dict(
            (subscription.id, result) for subscription, result in self.service.refresh_all()
        )

        result_a = results[a.id]
        assert isinstance(result_a, list)
        self.assertEqual([item.feed_item.title for item in result_a], ["new"])
        self.assertIsInstance(results[b.id], ConnectionError)

    def test_multiple_channels_with_items(self):
        a = self.add("https://a/feed", ["1", "2"], title="A")
        b = self.add("https://b/feed", ["3"], title="B")

        self.assertEqual(self.guids(a), {"1", "2"})
        self.assertEqual(self.guids(b), {"3"})

    def test_same_guid_in_different_channels(self):
        a = self.add("https://a/feed", ["1"], title="A")
        b = self.add("https://b/feed", ["1"], title="B")
        [item_a] = self.service.items(a.id)

        self.service.mark(item_a, True)

        self.assertEqual(self.guids(b, only_unread=True), {"1"})

    def test_remove_deletes_everything_of_the_subscription(self):
        a = self.add("https://a/feed", ["1"], title="A")
        b = self.add("https://b/feed", ["2"], title="B")
        [item] = self.service.items(a.id)
        self.service.mark(item, True)

        self.service.remove(a)

        self.assertEqual(self.service.subscriptions(), [b])
        for table in ("channel", "item", "item_state"):
            row = self.service.connection.fetch_one(f"SELECT COUNT(*) AS total FROM {table}")
            assert row is not None
            self.assertEqual(row["total"], 1 if table != "item_state" else 0, table)

    def test_feed_round_trip_through_the_parser(self):
        xml = """
            <rss version="2.0">
                <channel>
                    <title>Full</title>
                    <link>https://site.example</link>
                    <description>Every element the parser knows</description>
                    <language>pt-br</language>
                    <copyright>Copyright</copyright>
                    <managingEditor>editor@site.example</managingEditor>
                    <webMaster>webmaster@site.example</webMaster>
                    <generator>Generator</generator>
                    <docs>https://www.rssboard.org/rss-specification</docs>
                    <rating>(PICS-1.1)</rating>
                    <ttl>60</ttl>
                    <skipHours><hour>5</hour></skipHours>
                    <pubDate>Mon, 06 May 2024 10:00:00 GMT</pubDate>
                    <lastBuildDate>Mon, 06 May 2024 11:00:00 -0300</lastBuildDate>
                    <category domain="https://taxonomy.example">News/Tech</category>
                    <cloud domain="rpc.site.example" port="80" path="/RPC2"
                           registerProcedure="pingMe" protocol="soap"/>
                    <image>
                        <url>https://site.example/logo.png</url>
                        <title>Logo</title>
                        <link>https://site.example</link>
                        <description>The logo</description>
                        <width>100</width>
                        <height>40</height>
                    </image>
                    <textinput>
                        <title>Search</title>
                        <description>Search the site</description>
                        <name>q</name>
                        <link>https://site.example/search</link>
                    </textinput>
                    <item>
                        <title>Item</title>
                        <link>https://site.example/item</link>
                        <description>Item description</description>
                        <author>author@site.example</author>
                        <comments>https://site.example/item#comments</comments>
                        <guid isPermaLink="false">urn:item</guid>
                        <source url="https://source.example/feed.xml">Source</source>
                        <pubDate>Mon, 06 May 2024 09:00:00 +0200</pubDate>
                        <enclosure url="https://site.example/item.mp3" length="123"
                                   type="audio/mpeg"/>
                        <category>Python</category>
                    </item>
                </channel>
            </rss>
        """
        parsed = RssParser(xml).parse()

        subscription = self.service.add_subscription("https://full/feed", xml=xml)

        self.assertEqual(self.service.get_channel(subscription), parsed._replace(items={}))
        [item] = self.service.items(subscription.id)
        self.assertEqual(item.feed_item, parsed.items["urn:item"])
