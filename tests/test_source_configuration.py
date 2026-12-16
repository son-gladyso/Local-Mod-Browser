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

    def test_duplicate_json_fields_do_not_change_the_selected_catalog(self):
        self.config.write_text(
            '[{"key":"demo","title":"Demo","root":"x","outputDir":"private-demo",'
            '"outputDir":"other"}]', encoding="utf-8"
        )
        with self.assertRaisesRegex(ValueError, "duplicate") as error:
            catalog.source_configuration()
        self.assertNotIn("private-demo", str(error.exception))

    def test_invalid_catalog_preserves_all_games_and_last_successful_index(self):
        root = self.config.parent
        index = root / "index"
        index.mkdir()
        other = root / "other"
        other.mkdir()
        second_source = dict(self.source, key="second", title="Second", outputDir="other")
        self.save([self.source, second_source])
        first = index / "catalog-data.json"
        second = other / "catalog-data.json"
        first.write_text('[{"modId":1,"name":"Old"}]', encoding="utf-8")
        second.write_text(json.dumps([{
            "modId": "2", "name": "Keep", "tags": ["kept"],
            "paths": [str(root / "library" / "synthetic.zip")],
            "images": [{"src": "synthetic.png"}],
        }]), encoding="utf-8-sig")
        path = root / "test.sqlite3"
        with patch.object(catalog, "APP", root):
            catalog.initialize(path)
            self.assertEqual(catalog.rebuild(path)["mods"], 2)
            self.save([self.source, dict(second_source, outputDir="offline")])
            result = catalog.rebuild(path)
            self.assertEqual(result["skippedGames"], ["Second"])
            self.assertEqual(result["mods"], 2)
            self.assertEqual(result["images"], 1)
            self.assertEqual(result["files"], 1)
            self.save([self.source, second_source])
            with catalog.connect(path) as db:
                before = list(db.iterdump())
            first.write_text('[{"modId":1,"name":"New"}]', encoding="utf-8")
            for payload in ("{}", '""', "null", "false", '{"items":[]}', "1"):
                with self.subTest(payload=payload):
                    second.write_text(payload, encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, r"games\[1\].*catalog-data\.json.*array"):
                        catalog.rebuild(path)
                    with catalog.connect(path) as db:
                        self.assertEqual(list(db.iterdump()), before)

            # An explicit empty array is the valid way to publish zero entries.
            second.write_text("[]", encoding="utf-8")
            self.assertEqual(catalog.rebuild(path)["mods"], 1)
            with catalog.connect(path) as db:
                self.assertEqual(db.execute("SELECT name FROM mods").fetchone()[0], "New")

    def test_catalog_rows_reject_ambiguous_ids_and_invalid_paths_without_echoing_data(self):
        self.save([self.source])
        index = self.config.parent / "index"
        index.mkdir()
        path = index / "catalog-data.json"
        for payload, field in (
            ('[null]', "object"),
            ('[{"modId":"2","name":"   "}]', "name"),
            ('[{"modId":"2","name":"private-demo",}]', r"line 1.*column"),
            ('[{"modId":1,"name":"A"},{"modId":"01","name":"B"}]', "duplicate"),
            ('[{"modId":9223372036854775808,"name":"A"}]', "modId"),
            ('[{"modId":true,"name":"private-demo"}]', "modId"),
            ('[{"modId":1.75,"name":"private-demo"}]', "modId"),
            ('[{"modId":1,"modId":2,"name":"private-demo"}]', "duplicate"),
            ('[{"modId":1,"name":"private-demo","paths":"abc"}]', "paths"),
            ('[{"modId":1,"name":"private-demo","paths":[""]}]', "paths"),
            ('[{"modId":1,"name":"private-demo","paths":[false]}]', "paths"),
        ):
            with self.subTest(field=field, payload=payload):
                path.write_text(payload, encoding="utf-8")
                with patch.object(catalog, "resolved_path", side_effect=lambda db, p: p):
                    with self.assertRaisesRegex(ValueError, field) as error:
                        next(catalog.load_sources(None))
                self.assertNotIn("private-demo", str(error.exception))
                self.assertNotIn(str(self.config.parent), str(error.exception))

    def test_distinct_local_paths_can_share_the_same_nonpositive_id(self):
        self.save([self.source])
        index = self.config.parent / "index"
        index.mkdir()
        rows = [
            dict(modId=0, name="Local", paths=["a.zip"]),
            dict(modId="0", name="Other", paths=["b.zip"]),
            dict(modId=2**63 - 1, name="Largest"),
        ]
        (index / "catalog-data.json").write_text(json.dumps(rows), encoding="utf-8")
        with patch.object(catalog, "resolved_path", side_effect=lambda db, p: p):
            self.assertEqual(next(catalog.load_sources(None))[1], rows)

    def test_archive_ids_and_paths_are_unambiguous_before_lookup(self):
        sample = {"path": "Synthetic.zip", "modId": 1, "fileId": 11}
        valid = [dict(self.source, archives=[dict(sample, modId="-1", fileId=0)])]
        self.save(valid)
        self.assertEqual(catalog.source_configuration()[1], valid)
        for archives, field in (
            ([sample, dict(sample, path="synthetic.zip", fileId=22)], "path"),
            ([dict(sample, fileId=11.7)], "fileId"),
            ([dict(sample, modId=True)], "modId"),
        ):
            with self.subTest(archives=archives):
                self.save([dict(self.source, archives=archives)])
                with self.assertRaisesRegex(ValueError, r"archives\[\d\]\." + field):
                    catalog.source_configuration()
