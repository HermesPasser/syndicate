from collections.abc import Sequence
from datetime import UTC, datetime, timedelta, timezone

from rss.model import (
    Category,
    Cloud,
    Enclosure,
    FeedChannel,
    FeedItem,
    Image,
    TextInput,
)


def make_item(
    title: str, link: str, description: str = "", pub_date: datetime | None = None
) -> FeedItem:
    """An item with only the elements the parser always fills."""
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
    title: str, link: str = "https://site.example", items: Sequence[FeedItem] = ()
) -> FeedChannel:
    """A channel with only the required elements."""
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


def full_item() -> FeedItem:
    """An item with every element filled."""
    return FeedItem(
        title="Full item",
        description="<p>Full description</p>",
        link="https://site.example/full",
        author="author@site.example (Author)",
        comments="https://site.example/full#comments",
        guid=("urn:full-item", False),
        source=("Source channel", "https://source.example/feed.xml"),
        pub_date=datetime(2024, 5, 6, 7, 8, 9, tzinfo=timezone(timedelta(hours=-3))),
        enclosure=Enclosure(
            url="https://site.example/full.mp3", mime_type="audio/mpeg", length=12345
        ),
        categories={
            Category(domain="https://taxonomy.example", name="Tech"),
            Category(domain=None, name="Python"),
        },
        errors=[],
    )


def full_channel() -> FeedChannel:
    """A channel with every element filled."""
    item = full_item()
    return FeedChannel(
        title="Full channel",
        link="https://site.example",
        description="Every element",
        items={"urn:full-item": item},
        language="pt-br",
        copyright="Copyright 2024",
        managing_editor="editor@site.example",
        webmaster="webmaster@site.example",
        generator="Generator 1.0",
        docs="https://www.rssboard.org/rss-specification",
        ttl=60,
        skip_hours=5,
        skip_days=3,
        cloud=Cloud(
            register_procedure="pingMe",
            protocol="soap",
            domain="rpc.site.example",
            path="/RPC2",
            port=80,
        ),
        pub_date=datetime(2024, 5, 6, 10, 0, tzinfo=UTC),
        last_build_date=datetime(2024, 5, 6, 11, 0, tzinfo=UTC),
        categories={Category(domain=None, name="Newspapers")},
        image=Image(
            link="https://site.example",
            title="Logo",
            url="https://site.example/logo.png",
            description="The logo",
            width=88,
            height=31,
        ),
        text_input=TextInput(
            description="Search",
            name="q",
            link="https://site.example/search",
            title="Search title",
        ),
        rating="(PICS-1.1 ...)",
    )


def rss(*items: str, title: str = "Channel") -> str:
    return f"""
        <rss version="2.0">
            <channel>
                <title>{title}</title>
                <link>https://site.example</link>
                <description>Description</description>
                {"".join(items)}
            </channel>
        </rss>
    """


def rss_item(guid: str, title: str = "", description: str = "") -> str:
    return f"""
        <item>
            <title>{title or guid}</title>
            <link>https://site.example/{guid}</link>
            <description>{description}</description>
            <guid isPermaLink="false">{guid}</guid>
        </item>
    """
