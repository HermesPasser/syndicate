import sqlite3
import unittest

from aggregator.connection import Connection
from aggregator.schema import MIGRATIONS, LegacyDatabaseError, migrate, schema_version


class SchemaTest(unittest.TestCase):
    def setUp(self):
        self.connection = Connection(":memory:")

    def tearDown(self):
        self.connection.close()

    def test_migrate_sets_the_version(self):
        migrate(self.connection)
        self.assertEqual(schema_version(self.connection), len(MIGRATIONS))

    def test_migrate_twice_does_nothing(self):
        migrate(self.connection)
        migrate(self.connection)
        self.assertEqual(schema_version(self.connection), len(MIGRATIONS))

    def test_refuses_legacy_database(self):
        # A table from the old schema, without user_version
        self.connection.execute("CREATE TABLE channel_metadata (id TEXT)")

        with self.assertRaises(LegacyDatabaseError):
            migrate(self.connection)

    def test_foreign_keys_are_enforced(self):
        migrate(self.connection)
        with self.assertRaises(sqlite3.IntegrityError):
            self.connection.execute(
                "INSERT INTO item_state (item_id, read) VALUES (999, 1)"
            )

    def test_transaction_rolls_back_on_error(self):
        migrate(self.connection)
        with self.assertRaises(RuntimeError), self.connection.transaction():
            self.connection.execute(
                "INSERT INTO subscription (feed_url, created_at) VALUES ('u', 'now')"
            )
            raise RuntimeError

        self.assertIsNone(self.connection.fetch_one("SELECT 1 FROM subscription"))
