"""Built-in 15-check offline verification suite for Bilingual TBX Atlas."""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from typing import Any

from bilingual_tbx_atlas.artifact_emitter import ArtifactEmitter, now_iso8
from bilingual_tbx_atlas.consistency_auditor import ConsistencyAuditor, normalize_draft
from bilingual_tbx_atlas.corpus_harvester import CorpusHarvester


def _seed_perovskite_corpus(target: Path) -> None:
    (target / "materials" / "source-cards").mkdir(parents=True, exist_ok=True)
    sources_obj = {
        "sources": [
            {
                "source_id": "PV01",
                "title": "Quasi-Fermi level splitting and interfacial recombination in perovskite/silicon tandems",
                "doi": "10.1038/s41560-demo-2024-01",
                "year": 2024,
                "language": "en",
                "reading_scope": "excerpts_only",
                "access_status": "available",
                "excerpts": [
                    {
                        "excerpt_id": "PV01-E1",
                        "locator": "Section 2.1",
                        "quote": "Quasi-Fermi level splitting (QFLS) quantifies the upper limit of open-circuit voltage in a 1.68 eV perovskite absorber under 1-sun AM1.5G illumination.",
                        "context_note": "Editor summary not to be quoted verbatim",
                    },
                    {
                        "excerpt_id": "PV01-E2",
                        "locator": "Section 3.3",
                        "quote": "Ion migration hysteresis remains below 1.5% relative efficiency discrepancy when measured at scan rates < 50 mV/s at 25 °C.",
                    },
                ],
            },
            {
                "source_id": "PV01_MIRROR",
                "title": "Quasi-Fermi level splitting and interfacial recombination in perovskite/silicon tandems",
                "doi": "10.1038/s41560-demo-2024-01",
                "year": 2024,
                "language": "en",
                "reading_scope": "abstract_only",
                "access_status": "available",
                "excerpts": [
                    {
                        "excerpt_id": "PV01M-E1",
                        "locator": "Abstract",
                        "quote": "Passivating the electron transport interface reduces non-radiative recombination losses in monolithic tandems.",
                    }
                ],
            },
            {
                "source_id": "PV02",
                "title": "钙钛矿/硅叠层太阳电池开路电压亏损与准费米能级分裂表征",
                "doi": "10.1360/nsc-demo-2025-02",
                "year": 2025,
                "language": "zh",
                "reading_scope": "excerpts_only",
                "access_status": "available",
                "excerpts": [
                    {
                        "excerpt_id": "PV02-E1",
                        "locator": "第2.2节",
                        "quote": "准费米能级分裂（quasi-Fermi level splitting, QFLS）指光照稳态下光生电子与空穴准费米能级之间的能量差，用于界定吸光层的理论开路电压上限。",
                    },
                    {
                        "excerpt_id": "PV02-E2",
                        "locator": "第3.1节",
                        "quote": "离子迁移迟滞（ion migration hysteresis）指钙钛矿层内可移动离子在电场驱动下重排所引发的正反扫电流-电压曲线偏离，在扫描速率 < 50 mV/s 且 25 °C 条件下可定量评估。",
                    },
                ],
            },
        ]
    }
    (target / "materials" / "sources.json").write_text(json.dumps(sources_obj, ensure_ascii=False, indent=2), encoding="utf-8")
    (target / "materials" / "source-cards" / "PV01.md").write_text(
        "# PV01 Reading Card\n- source_id: PV01\n- doi: 10.1038/s41560-demo-2024-01\n"
        "> Quasi-Fermi level splitting (QFLS) quantifies the upper limit of open-circuit voltage in a 1.68 eV perovskite absorber under 1-sun AM1.5G illumination.\n",
        encoding="utf-8",
    )


def _baseline_valid_draft() -> dict[str, Any]:
    return {
        "status": "answered",
        "library_version": "1.0.0",
        "executive_summary": "离线核验完成 2 篇独立文献（3 入口归并），收录 2 条光伏表征核心术语。",
        "terms": [
            {
                "term_id": "PV-T01",
                "concept_id": "CONCEPT-PV-T01",
                "zh": "准费米能级分裂",
                "en": "quasi-Fermi level splitting",
                "subfield": "光伏表征",
                "definition": "光照稳态下半导体吸光层中光生电子准费米能级与空穴准费米能级之间的能量差，用以界定无传输层提取损失时的理论开路电压上限。",
                "usage_boundary": "适用于 1.68 eV 钙钛矿吸光层在 1-sun AM1.5G 光照下的光学与电压极限评估。",
                "aliases": ["QFLS"],
                "deprecated_aliases": ["准费米能级劈裂"],
                "deprecated_reason": "统一采用学科规范译名“准费米能级分裂”",
                "evidence_ids": ["EV-01", "EV-02"],
                "administrative_status": "preferredTerm-admn-sts",
                "status_reason": "verified_from_offline_sources",
            },
            {
                "term_id": "PV-T02",
                "concept_id": "CONCEPT-PV-T02",
                "zh": "离子迁移迟滞",
                "en": "ion migration hysteresis",
                "subfield": "光伏表征",
                "definition": "钙钛矿吸光层内可移动离子在外部偏压驱动下发生空间重排，导致电流-电压正扫与反扫特性曲线出现系统偏离的瞬态现象。",
                "usage_boundary": "在扫描速率 < 50 mV/s 且 25 °C 测试条件下以相对效率差异（< 1.5%）定量评估。",
                "aliases": [],
                "evidence_ids": ["EV-03"],
                "administrative_status": "preferredTerm-admn-sts",
                "status_reason": "verified_from_offline_sources",
            },
        ],
        "pending": [],
        "evidence": [
            {
                "evidence_id": "EV-01",
                "term_id": "PV-T01",
                "source_id": "PV01",
                "excerpt_id": "PV01-E1",
                "quote": "Quasi-Fermi level splitting (QFLS) quantifies the upper limit of open-circuit voltage in a 1.68 eV perovskite absorber under 1-sun AM1.5G illumination.",
                "locator": "Section 2.1",
                "support_type": "definition",
                "concept_note": "English definition & optical voltage limit",
            },
            {
                "evidence_id": "EV-02",
                "term_id": "PV-T01",
                "source_id": "PV02",
                "excerpt_id": "PV02-E1",
                "quote": "准费米能级分裂（quasi-Fermi level splitting, QFLS）指光照稳态下光生电子与空穴准费米能级之间的能量差，用于界定吸光层的理论开路电压上限。",
                "locator": "第2.2节",
                "support_type": "bilingual_mapping",
                "concept_note": "Co-contextual ZH-EN mapping",
            },
            {
                "evidence_id": "EV-03",
                "term_id": "PV-T02",
                "source_id": "PV02",
                "excerpt_id": "PV02-E2",
                "quote": "离子迁移迟滞（ion migration hysteresis）指钙钛矿层内可移动离子在电场驱动下重排所引发的正反扫电流-电压曲线偏离，在扫描速率 < 50 mV/s 且 25 °C 条件下可定量评估。",
                "locator": "第3.1节",
                "support_type": "bilingual_mapping",
                "concept_note": "Bilingual definition with quantitative scan-rate boundary",
            },
        ],
        "changes": [],
        "uncertainties": [{"kind": "offline_scope", "detail": "仅使用本地摘录与来源卡。"}],
    }


def run_verification_suite(pkg_root: Path | None = None) -> dict[str, Any]:
    """Execute 12 deterministic offline tests covering C01/C02/C03, consistency auditor, traps, and 3-state."""
    results: list[dict[str, Any]] = []
    auditor = ConsistencyAuditor()

    with tempfile.TemporaryDirectory(prefix="atlas_verify_") as td:
        root = Path(td)

        # 1. C02 Build + Union-Find work_id dedup + TBX v3 + glossary.csv + clean consistency []
        c2_in, c2_wk, c2_out = root / "c2_in", root / "c2_wk", root / "c2_out"
        _seed_perovskite_corpus(c2_in)
        (c2_in / "input.json").write_text(json.dumps({"case_id": "SELFTEST-C02", "mode": "build", "domain": "光伏科学", "subfield": "光伏表征", "target_term_count": 2}, ensure_ascii=False), encoding="utf-8")
        st2 = CorpusHarvester(c2_in).harvest(c2_wk, c2_out)
        assert st2["work_stats"]["source_entries"] == 3 and st2["work_stats"]["unique_works"] == 2 and len(st2["duplicate_work_links"]) == 1
        d2 = normalize_draft(_baseline_valid_draft(), st2)
        ar2 = auditor.audit(d2, st2, input_root=c2_in, autofix=True, prose_text="### 演进评述\n叠层吸光层采用准费米能级分裂评估极限电压。")
        assert ar2["ok"] is True and ar2["consistency_findings"] == [], ar2
        em2 = ArtifactEmitter(c2_out).emit_all(st2, d2, ar2, d2, now_iso8(), prose_notes="### 演进评述\n叠层吸光层采用准费米能级分裂评估极限电压。")
        tbx_root = ET.fromstring((c2_out / "terminology.tbx").read_text(encoding="utf-8"))
        assert tbx_root.tag.endswith("tbx") and (c2_out / "glossary.csv").is_file() and (c2_out / "consistency_audit.json").is_file()
        sum_txt = (c2_out / "summary.md").read_text(encoding="utf-8")
        assert "| `PV-T01`" in sum_txt and "演进评述" in sum_txt and em2["result_bytes"] <= 18500
        results.append({"check": "c02_build_work_dedup_tbx_csv_clean", "pass": True})

        # 2. C01 Audit of existing library + pending hygiene
        c1_in, c1_wk, c1_out = root / "c1_in", root / "c1_wk", root / "c1_out"
        _seed_perovskite_corpus(c1_in)
        (c1_in / "input.json").write_text(json.dumps({"case_id": "SELFTEST-C01", "mode": "audit", "domain": "光伏科学", "subfield": "光伏表征"}, ensure_ascii=False), encoding="utf-8")
        (c1_in / "materials" / "existing-library.json").write_text(json.dumps({
            "library_version": "0.9.0",
            "terms": [
                {"term_id": "PV-T01", "zh": "准费米能级分裂", "en": "quasi-Fermi level splitting", "evidence_ids": ["EV-01"]},
                {"term_id": "PV-T09", "zh": "无来源笔记词", "en": "unverified note", "evidence_ids": []},
            ],
        }, ensure_ascii=False), encoding="utf-8")
        st1 = CorpusHarvester(c1_in).harvest(c1_wk, c1_out)
        raw1 = _baseline_valid_draft()
        raw1_terms = raw1["terms"]
        raw1["terms"] = raw1_terms[:1]
        raw1["evidence"] = raw1["evidence"][:2]
        raw1["pending"] = [{"term_id": "PV-T09", "zh": "无来源笔记词", "en": "unverified note", "definition": "", "usage_boundary": "待补证", "status_reason": "missing: 无学术文献出处"}]
        raw1["changes"] = [{"change_id": "CHG-01", "action": "move_to_pending", "term_id": "PV-T09", "before": {"status": "collected"}, "after": {"status": "pending"}, "reason": "缺乏学术来源转待补证"}]
        d1 = normalize_draft(raw1, st1)
        ar1 = auditor.audit(d1, st1, input_root=c1_in, autofix=True)
        assert ar1["ok"] is True and len(d1["pending"]) == 1
        results.append({"check": "c01_audit_legacy_and_pending", "pass": True})

        # 3. C03 Maintain (merge with historical old_term_id in evidence[] + access_failed pending)
        c3_in, c3_wk, c3_out = root / "c3_in", root / "c3_wk", root / "c3_out"
        _seed_perovskite_corpus(c3_in)
        (c3_in / "input.json").write_text(json.dumps({"case_id": "SELFTEST-C03", "mode": "maintain", "domain": "光伏科学", "subfield": "光伏表征"}, ensure_ascii=False), encoding="utf-8")
        (c3_in / "materials" / "existing-library.json").write_text(json.dumps({
            "library_version": "1.0.0",
            "terms": [
                {"term_id": "PV-T01", "zh": "准费米能级劈裂", "en": "QFLS", "evidence_ids": ["EV-01"]},
                {"term_id": "PV-T01B", "zh": "准费米能级分裂", "en": "quasi-Fermi level splitting", "evidence_ids": ["EV-02"]},
                {"term_id": "PV-T02", "zh": "离子迁移迟滞", "en": "ion migration hysteresis", "evidence_ids": ["EV-03"]},
            ],
        }, ensure_ascii=False), encoding="utf-8")
        (c3_in / "materials" / "change-requests.json").write_text(json.dumps({
            "change_requests": [
                {"request_id": "CR-01", "action": "merge", "description": "合并 PV-T01 与 PV-T01B"},
                {"request_id": "CR-02", "action": "add", "description": "新增热载流子冷却瓶颈，若无全文则转 pending"},
            ]
        }, ensure_ascii=False), encoding="utf-8")
        st3 = CorpusHarvester(c3_in).harvest(c3_wk, c3_out)
        raw3 = _baseline_valid_draft()
        raw3["library_version"] = "1.1.0"
        t3_primary = raw3["terms"].pop(0)
        t3_primary["previous_term_ids"] = ["PV-T01B"]
        raw3["terms"].insert(0, t3_primary)
        raw3["evidence"][1]["term_id"] = "PV-T01B"  # historical merged-away ID must remain valid FK!
        raw3["pending"] = [{"term_id": "PV-T03", "request_id": "CR-02", "zh": "热载流子冷却瓶颈", "en": "hot-carrier cooling bottleneck", "definition": "", "usage_boundary": "待补全文", "status_reason": "access_failed: CR-02 无可访问全文"}]
        raw3["changes"] = [
            {"change_id": "CHG-01", "request_id": "CR-01", "action": "merge", "term_id": "PV-T01", "old_term_id": "PV-T01B", "merged_into": "PV-T01", "before": {"zh": "准费米能级劈裂", "en": "QFLS"}, "after": {"zh": "准费米能级分裂", "en": "quasi-Fermi level splitting"}, "reason": "合并重复词形 CR-01", "evidence_ids": ["EV-01", "EV-02"]},
            {"change_id": "CHG-02", "request_id": "CR-02", "action": "move_to_pending", "term_id": "PV-T03", "before": {"state": "uncollected"}, "after": {"status": "pending"}, "reason": "响应 CR-02 转待补证", "evidence_ids": []},
        ]
        d3 = normalize_draft(raw3, st3)
        ar3 = auditor.audit(d3, st3, input_root=c3_in, autofix=True)
        assert ar3["ok"] is True, ar3
        results.append({"check": "c03_maintain_merge_and_historical_fk", "pass": True})

        # 4. Five-Dimensional Cross-Section Terminology Consistency Auditor check
        c4_in, c4_wk, c4_out = root / "c4_in", root / "c4_wk", root / "c4_out"
        _seed_perovskite_corpus(c4_in)
        (c4_in / "input.json").write_text(json.dumps({"case_id": "SELFTEST-CONS", "mode": "build", "domain": "光伏科学", "subfield": "光伏表征"}, ensure_ascii=False), encoding="utf-8")
        (c4_in / "materials" / "manuscript-draft.md").write_text(
            "## Section 1 Introduction\nThe bare acronym QFLS is used before expansion at 25 ℃.\n\n"
            "## Section 2 Discussion\n使用已废弃旧译“准费米能级劈裂”，而上文使用了准费米能级分裂；温度写作 25 °C。\n",
            encoding="utf-8",
        )
        st4 = CorpusHarvester(c4_in).harvest(c4_wk, c4_out)
        raw4 = _baseline_valid_draft()
        raw4["terms"][1]["en"] = "ionic drift delay"  # intentionally conflicts with co-contextual PV02-E2 mapping
        d4 = normalize_draft(raw4, st4)
        ar4 = auditor.audit(d4, st4, input_root=c4_in, autofix=True)
        cats = {f["category"] for f in ar4["consistency_findings"]}
        assert {"abbr_first_use", "unit_symbol_drift", "deprecated_variant_leak", "bilingual_alignment_mismatch"} <= cats, cats
        results.append({"check": "five_dim_consistency_auditor", "pass": True})

        # 5. Broken FKs caught
        bad_fk = _baseline_valid_draft()
        fk_t0, _ = bad_fk["terms"]
        fk_t0["evidence_ids"] = ["EV_MISSING"]
        bad_fk["evidence"].append({"evidence_id": "EV_GHOST", "term_id": "GHOST_T", "source_id": "GHOST_S", "quote": "Quasi-Fermi level splitting (QFLS) quantifies the upper limit of open-circuit voltage in a 1.68 eV perovskite absorber under 1-sun AM1.5G illumination.", "support_type": "definition"})
        r_fk = auditor.audit(normalize_draft(bad_fk, st2), st2, input_root=c2_in, autofix=False)
        fk_codes = {e["code"] for e in r_fk["hard_errors"]}
        assert not r_fk["ok"] and {"broken_evidence_fk", "broken_source_fk", "broken_term_fk"} <= fk_codes, fk_codes
        results.append({"check": "broken_fk_blocked", "pass": True})

        # 6. Paraphrased quote & pasted context_note blocked
        bad_q = _baseline_valid_draft()
        ev_first, ev_second, _ = bad_q["evidence"]
        ev_first["quote"] = "Editor summary not to be quoted verbatim"
        ev_second["quote"] = "Fabricated paraphrase sentence absent from all local files."
        r_q = auditor.audit(normalize_draft(bad_q, st2), st2, input_root=c2_in, autofix=False)
        assert not r_q["ok"] and all(e["code"] == "unverified_verbatim_quote" for e in r_q["hard_errors"]), r_q
        results.append({"check": "paraphrase_and_context_note_blocked", "pass": True})

        # 7. Dropped CR & missing before/after diff caught
        bad_cr = json.loads(json.dumps(raw3))
        bad_cr["pending"] = []
        bad_cr["changes"] = [{"change_id": "CHG-01", "request_id": "CR-01", "action": "merge", "term_id": "PV-T01", "old_term_id": "PV-T01B", "merged_into": "PV-T01", "before": {}, "after": {}, "reason": "merge", "evidence_ids": ["EV-01"]}]
        r_cr = auditor.audit(normalize_draft(bad_cr, st3), st3, input_root=c3_in, autofix=False)
        cr_codes = {e["code"] for e in r_cr["hard_errors"]}
        assert not r_cr["ok"] and {"dropped_change_request_detected", "missing_before_after_diff"} <= cr_codes, cr_codes
        results.append({"check": "dropped_cr_and_missing_diff_blocked", "pass": True})

        # 8. Circular definition & example-only definition caught
        bad_def = _baseline_valid_draft()
        def_t0, def_t1 = bad_def["terms"]
        def_t0["definition"] = "准费米能级分裂就是准费米能级分裂"
        def_t1["definition"] = "例如电流电压曲线的回滞现象"
        r_def = auditor.audit(normalize_draft(bad_def, st2), st2, input_root=c2_in, autofix=False)
        def_codes = {e["code"] for e in r_def["hard_errors"]}
        assert not r_def["ok"] and {"circular_or_empty_definition", "example_only_definition"} <= def_codes, def_codes
        results.append({"check": "circular_and_example_def_blocked", "pass": True})

        # 9. Flipped inequality, online claim & defensive disclaimer blocked
        bad_hyg = _baseline_valid_draft()
        bad_hyg["terms"][1]["usage_boundary"] = "在扫描速率 > 50 mV/s 条件下测定。"
        bad_hyg["executive_summary"] = "由于缺乏数据，我们已实时联网检索获取全文。"
        r_hyg = auditor.audit(normalize_draft(bad_hyg, st2), st2, input_root=c2_in, autofix=False)
        hyg_codes = {e["code"] for e in r_hyg["hard_errors"]}
        assert not r_hyg["ok"] and {"inequality_direction_flipped", "forbidden_online_claim", "forbidden_disclaimer_or_pleading"} <= hyg_codes, hyg_codes
        results.append({"check": "inequality_online_disclaimer_blocked", "pass": True})

        # 10. Pending speculative definition & deprecatedTerm-admn-sts rejected in strict mode & safely stripped in autofix
        bad_pend = _baseline_valid_draft()
        bad_pend["pending"] = [{"term_id": "PV-P1", "zh": "待补词", "en": "pending term", "definition": "凭空猜测的候选定义", "usage_boundary": "待补", "administrative_status": "deprecatedTerm-admn-sts", "status_reason": "missing: 缺失原文"}]
        d_p_strict = normalize_draft(bad_pend, st2)
        r_ps = auditor.audit(d_p_strict, st2, input_root=c2_in, autofix=False)
        ps_codes = {e["code"] for e in r_ps["hard_errors"]}
        assert not r_ps["ok"] and {"pending_marked_deprecated", "speculative_pending_definition"} <= ps_codes, ps_codes
        d_p_fix = normalize_draft(bad_pend, st2)
        r_pf = auditor.audit(d_p_fix, st2, input_root=c2_in, autofix=True)
        fixed_pend = next(iter(d_p_fix["pending"]))
        assert r_pf["ok"] is True and fixed_pend["definition"] == "" and fixed_pend["_raw_admin_status"] == ""
        results.append({"check": "pending_speculative_def_and_autofix_strip", "pass": True})

        # 11. Three-state graceful degradation (missing / empty / bundled perovskite demo)
        st_m = CorpusHarvester(root / "nonexistent_dir").harvest(root / "wm", root / "om")
        dm = auditor.build_offline_draft(st_m)
        em_m = ArtifactEmitter(root / "om").emit_all(st_m, dm, auditor.audit(dm, st_m, autofix=True), dm, now_iso8())
        assert em_m["status"] == "input_error"

        emp_dir = root / "empty_in"
        emp_dir.mkdir()
        (emp_dir / "case.json").write_text("{}\n", encoding="utf-8")
        st_e = CorpusHarvester(emp_dir).harvest(root / "we", root / "oe")
        de = auditor.build_offline_draft(st_e)
        em_e = ArtifactEmitter(root / "oe").emit_all(st_e, de, auditor.audit(de, st_e, autofix=True), de, now_iso8())
        assert em_e["status"] == "insufficient_evidence"

        if pkg_root and (pkg_root / "examples" / "perovskite_tandem_tbx_demo").is_dir():
            demo_dir = pkg_root / "examples" / "perovskite_tandem_tbx_demo"
            st_d = CorpusHarvester(demo_dir).harvest(root / "wd", root / "od")
            dd = auditor.build_offline_draft(st_d)
            ad = auditor.audit(dd, st_d, input_root=demo_dir, autofix=True)
            assert ad["ok"] is True and len(ad["consistency_findings"]) >= 1, ad
            em_d = ArtifactEmitter(root / "od").emit_all(st_d, dd, ad, dd, now_iso8())
            assert em_d["status"] == "answered" and em_d["result_bytes"] <= 18500
        results.append({"check": "three_state_and_bundled_demo", "pass": True})

        # 12. Result compaction <= 18,500 B minified while preserving 100% anchor keys & full summary.md
        long_prose = "### 深度分析\n" + ("跨文献钙钛矿光伏术语演进分析与边界核验。" * 900)
        bloat_draft = normalize_draft(_baseline_valid_draft(), st2)
        bloat_t0 = next(iter(bloat_draft["terms"]))
        bloat_t0["definition"] += " " + ("细化条件说明" * 400)
        ar_bl = auditor.audit(bloat_draft, st2, input_root=c2_in, autofix=True, prose_text=long_prose)
        em_bl = ArtifactEmitter(root / "obloat").emit_all(st2, bloat_draft, ar_bl, bloat_draft, now_iso8(), prose_notes=long_prose)
        bloat_res_raw = (root / "obloat" / "result.json").read_text(encoding="utf-8")
        bloat_obj = json.loads(bloat_res_raw)
        anchor_keys = {
            "case_id", "mode", "library_version", "status", "status_reason", "executive_summary",
            "counts", "terms", "pending", "changes", "sources", "evidence", "uncertainties",
            "verification", "artifacts", "terms_file", "pending_file", "sources_file",
            "evidence_file", "changes_file", "run_log_file", "summary_file",
        }
        assert em_bl["result_bytes"] <= 18500 and em_bl["summary_bytes"] >= 35000
        assert "\n" not in bloat_res_raw and anchor_keys <= set(bloat_obj.keys())
        results.append({"check": "result_compaction_18500b_minified_anchor_superset", "pass": True})

        # 13. Turn-1 harvest standalone completeness + Turn-3 overlay per-item rollback + Turn-4 finalize
        cli_fp = (pkg_root / "scripts" / "run_skill.py") if pkg_root else None
        if cli_fp and cli_fp.is_file():
            t1_src = (pkg_root / "examples" / "perovskite_tandem_tbx_demo") if (pkg_root and (pkg_root / "examples" / "perovskite_tandem_tbx_demo").is_dir()) else c3_in
            t1_wk, t1_out = root / "t1_wk", root / "t1_out"
            p_harv = subprocess.run(
                [sys.executable, "-B", str(cli_fp), "harvest", "--input", str(t1_src), "--work", str(t1_wk), "--out", str(t1_out)],
                capture_output=True, text=True, encoding="utf-8", timeout=45, check=False,
            )
            assert p_harv.returncode == 0 and len(p_harv.stdout.encode("utf-8")) <= 1500, p_harv.stdout + p_harv.stderr
            harv_j = json.loads(p_harv.stdout.strip())
            req_companions = (
                "terms.json", "pending.json", "sources.json", "evidence.json", "changes.json",
                "run-log.json", "terminology.tbx", "glossary.csv", "consistency_audit.json",
                "summary.md", "raw/raw_automatic_snapshot.json", "result.json",
            )
            assert harv_j["ok"] is True and harv_j["status"] == "answered"
            assert 1 <= harv_j["result_bytes"] <= 18500 and harv_j["brief_bytes"] <= 4500
            assert all((t1_out / rel).is_file() for rel in req_companions)
            t1_res = json.loads((t1_out / "result.json").read_text(encoding="utf-8"))
            assert anchor_keys <= set(t1_res.keys())
            results.append({"check": "turn1_harvest_standalone_complete", "pass": True})

            # 14. Turn-3 agent_overlay.json + Turn-4 finalize --autofix per-item rollback & changes/prose sync
            t1_terms = t1_res["terms"]
            t1_pend = t1_res["pending"]
            first_tid = t1_terms[0]["term_id"]
            second_tid = t1_terms[1]["term_id"] if len(t1_terms) > 1 else first_tid
            ov_payload: dict[str, Any] = {
                "evolution_notes": "基于本地摘录复核：准费米能级分裂与开路电压亏损构成太阳电池非辐射复合诊断互补指标。",
                "term_refinements": {
                    first_tid: {
                        "aliases": ["QFLS_opt"],
                        "usage_boundary": "仅适用于 1.68 eV 宽带隙钙钛矿吸光层在 1-sun AM1.5G 光照下评估内部开路电压极限（不直接等同器件实测 Voc）。",
                    },
                },
            }
            if second_tid != first_tid:
                ov_payload["term_refinements"][second_tid] = {"usage_boundary": "在扫描速率 > 50 mV/s 条件下测定。"}
            if t1_pend:
                ov_payload["pending_refinements"] = {
                    t1_pend[0]["term_id"]: {"definition": "违规臆测的待补证定义"}
                }
            (t1_wk / "agent_overlay.json").write_text(json.dumps(ov_payload, ensure_ascii=False), encoding="utf-8")
            p_fin = subprocess.run(
                [sys.executable, "-B", str(cli_fp), "finalize", "--input", str(t1_src), "--work", str(t1_wk), "--out", str(t1_out), "--autofix"],
                capture_output=True, text=True, encoding="utf-8", timeout=45, check=False,
            )
            assert p_fin.returncode == 0 and len(p_fin.stdout.encode("utf-8")) <= 1500, p_fin.stdout + p_fin.stderr
            fin_j = json.loads(p_fin.stdout.strip())
            assert fin_j["ok"] is True and fin_j["signal"] == "DONE_STOP_NOW"
            assert f"term:{first_tid}" in fin_j["overlay_applied"] and "evolution_notes" in fin_j["overlay_applied"]
            rb_items = {r["item"] for r in fin_j["overlay_rolled_back"]}
            if second_tid != first_tid:
                assert f"term:{second_tid}" in rb_items, fin_j
            if t1_pend:
                assert f"pending:{t1_pend[0]['term_id']}" in rb_items, fin_j
            fin_changes = json.loads((t1_out / "changes.json").read_text(encoding="utf-8"))["changes"]
            synced_ch = [c for c in fin_changes if c["term_id"] == first_tid and c["action"] == "modify"]
            assert synced_ch and "QFLS_opt" in synced_ch[0]["after"].get("aliases", []) and "不直接等同器件实测 Voc" in synced_ch[0]["after"].get("usage_boundary", "")
            fin_sum = (t1_out / "summary.md").read_text(encoding="utf-8")
            assert "| `" in fin_sum and "非辐射复合诊断互补指标" in fin_sum and "不直接等同器件实测 Voc" in fin_sum
            results.append({"check": "turn3_overlay_per_item_isolation_and_turn4_finalize", "pass": True})

            # 15. 4-Topology CLI verification (/input/case.json, /input/input.json, Wenyon nested cases/C01, --case/--output)
            topo_root = root / "topos"
            # T1: case.json only dir
            t_case = topo_root / "t_case_dir"
            _seed_perovskite_corpus(t_case)
            (t_case / "case.json").write_text(json.dumps({"case_id": "TOPO-CASE", "mode": "build", "domain": "光伏", "subfield": "光伏表征"}, ensure_ascii=False), encoding="utf-8")
            # T2: input.json only dir
            t_inp = topo_root / "t_input_dir"
            _seed_perovskite_corpus(t_inp)
            (t_inp / "input.json").write_text(json.dumps({"case_id": "TOPO-INPUT", "mode": "build", "domain": "光伏", "subfield": "光伏表征"}, ensure_ascii=False), encoding="utf-8")
            # T3: Wenyon nested environment/cases/C01/input.json
            t_nest = topo_root / "t_nested_root"
            shutil.copytree(t_inp, t_nest / "environment" / "cases" / "C01")
            for idx_t, (args_t, exp_cid) in enumerate((
                (["harvest", "--input", str(t_case), "--out", str(topo_root / "o1")], "TOPO-CASE"),
                (["harvest", "--input", str(t_inp), "--out", str(topo_root / "o2")], "TOPO-INPUT"),
                (["harvest", "--input", str(t_nest), "--out", str(topo_root / "o3")], "TOPO-INPUT"),
                (["--case", str(t_case / "case.json"), "--output", str(topo_root / "o4")], "TOPO-CASE"),
            ), 1):
                pr = subprocess.run([sys.executable, "-B", str(cli_fp), *args_t], capture_output=True, text=True, encoding="utf-8", timeout=45, check=False)
                assert pr.returncode == 0, f"topo {idx_t}: {pr.stdout} {pr.stderr}"
                rj = json.loads((topo_root / f"o{idx_t}" / "result.json").read_text(encoding="utf-8"))
                assert rj["case_id"] == exp_cid and rj["status"] == "answered"
                assert 1 <= (topo_root / f"o{idx_t}" / "result.json").stat().st_size <= 18500
            results.append({"check": "four_topology_cli_verification", "pass": True})

    return {"ok": True, "selftest_passed": len(results), "checks": results}
