# -*- coding: utf-8 -*-
"""
Assert-based end-to-end verification suite for Desktop\\guzel sequential,
zero-repeat, single-daily-post pipeline (`tests/test_desktop_guzel_pipeline.py`).
"""
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path
from PIL import Image

REPO_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_DIR / "src"))

import desktop_guzel_feeder as dgf
from daily_all_channels_publisher import _get_published_dates_set, run_daily_all_channels_job
from gender_style_guardrail import inspect_and_enforce_gender_compliance


def run_all_checks() -> None:
    # 1. Natural sequential order & 3-layer deduplication on real C:\Users\zenci\Desktop\guzel
    sources = dgf.list_unique_desktop_guzel_sources()
    print(f"[CHECK 1] Unique sources in Desktop\\guzel: {len(sources)} (from 144 raw files)")
    assert len(sources) == 136, f"Expected 136 unique sources, got {len(sources)}"

    names = [s["name"] for s in sources]
    assert names[0] == "Adidas Originals Sneakers.jpg", f"Unexpected #1: {names[0]}"
    assert names[1] == "Brown Knit Polo & Cream Pleated Trousers _ Old Money Summer Fit.jpg", f"Unexpected #2: {names[1]}"
    assert names[2] == "Couple matching outfits.jpg", f"Unexpected #3: {names[2]}"
    # Verify natural sort: d (1).jpg, d (2).jpg ... d (9).jpg BEFORE d (10).jpg!
    assert names.index("d (2).jpg") < names.index("d (10).jpg"), "ASCII sort bug: d (10) came before d (2)!"
    assert names.index("d (9).jpg") < names.index("d (10).jpg"), "ASCII sort bug: d (10) came before d (9)!"
    assert names.index("indir (2).jpg") < names.index("indir (10).jpg"), "ASCII sort bug on indir!"

    # Verify known duplicates were eliminated
    for dup_name in (
        "d (46).jpg",
        "d (53).jpg",
        "d (64).jpg",
        "d (67).jpg",
        "indir (5).jpg",
        "indir (40).jpg",
        "indir (41).jpg",
        "Luxury Black Satin Couple Outfit 🖤 Elegant Aesthetic Fashion 2026.jpg",
    ):
        assert dup_name not in names, f"Duplicate was NOT filtered out: {dup_name}"
    print("  ✓ Natural order & all 8 exact/perceptual/semantic duplicates verified.")

    # 2. 100% Catalog visual match, single brand 'Guzelai', official model & hard gender guardrail
    seen_arch_ids = set()
    for idx, rec in enumerate(sources):
        bp = dgf.build_blueprint_from_desktop_guzel_file(rec["path"], rec["sha"], index_hint=idx, file_dhash=rec["dhash"])
        outfit = dgf.materialize_outfit_dict_from_blueprint(bp)
        assert outfit["brand_name"] == "Guzelai"
        assert outfit["archetype_id"] not in seen_arch_ids, f"Duplicate archetype_id: {outfit['archetype_id']}"
        seen_arch_ids.add(outfit["archetype_id"])
        ok_gender, violations = inspect_and_enforce_gender_compliance(outfit, auto_heal=False)
        assert ok_gender and not violations, f"Gender violation in {rec['name']}: {violations}"
        for it in outfit["items"].values():
            assert it["brand"] == "Guzelai", f"Non-Guzelai brand in {rec['name']}: {it['brand']}"
    print(f"  ✓ All {len(sources)} blueprints materialized with 0 gender violations and 100% Guzelai brand lock.")

    # 3. Isolated temp-dir simulation: no cache-jumping, re-encoded JPEG dHash blocking, and zero wrap-around!
    orig_ledger_path = dgf.DESKTOP_LEDGER_PATH
    with tempfile.TemporaryDirectory() as tmp:
        tmp_p = Path(tmp)
        sample_dir = tmp_p / "guzel_sample"
        sample_dir.mkdir()
        for fname in ("d (10).jpg", "d (2).jpg", "d (1).jpg"):
            shutil.copy2(dgf.DESKTOP_GUZEL_DIR / fname, sample_dir / fname)
        # Create a re-compressed JPEG copy of d (1).jpg under a new filename
        with Image.open(dgf.DESKTOP_GUZEL_DIR / "d (1).jpg") as im1:
            im1.convert("RGB").save(sample_dir / "d (99)_resaved_copy.jpg", format="JPEG", quality=72)

        dgf.DESKTOP_LEDGER_PATH = tmp_p / "test_ledger.json"
        try:
            u_sample = dgf.list_unique_desktop_guzel_sources(source_dir=sample_dir)
            assert [x["name"] for x in u_sample] == ["d (1).jpg", "d (2).jpg", "d (10).jpg"], (
                f"Expected natural order with resaved copy removed, got {[x['name'] for x in u_sample]}"
            )

            picked_order = []
            for step in range(3):
                out_cand = dgf.select_next_desktop_guzel_viral_outfit(
                    prepare_assets=False, source_dir=sample_dir, sync_remote=False
                )
                assert out_cand is not None
                picked_order.append(out_cand["desktop_source_file"])
                dgf.mark_desktop_guzel_source_consumed(
                    out_cand["desktop_source_file"],
                    out_cand["desktop_source_hash"],
                    out_cand["archetype_id"],
                    file_dhash=out_cand["desktop_source_dhash"],
                    publish_date=f"2026-12-{13 + step:02d}",
                    sync_github=False,
                )
            assert picked_order == ["d (1).jpg", "d (2).jpg", "d (10).jpg"], f"Wrong sequential pick order: {picked_order}"

            # 4th pick MUST return None (zero wrap-around!)
            exhausted = dgf.select_next_desktop_guzel_viral_outfit(
                prepare_assets=False, source_dir=sample_dir, sync_remote=False
            )
            assert exhausted is None, "Wrap-around bug: selector repeated after queue finished!"
            print("  ✓ Strict sequential pick, re-saved JPEG dHash dedup, and zero wrap-around verified.")

            # 4. Daily 1-post lock check
            today = dgf.istanbul_today_iso()
            dgf.mark_desktop_guzel_source_consumed("d (1).jpg", "deadbeef12345678", "test_arch", publish_date=today, sync_github=False)
            os.environ["LOCAL_ONLY"] = "1"
            locked_res = run_daily_all_channels_job()
            assert locked_res.get("status") == "already_published_today", f"Daily 1-post lock failed: {locked_res}"
            print(f"  ✓ Atomic 1-post/day lock verified for {today}: {locked_res['status']}")
        finally:
            dgf.DESKTOP_LEDGER_PATH = orig_ledger_path
            os.environ.pop("LOCAL_ONLY", None)

    # 5. Live queue state check on real ledger
    next_rec, q_stats = dgf.get_next_unconsumed_desktop_guzel_record(sync_remote=False)
    print("[CHECK 5] Real production queue stats:", json.dumps(q_stats, ensure_ascii=False))
    assert q_stats["total_unique_sources"] == 136
    assert q_stats["next_file"] == "Adidas Originals Sneakers.jpg"
    assert q_stats["next_queue_position"] == 1
    print("ALL PIPELINE ASSERTIONS PASSED 100%!")


if __name__ == "__main__":
    run_all_checks()
