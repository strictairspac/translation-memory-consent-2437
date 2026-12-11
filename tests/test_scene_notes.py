"""Acceptance tests for the scene-note abbreviation selection repair.

These tests encode the hand-over story:
* 36 signed scene abbreviations in three booklet batches of 12 (18 rough
  cut, 18 picture lock); 600 unrelated library examples;
* each batch preview reports exactly the signed hit count and every online
  lookup of an old abbreviation returns its signed example first;
* one genuine rough-cut -> picture-lock re-sign takes effect from the new
  generation;
* the day/mark word-list switch with 日场/甲场/乙场, cyclic cross-pointers
  and same-named public sound-crew examples stays version-consistent under
  concurrent queries, and a failed switch leaves the old release answering.
"""
import json
import tracemalloc
from threading import Barrier, Thread

from app.access import Actor
from app.domain.engine import evaluate
from app.policies import get
from app import releases
from tests.support import CatalogCase, EDITOR, PUBLISHER, PREVIEWER, VIEWER

CLIENT = "scene-client-167"
TOTAL = 36
BATCH = 12
DISTRACTORS = 600
MEM_LIMIT = 1 << 20

# Strict release checks re-run the examples as the calling identity, so the
# publisher must share the stable business account name the sheets consent to
# (mirrors tests/test_policy.py's Actor(PREVIEWER.name, "publisher")).
RELEASE_ACTOR = Actor(VIEWER.name, "publisher")

DAY = "MARK-DAY"
JIA = "MARK-JIA"
YI = "MARK-YI"
PUB_JIA = "PUB-JIA"
PUB_YI = "PUB-YI"

OLD_POLICY = {
    "edition": 1,
    "max_results": 5,
    "aliases": {"日场记号": "粗剪", "甲场记号": "粗剪", "乙场记号": "画面定稿"},
}
NEW_POLICY = {
    "edition": 2,
    "max_results": 5,
    "aliases": {
        "日场记号": "画面定稿",
        "甲场记号": "乙场记号",
        "乙场记号": "甲场记号",
    },
}


def signed_record(rid, terms, excerpt, *, revision=1, priority=9):
    return {
        "id": rid,
        "terms": terms,
        "note": f"客户 {CLIENT} 签定的场记用词单：{rid}",
        "excerpt": excerpt,
        "timecode": "00:01:12:04",
        "revision": revision,
        "consents": {CLIENT: ["demo-viewer"]},
        "approved": True,
        "public": False,
        "priority": priority,
    }


def build_scene(catalog, *, padded=False):
    """Ingest 36 signed sheets in three 12-event batches plus 600 distractors."""
    pad = ("签单词条备注与授权版次说明，模拟真实用词单的完整上下文。" * 4) if padded else "签单"
    excerpt_pad = ("Signed translation example with context and timecode. " * 6) if padded else "signed"
    aliases = {}
    signed = {}
    for batch in range(3):
        events = []
        for offset in range(BATCH):
            i = batch * BATCH + offset + 1
            old = f"CJ{i:02d}"
            new = f"场刊新叫法{i:02d}"
            meaning = "粗剪" if i <= 18 else "画面定稿"
            rid = f"SC-{i:03d}"
            aliases[old] = new
            signed[old] = rid
            record = signed_record(
                rid, [new, meaning, old],
                f"{old} 旧简称 -> {new} 新叫法（{meaning}）签单译例 #{i} {excerpt_pad}",
            )
            record["note"] = f"{pad} #{i}"
            events.append({"id": rid, "sequence": 1, "record": record})
        catalog.edit(EDITOR, "ingest", {"events": events}, f"scene-batch-{batch + 1}")
    distractors = []
    for j in range(DISTRACTORS):
        rid = f"UX-{j:04d}"
        record = {
            "id": rid,
            "terms": [f"无关公共词{j % 120}号", f"unrelated-public-term-{j % 80}"],
            "note": f"600 条不相干译例之一 {j} {pad}",
            "excerpt": f"Unrelated public example {j} with padding context. {excerpt_pad}",
            "timecode": f"glossary:{j}",
            "revision": 1,
            "consents": {},
            "approved": True,
            "public": True,
            "priority": j % 11,
        }
        distractors.append({"id": rid, "sequence": 1, "record": record})
    catalog.edit(EDITOR, "ingest", {"events": distractors}, "scene-distractors")
    revision = catalog.edit(EDITOR, "stage", {"policy": {"edition": 1, "aliases": aliases,
                                                          "max_results": 5}}, "scene-policy")["revision"]
    generation = catalog.edit(PUBLISHER, "publish",
                              {"revision": revision, "expected_generation": 0}, "scene-release")["generation"]
    return {"aliases": aliases, "signed": signed, "revision": revision, "generation": generation}


def build_mark_library(catalog):
    events = [
        {"id": DAY, "sequence": 1, "record": signed_record(
            DAY, ["日场记号", "粗剪"], "日场记号旧签单：粗剪版（对白/日场）")},
        {"id": JIA, "sequence": 1, "record": signed_record(
            JIA, ["甲场记号", "粗剪"], "甲场记号签单：粗剪（今晚对白甲段）")},
        {"id": YI, "sequence": 1, "record": signed_record(
            YI, ["乙场记号", "画面定稿"], "乙场记号签单：画面定稿（今晚对白乙段）")},
        {"id": PUB_JIA, "sequence": 1, "record": {
            "id": PUB_JIA, "terms": ["甲场记号"], "note": "收音组公共译例：甲场同名记号表示环境声用法。",
            "excerpt": "甲场记号 / 收音组公共写法（别的意思）", "timecode": "sound:01", "revision": 1,
            "consents": {}, "approved": True, "public": True, "priority": 2}},
        {"id": PUB_YI, "sequence": 1, "record": {
            "id": PUB_YI, "terms": ["乙场记号"], "note": "收音组公共译例：乙场同名记号表示环境声用法。",
            "excerpt": "乙场记号 / 收音组公共写法（别的意思）", "timecode": "sound:02", "revision": 1,
            "consents": {}, "approved": True, "public": True, "priority": 2}},
    ]
    catalog.edit(EDITOR, "ingest", {"events": events}, "mark-library")
    old_revision = catalog.edit(EDITOR, "stage", {"policy": OLD_POLICY}, "old-wordlist")["revision"]
    old_generation = catalog.edit(PUBLISHER, "publish",
                                   {"revision": old_revision, "expected_generation": 0}, "old-release")["generation"]
    return {"old_revision": old_revision, "old_generation": old_generation}


def publish_new_wordlist(catalog, old_generation):
    # The day mark is genuinely re-signed rough-cut -> picture-lock from this version on.
    updated_day = signed_record(
        DAY, ["日场记号", "画面定稿"], "日场记号改签：画面定稿（片尾组定稿用）", revision=2)
    catalog.edit(EDITOR, "ingest", {"events": [{"id": DAY, "sequence": 2, "record": updated_day}]},
                 "day-resign")
    new_revision = catalog.edit(EDITOR, "stage", {"policy": NEW_POLICY}, "new-wordlist")["revision"]
    cases = [
        [{"text": "日场记号", "client": CLIENT}, DAY],
        [{"text": "甲场记号", "client": CLIENT}, None],
        [{"text": "乙场记号", "client": CLIENT}, None],
    ]
    preview = catalog.preview(PREVIEWER, {"revision": new_revision, "examples": cases})
    return new_revision, cases, preview


def oracle_top(catalog, generation, query):
    """Compute the authoritative first item for a pinned release generation."""
    with catalog.store.transaction() as db:
        release = releases.get_release(db, generation)
        rows = releases.checked_snapshot(db, release)
        policy = get(db, release["revision"])
        context = {"actor": VIEWER.name, "role": VIEWER.role,
                   "generation": generation, "revision": release["revision"]}
        result = evaluate(query, [body for _, _, body in rows], policy, context)
    return result["items"][0]["id"] if result["items"] else None


class SceneBatchSelectionTests(CatalogCase):
    def test_each_batch_preview_matches_its_signed_sheets(self):
        scene = build_scene(self.catalog)
        for batch in range(3):
            olds = [f"CJ{i:02d}" for i in range(batch * BATCH + 1, batch * BATCH + BATCH + 1)]
            examples = [[{"text": old, "client": CLIENT}, scene["signed"][old]] for old in olds]
            report = self.catalog.preview(PREVIEWER, {"examples": examples})
            self.assertEqual(report["total"], BATCH, batch)
            self.assertEqual(report["matched"], BATCH, batch)
            self.assertTrue(all(case["pass"] for case in report["cases"]), batch)

    def test_every_old_abbreviation_first_result_is_its_signed_example(self):
        scene = build_scene(self.catalog)
        for i in range(1, TOTAL + 1):
            old = f"CJ{i:02d}"
            with self.subTest(old=old):
                result = self.catalog.search(VIEWER, {"text": old, "client": CLIENT})
                self.assertEqual(result["generation"], scene["generation"])
                self.assertEqual(result["items"][0]["id"], scene["signed"][old])
                self.assertIn("签单译例", result["items"][0]["excerpt"])

    def test_uppercase_alias_keys_and_lowercase_queries_resolve(self):
        build_scene(self.catalog)
        result = self.catalog.search(VIEWER, {"text": "cj07", "client": CLIENT})
        self.assertEqual(result["items"][0]["id"], "SC-007")

    def test_one_lookup_temporary_peak_stays_under_one_mib(self):
        build_scene(self.catalog, padded=True)
        tracemalloc.start(25)
        try:
            worst = 0
            for i in (1, 12, 13, 24, 25, 36):
                old = f"CJ{i:02d}"
                tracemalloc.reset_peak()
                result = self.catalog.search(VIEWER, {"text": old, "client": CLIENT})
                _, peak = tracemalloc.get_traced_memory()
                worst = max(worst, peak)
                self.assertEqual(result["items"][0]["id"], f"SC-{i:03d}")
            self.assertLessEqual(worst, MEM_LIMIT, f"query peak {worst} bytes exceeds 1 MiB")
        finally:
            tracemalloc.stop()


class WordListVersionSwitchTests(CatalogCase):
    def test_old_wordlist_answers_each_mark_by_its_own_signed_sheet(self):
        lib = build_mark_library(self.catalog)
        for mark, expected in (("日场记号", DAY), ("甲场记号", JIA), ("乙场记号", YI)):
            with self.subTest(mark=mark):
                result = self.catalog.search(VIEWER, {"text": mark, "client": CLIENT})
                self.assertEqual(result["generation"], lib["old_generation"])
                self.assertEqual(result["edition"], OLD_POLICY["edition"])
                self.assertEqual(result["items"][0]["id"], expected)

    def test_new_wordlist_resigns_day_and_leaves_jia_yi_unquotable(self):
        lib = build_mark_library(self.catalog)
        new_revision, cases, preview = publish_new_wordlist(self.catalog, lib["old_generation"])
        self.assertEqual(preview["matched"], 3)
        self.assertEqual(preview["total"], 3)
        published = self.catalog.edit(RELEASE_ACTOR, "publish", {
            "revision": new_revision,
            "expected_generation": lib["old_generation"],
            "require_match": True,
            "expected_high_water": preview["high_water"],
            "expected_checksum": preview["checksum"],
            "expected_preview_checksum": preview["preview_checksum"],
            "examples": cases,
        }, "the-one-wordlist-release")
        self.assertEqual(published["generation"], lib["old_generation"] + 1)

        day = self.catalog.search(VIEWER, {"text": "日场记号", "client": CLIENT})
        self.assertEqual(day["generation"], published["generation"])
        self.assertEqual(day["revision"], new_revision)
        self.assertEqual(day["edition"], NEW_POLICY["edition"])
        self.assertEqual(day["items"][0]["id"], DAY)
        self.assertIn("画面定稿", day["items"][0]["excerpt"])

        for mark, public_id in (("甲场记号", PUB_JIA), ("乙场记号", PUB_YI)):
            result = self.catalog.search(VIEWER, {"text": mark, "client": CLIENT})
            self.assertEqual(result["generation"], published["generation"])
            self.assertEqual(result["items"], [])
            self.assertEqual(result["status"], "no-approved-example")
            self.assertNotIn(public_id, json.dumps(result, ensure_ascii=False))

        # The previous generation keeps answering its old signed sheets.
        self.assertEqual(oracle_top(self.catalog, lib["old_generation"],
                                    {"text": "甲场记号", "client": CLIENT}), JIA)
        self.assertEqual(oracle_top(self.catalog, lib["old_generation"],
                                    {"text": "日场记号", "client": CLIENT}), DAY)

    def test_failed_switch_retains_old_wordlist_answers(self):
        lib = build_mark_library(self.catalog)
        new_revision, _cases, _preview = publish_new_wordlist(self.catalog, lib["old_generation"])

        # Stale CAS: the switch cannot land on top of a changed publication.
        from app.errors import Conflict
        with self.assertRaises(Conflict):
            self.catalog.edit(PUBLISHER, "publish", {
                "revision": new_revision, "expected_generation": 99,
            }, "stale-switch-attempt")
        self.assertEqual(self.catalog.status()["generation"], lib["old_generation"])
        jia = self.catalog.search(VIEWER, {"text": "甲场记号", "client": CLIENT})
        self.assertEqual(jia["items"][0]["id"], JIA)

        # A strict release that would cite the same-named public homograph for
        # 甲 cannot pass; the old release stays live and keeps its signings.
        bad_cases = [[{"text": "甲场记号", "client": CLIENT}, PUB_JIA]]
        with self.assertRaises(Conflict):
            self.catalog.edit(PUBLISHER, "publish", {
                "revision": new_revision,
                "expected_generation": lib["old_generation"],
                "require_match": True,
                "examples": bad_cases,
            }, "bad-switch-attempt")
        self.assertEqual(self.catalog.status()["generation"], lib["old_generation"])
        for mark, expected in (("日场记号", DAY), ("甲场记号", JIA), ("乙场记号", YI)):
            result = self.catalog.search(VIEWER, {"text": mark, "client": CLIENT})
            self.assertEqual(result["generation"], lib["old_generation"])
            self.assertEqual(result["items"][0]["id"], expected)


class SwitchConcurrencyTests(CatalogCase):
    def test_concurrent_workstations_always_match_replied_generation(self):
        lib = build_mark_library(self.catalog)
        old_generation = lib["old_generation"]
        new_revision, cases, _preview = publish_new_wordlist(self.catalog, old_generation)
        barrier = Barrier(4)
        errors = []
        replies = []

        def query_worker(mark):
            try:
                barrier.wait(timeout=10)
                for _ in range(80):
                    result = self.catalog.search(VIEWER, {"text": mark, "client": CLIENT})
                    replies.append((mark, result["generation"], result.get("revision"),
                                    result["items"][0]["id"] if result["items"] else None))
            except BaseException as error:  # report from the worker thread
                errors.append(error)

        def publisher():
            try:
                barrier.wait(timeout=10)
                self.catalog.edit(RELEASE_ACTOR, "publish", {
                    "revision": new_revision,
                    "expected_generation": old_generation,
                    "require_match": True,
                    "examples": cases,
                }, "concurrent-one-shot-release")
            except BaseException as error:
                errors.append(error)

        threads = [Thread(target=query_worker, args=(mark,))
                   for mark in ("日场记号", "甲场记号", "乙场记号")]
        threads.append(Thread(target=publisher))
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(15)
        self.assertEqual(errors, [])
        self.assertTrue(replies)

        with self.catalog.store.transaction() as db:
            generations = {row["generation"]: dict(row)
                           for row in db.execute("SELECT * FROM releases")}
        for mark, generation, revision, top in replies:
            release = generations[generation]
            self.assertEqual(revision, release["revision"])
            expected = oracle_top(self.catalog, generation, {"text": mark, "client": CLIENT})
            self.assertEqual(top, expected, (mark, generation, top, expected))
        # The switch really happened and later replies use the new dictionary.
        self.assertEqual(self.catalog.status()["generation"], old_generation + 1)
        new_jia = self.catalog.search(VIEWER, {"text": "甲场记号", "client": CLIENT})
        self.assertEqual(new_jia["items"], [])
