from collections.abc import Callable
from os import PathLike

from aggregator.connection import Connection
from aggregator.fetch import fetch_rss
from aggregator.model import Item, Subscription
from aggregator.repository.category import CategoryRepository
from aggregator.repository.channel import ChannelRepository
from aggregator.repository.item import ItemRepository
from aggregator.repository.item_state import ItemStateRepository
from aggregator.repository.subscription import SubscriptionRepository
from aggregator.schema import migrate
from rss.model import FeedChannel, FeedItem
from rss.parser import RssParser


class FeedError(Exception):
    pass


class SubscriptionExistsError(FeedError):
    pass


class SubscriptionNotFoundError(FeedError):
    pass


class FeedService:
    """The public API"""

    def __init__(
        self,
        db_file: str | PathLike[str] = ":memory:",
        fetch: Callable[[str], str] = fetch_rss,
    ):
        self.connection = Connection(str(db_file))
        migrate(self.connection)
        self._fetch = fetch
        self._callbacks: list[Callable[[FeedItem], None]] = []

        self.subscription = SubscriptionRepository(self.connection)
        self.channel = ChannelRepository(self.connection)
        self.item = ItemRepository(self.connection)
        self.item_state = ItemStateRepository(self.connection)
        self.category = CategoryRepository(self.connection)

    def close(self):
        self.connection.close()

    # Notifications

    def subscribe(self, callback: Callable[[FeedItem], None]):
        """Calls `callback` for each new item found by add_subscription/refresh."""
        self._callbacks.append(callback)

    def _notify(self, items: list[Item]):
        for item in items:
            for callback in self._callbacks:
                callback(item.feed_item)

    # Subscriptions

    def subscriptions(self) -> list[Subscription]:
        return self.subscription.list()

    def get_subscription(self, subscription_id: int) -> Subscription:
        subscription = self.subscription.get(subscription_id)
        if subscription is None:
            raise SubscriptionNotFoundError(f"Subscription {subscription_id} not found")
        return subscription

    def find_subscription(self, identifier: str) -> Subscription:
        """By feed url, display name or channel title."""
        subscription = self.subscription.find(identifier)
        if subscription is None:
            raise SubscriptionNotFoundError(f'Channel "{identifier}" not found')
        return subscription

    def add_subscription(
        self,
        feed_url: str,
        display_name: str | None = None,
        xml: str | None = None,
        notify=False,
    ) -> Subscription:
        """Subscribes to a feed and stores its items.

        `xml` avoids fetching the feed again when the caller already has it.
        """
        if self.subscription.exists(feed_url):
            raise SubscriptionExistsError(f'Already subscribed to "{feed_url}"')

        channel = RssParser(xml if xml is not None else self._fetch(feed_url)).parse()
        if display_name == channel.title:
            display_name = None

        with self.connection.transaction():
            subscription_id = self.subscription.insert(feed_url, display_name)
            new_items = self._store(subscription_id, channel)

        if notify:
            self._notify(new_items)
        return self.get_subscription(subscription_id)

    def rename(self, subscription: Subscription, display_name: str | None):
        """Changes the name shown to the user; None goes back to the feed title."""
        if display_name == subscription.title:
            display_name = None
        self.subscription.rename(subscription.id, display_name)
        subscription.display_name = display_name

    def remove(self, subscription: Subscription):
        with self.connection.transaction():
            self.subscription.delete(subscription.id)
            self.category.delete_orphans()

    # Feed data

    def _store(self, subscription_id: int, channel: FeedChannel) -> list[Item]:
        with self.connection.transaction():
            self.channel.upsert(subscription_id, channel)
            new_items = self.item.upsert_many(subscription_id, channel.items.values())
            self.subscription.mark_fetched(subscription_id)
        return new_items

    def refresh(self, subscription: Subscription, xml: str | None = None) -> list[Item]:
        """Fetches the feed again and returns the items not seen before.

        Items that are no longer in the feed are kept.
        """
        xml = xml if xml is not None else self._fetch(subscription.feed_url)
        new_items = self._store(subscription.id, RssParser(xml).parse())
        self._notify(new_items)
        return new_items

    def refresh_all(self) -> list[tuple[Subscription, list[Item] | Exception]]:
        """Refreshes every subscription; one failing feed doesn't stop the others."""
        results: list[tuple[Subscription, list[Item] | Exception]] = []
        for subscription in self.subscriptions():
            try:
                results.append((subscription, self.refresh(subscription)))
            except Exception as error:  # noqa: BLE001 - reported to the caller
                results.append((subscription, error))
        return results

    def get_channel(self, subscription: Subscription) -> FeedChannel:
        channel = self.channel.get(subscription.id)
        assert channel is not None  # a subscription always has its channel
        return channel

    # Items

    def items(
        self, subscription_id: int, only_unread=False, limit: int | None = None
    ) -> list[Item]:
        return self.item.list(subscription_id, only_unread, limit)

    def mark(self, item: Item, read: bool):
        item.read_at = self.item_state.mark(item.id, read)
        item.read = read

    def mark_all(self, subscription: Subscription, read=True):
        self.item_state.mark_channel(subscription.id, read)

    def star(self, item: Item, starred: bool):
        self.item_state.star(item.id, starred)
        item.starred = starred
