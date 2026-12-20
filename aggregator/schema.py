"""Database schema and its versioned migrations.

The schema is split in two sides:

* Feed data (``channel``, ``item``, ``category`` and the link tables): what the
  RSS document says. Every RSS field has a column; nested elements
  (``<image>``, ``<cloud>``, ``<enclosure>``...) are flattened with a prefix.
  Refreshing a feed may overwrite these rows freely.
* Application data (``subscription``, ``item_state``): what the user did. Only
  the user changes these. An item without an ``item_state`` row is unread.

``PRAGMA user_version`` holds the number of migrations applied. To change the
schema, append a new script to ``MIGRATIONS``; never edit an applied one.
"""

from aggregator.connection import Connection

MIGRATIONS: list[str] = [
    # 1: initial schema
    """
    CREATE TABLE subscription (
        id              INTEGER PRIMARY KEY,
        feed_url        TEXT NOT NULL UNIQUE,
        display_name    TEXT,               -- NULL: use channel.title
        folder          TEXT,
        etag            TEXT,
        last_modified   TEXT,
        last_fetched_at datetime,
        created_at      datetime NOT NULL
    );

    CREATE TABLE channel (
        subscription_id INTEGER PRIMARY KEY
            REFERENCES subscription(id) ON DELETE CASCADE,

        title           TEXT NOT NULL,
        link            TEXT NOT NULL,      -- site url, not the feed url
        description     TEXT NOT NULL,

        language        TEXT,
        copyright       TEXT,
        managing_editor TEXT,
        webmaster       TEXT,
        generator       TEXT,
        docs            TEXT,
        rating          TEXT,
        ttl             INTEGER,
        skip_hours      INTEGER,
        skip_days       INTEGER,
        pub_date        datetime,
        last_build_date datetime,

        cloud_domain             TEXT,
        cloud_port               INTEGER,
        cloud_path               TEXT,
        cloud_register_procedure TEXT,
        cloud_protocol           TEXT,

        image_url         TEXT,
        image_title       TEXT,
        image_link        TEXT,
        image_description TEXT,
        image_width       INTEGER,
        image_height      INTEGER,

        text_input_title       TEXT,
        text_input_description TEXT,
        text_input_name        TEXT,
        text_input_link        TEXT
    );

    CREATE TABLE item (
        id          INTEGER PRIMARY KEY,
        channel_id  INTEGER NOT NULL
            REFERENCES channel(subscription_id) ON DELETE CASCADE,
        dedup_key   TEXT NOT NULL,          -- guid > link > hash(title, description)

        title       TEXT NOT NULL,
        description TEXT NOT NULL,
        link        TEXT NOT NULL,
        author      TEXT,
        comments    TEXT,
        guid              TEXT,
        guid_is_permalink INTEGER,
        source_name TEXT,
        source_url  TEXT,
        pub_date    datetime,

        enclosure_url    TEXT,
        enclosure_type   TEXT,
        enclosure_length INTEGER,

        UNIQUE (channel_id, dedup_key)
    );
    CREATE INDEX item_channel_date ON item(channel_id, pub_date);

    CREATE TABLE category (
        id     INTEGER PRIMARY KEY,
        domain TEXT NOT NULL DEFAULT '',    -- '' means no domain attribute
        name   TEXT NOT NULL,
        UNIQUE (domain, name)
    );

    CREATE TABLE channel_category (
        channel_id  INTEGER NOT NULL
            REFERENCES channel(subscription_id) ON DELETE CASCADE,
        category_id INTEGER NOT NULL REFERENCES category(id) ON DELETE CASCADE,
        PRIMARY KEY (channel_id, category_id)
    );

    CREATE TABLE item_category (
        item_id     INTEGER NOT NULL REFERENCES item(id) ON DELETE CASCADE,
        category_id INTEGER NOT NULL REFERENCES category(id) ON DELETE CASCADE,
        PRIMARY KEY (item_id, category_id)
    );

    CREATE TABLE item_state (
        item_id INTEGER PRIMARY KEY REFERENCES item(id) ON DELETE CASCADE,
        read    INTEGER NOT NULL DEFAULT 0,
        read_at datetime,
        starred INTEGER NOT NULL DEFAULT 0
    );
    """,
]


class LegacyDatabaseError(Exception):
    pass


def schema_version(connection: Connection) -> int:
    row = connection.fetch_one("PRAGMA user_version")
    assert row is not None
    return row["user_version"]


def migrate(connection: Connection) -> None:
    """Applies the pending migrations, each one in its own transaction."""
    version = schema_version(connection)

    if version == 0 and connection.fetch_one("SELECT 1 FROM sqlite_master LIMIT 1"):
        raise LegacyDatabaseError(
            "The database has tables but no schema version: it was created by an "
            "older version of syndicate and can't be migrated. Use a new file."
        )

    sqlite_conn = connection.connection
    for number, script in enumerate(MIGRATIONS[version:], start=version + 1):
        # executescript ignores the Connection.transaction() bookkeeping, so the
        # transaction is part of the script itself
        try:
            sqlite_conn.executescript(
                f"BEGIN;\n{script}\nPRAGMA user_version = {number};\nCOMMIT;"
            )
        except BaseException:
            if sqlite_conn.in_transaction:
                sqlite_conn.execute("ROLLBACK")
            raise
