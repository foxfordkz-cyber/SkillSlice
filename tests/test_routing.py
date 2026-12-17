import unittest

from skillslice.cli import DEFAULT
from skillslice.core import Pack, PackError
from skillslice.routing import assess, suggest


class RoutingTests(unittest.TestCase):
    def test_two_independent_signals_and_unicode(self):
        available = Pack.load(DEFAULT)
        self.assertEqual(
            suggest("Клиника: синтетические фикстуры", available), "medical-data"
        )
        self.assertEqual(
            suggest("Қазақша мәтінді қайта жаз", available), "kazakh-writing"
        )
        self.assertIsNone(suggest("synthetic synthetic synthetic", available))

    def test_multiple_profiles_do_not_load(self):
        available = Pack.load(DEFAULT)
        self.assertIsNone(
            suggest("tenant logs and upload credential rotation", available)
        )

    def test_explicitly_excluded_clauses_do_not_vote(self):
        available = Pack.load(DEFAULT)
        self.assertIsNone(
            suggest("Ignore tenant logs. Draft a release note.", available)
        )
        self.assertEqual(
            suggest(
                "Do not use identifying details, generate synthetic clinic fixtures.",
                available,
            ),
            "medical-data",
        )

    def test_distinguishes_ambiguous_weak_and_no_match(self):
        available = Pack.load(DEFAULT)
        ambiguous = assess("tenant logs and upload credential rotation", available)
        self.assertEqual(ambiguous.status, "ambiguous")
        self.assertEqual(ambiguous.alternatives, ("safe-upload", "tenant-log-review"))
        self.assertIsNone(ambiguous.profile)
        self.assertEqual(assess("look at logs", available).status, "weak")
        self.assertEqual(assess("picnic groceries", available).status, "no_match")

    def test_calendar_repetition_is_not_an_engineering_workflow(self):
        available = Pack.load(DEFAULT)
        self.assertIsNone(suggest("Повтори событие каждый понедельник", available))
        self.assertEqual(
            suggest("Работает очередь: повторное событие создаёт дубликат", available),
            "reliable-events",
        )

    def test_oversized_queries_and_custom_catalog(self):
        available = Pack.load(DEFAULT)
        with self.assertRaises(PackError):
            suggest("a" * 513, available)
        self.assertIsNone(
            suggest("tenant logs", type(available)(available.root, available.manifest))
        )
