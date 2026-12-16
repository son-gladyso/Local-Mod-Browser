"""Rebuilding an index must not merge personal records on a reused archive path."""

import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import catalog
import content
import interchange


class RebuildIdentityTests(unittest.TestCase):
    def setUp(self):
        scratch = Path(__file__).resolve().parents[1] / "test-results"
        scratch.mkdir(exist_ok=True)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(dir=scratch)))
        self.source = self.root / "sources.json"
        self.enterContext(
            patch.dict(os.environ, LOCAL_MOD_BROWSER_SOURCES=str(self.source))
        )
        self.enterContext(patch.object(catalog, "APP", self.root))
        self.db = self.root / "test.sqlite3"
        catalog.initialize(self.db)
        self.left, self.right = (str(self.root / name) for name in ("a.zip", "b.zip"))
        for path in (self.left, self.right):
            Path(path).write_bytes(b"demo")
        with catalog.connect(self.db) as db:
            db.execute("INSERT INTO profiles VALUES('p','demo','Test','my notes',1)")
            db.execute("INSERT INTO favorites VALUES('demo:1',1)")

    def publish(self, paths_by_mod, file_ids=()):
        rows = [
            dict(modId=i, name=f"Mod {i}", paths=paths)
            for i, paths in enumerate(paths_by_mod, 1)
        ]
        archives = [
            dict(path=path, fileId=fid)
            for path, fid in zip((self.left, self.right), file_ids)
        ]
        game = dict(
            key="demo", title="Test", root=".", outputDir=".", archives=archives
        )
        self.source.write_text(json.dumps([game]), encoding="utf-8")
        (self.root / "catalog-data.json").write_text(json.dumps(rows), encoding="utf-8")
        return catalog.rebuild(self.db)

    def personalize(self):
        with catalog.connect(self.db) as db:
            for row in db.execute("SELECT id, data FROM files").fetchall():
                fid, data = row["id"], json.loads(row["data"])
                record = dict(
                    resourceId=fid,
                    baseRevision=content.read_resource(db, fid)["revision"],
                    patch={"description": f"edit {fid}"},
                    note=f"note {fid}",
                )
                preview = content.preview_edits(db, [record])
                self.assertFalse(preview["errors"])
                content.apply_preview(db, preview["previewId"])
                db.execute(
                    "INSERT INTO translations VALUES(?,?,?,?,?,?)",
                    (
                        fid,
                        "name",
                        catalog.digest(data["name"]),
                        f"text {fid}",
                        "test",
                        1,
                    ),
                )
                db.execute(
                    "INSERT INTO selections VALUES('p',?,?,'',4)",
                    (fid, data["copies"][0]),
                )

    def personal_state(self):
        with catalog.connect(self.db) as db:
            return {
                table: [
                    tuple(r) for r in db.execute(f"SELECT * FROM {table} ORDER BY 1,2")
                ]
                for table in (
                    "edits",
                    "edit_history",
                    "translations",
                    "selections",
                    "profiles",
                    "favorites",
                )
            }

    def test_unchanged_shared_archive_keeps_each_mod_personalized(self):
        self.publish([[self.left], [self.left]])
        self.personalize()
        before = self.personal_state()
        self.assertEqual(len(before["selections"]), 2)
        for _ in range(2):
            result = catalog.rebuild(self.db)
            self.assertEqual(self.personal_state(), before)
            self.assertEqual(result["migratedFileIds"], 0)
            with catalog.connect(self.db) as db:
                for fid, *_ in before["edits"]:
                    data = content.read_resource(db, fid)["data"]
                    self.assertEqual(data["description"], f"edit {fid}")

    def test_ambiguous_archive_does_not_prevent_an_independent_upgrade(self):
        self.publish([[self.left], [self.left], [self.right]])
        self.personalize()
        before = self.personal_state()
        result = self.publish([[], [], [self.right], [self.left]], [10, 11])
        self.assertEqual(result["migratedFileIds"], 1)
        saved = self.personal_state()
        for table in ("edits", "translations", "selections"):
            self.assertEqual(saved[table][:2], before[table][:2])
        self.assertEqual(saved["selections"][2][1], "demo:3:file:11")

    def test_existing_file_ids_win_when_archive_paths_swap(self):
        paths = [[self.left, self.right]]
        self.publish(paths, [10, 11])
        self.personalize()
        before = self.personal_state()
        result = self.publish(paths, [11, 10])
        self.assertEqual(self.personal_state(), before)
        self.assertEqual(result["migratedFileIds"], 0)

    def test_split_and_merge_keep_ambiguous_state_on_original_ids(self):
        paths = [[self.left, self.right]]
        self.publish(paths, [10, 11])
        for ids in ([12, 12], [13, 14]):
            self.personalize()
            before = self.personal_state()
            result = self.publish(paths, ids)
            self.assertEqual(result["migratedFileIds"], 0)
            self.assertEqual(self.personal_state(), before)

    def test_imported_file_is_reapplied_even_when_catalog_reuses_its_copy(self):
        self.publish([[]])
        with catalog.connect(self.db) as db:
            interchange.migrate(db)
            record = dict(
                kind="file",
                alias="imported",
                source=dict(kind="author", reference="test"),
                data=dict(
                    game="demo",
                    modId="demo:1",
                    name="Imported",
                    fileId=10,
                    copies=[self.left],
                ),
            )
            package = dict(
                format="local-mod-catalog", schemaVersion=2, records=[record]
            )
            preview = interchange.preview(db, package)
            self.assertFalse(preview["errors"])
            interchange.apply(db, preview["previewId"])
        self.personalize()
        before = self.personal_state()
        result = self.publish([[self.left]], [11])
        self.assertEqual(result["files"], 2)
        self.assertEqual(self.personal_state(), before)
        self.assertEqual(result["migratedFileIds"], 0)

    def test_returning_file_id_does_not_absorb_another_files_edits(self):
        self.publish([[self.left]], [10])
        self.personalize()
        self.publish([])
        self.publish([[self.left]], [11])
        self.personalize()
        before = self.personal_state()
        result = self.publish([[self.left]], [10])
        self.assertEqual(self.personal_state(), before)
        self.assertEqual(result["migratedFileIds"], 0)

    def test_unique_upgrade_of_multiple_copies_migrates_exactly_once(self):
        paths = [[self.left, self.right]]
        self.publish(paths, [10, 10])
        self.personalize()
        result = self.publish(paths, [11, 11])
        self.assertEqual(result["migratedFileIds"], 1)
        saved = self.personal_state()
        self.assertEqual(saved["edits"][0][0], "demo:1:file:11")
        self.assertEqual(saved["translations"][0][0], "demo:1:file:11")
        self.assertEqual(
            saved["selections"], [("p", "demo:1:file:11", self.left, "", 4)]
        )
