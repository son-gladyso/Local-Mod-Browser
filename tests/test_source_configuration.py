"""Local configuration regression tests using synthetic paths only."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import catalog


class SourceConfigurationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.config = Path(temp.name) / "demo.json"
        env = patch.dict(os.environ, {"LOCAL_MOD_BROWSER_SOURCES": str(self.config)})
        env.start()
        self.addCleanup(env.stop)
        self.source = dict(key="demo", title="Demo Game", root="library", outputDir="index")

    def save(self, value):
        self.config.write_text(json.dumps(value), encoding="utf-8-sig")

    def test_both_shapes_preserve_extra_fields_and_use_the_config_directory(self):
        source = dict(self.source, extra="preserve me")
        for data in ([source], {"games": [source]}):
            self.save(data)
            with patch.object(catalog, "resolved_path", side_effect=lambda db, path: path):
                game, rows = next(catalog.load_sources(None))
            self.assertIsNone(rows)  # offline locations are still supported
            self.assertEqual(game["extra"], "preserve me")
            # A Windows runner can give tempfile an 8.3 alias for its user directory.
            # Compare to the resolved parent, as the application's path loader does.
            directory = self.config.parent.resolve()
            self.assertEqual(Path(game["root"]), directory / "library")
            self.assertEqual(Path(game["outputDir"]), directory / "index")

    def test_invalid_container_does_not_silently_mean_empty(self):
        for value in ({}, {"games": {}}, 1, None):
            self.save(value)
            with self.assertRaisesRegex(ValueError, "games"):
                catalog.source_configuration()

    def test_reports_the_entry_and_field_before_reading_any_catalog(self):
        for field in self.source:
            for value in (None, " ", 7):
                self.save([self.source, dict(self.source, **{field: value})])
                with patch.object(catalog, "resolved_path") as resolve:
                    with self.assertRaisesRegex(ValueError, r"games\[1\]\." + field):
                        next(catalog.load_sources(None))
                    resolve.assert_not_called()

    def test_duplicate_keys_and_invalid_archives(self):
        for item, location in ((self.source, r"games\[1\]\.key"),
                               (False, r"games\[1\]"),
                               (dict(self.source, key="b", archives={}), r"games\[1\]\.archives"),
                               (dict(self.source, key="b", archives=[{}]), r"archives\[0\]\.path")):
            self.save([self.source, item])
            with self.assertRaisesRegex(ValueError, location):
                catalog.source_configuration()

    def test_error_has_position_without_echoing_file_or_payload(self):
        self.config.write_text('[\n{"key":"private-demo",}\n]', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, r"line 2.*column") as raised:
            catalog.source_configuration()
        self.assertNotIn("private-demo", str(raised.exception))
        self.assertNotIn(str(self.config), str(raised.exception))

    def test_missing_explicit_file_and_optional_first_run(self):
        with self.assertRaisesRegex(ValueError, "LOCAL_MOD_BROWSER_SOURCES"):
            catalog.source_configuration()
        with patch.dict(os.environ, {"LOCAL_MOD_BROWSER_SOURCES": ""}), patch.object(
                catalog, "APP", self.config.parent):
            self.assertEqual(catalog.source_configuration()[1], [])
