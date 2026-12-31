"""Built-in 15-check offline verification suite for Bilingual TBX Atlas."""
from __future__ import annotations

import hashlib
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

        # 13. Turn-1 harvest standalone (0 LLM turns): complete 12-file 'answered' output + <=6KB dossiers + zero scratch leaks
        cli_fp = (pkg_root / "scripts" / "run_skill.py") if pkg_root else None
        if cli_fp and cli_fp.is_file():
            req_companions = (
                "terms.json", "pending.json", "sources.json", "evidence.json", "changes.json",
                "run-log.json", "terminology.tbx", "glossary.csv", "consistency_audit.json",
                "summary.md", "raw/raw_automatic_snapshot.json", "result.json",
            )
            forbidden_scratch = (
                "/app/work/", "atlas_evolution_report.md", "atlas_terms_payload.json",
                "atlas_terms.json", "atlas_evidence_changes.json", "atlas_index.md",
                "atlas_chunk_", "atlas_state.json", "atlas_baseline.json",
            )
            t1_src = (pkg_root / "examples" / "perovskite_tandem_tbx_demo") if (pkg_root and (pkg_root / "examples" / "perovskite_tandem_tbx_demo").is_dir()) else c3_in
            t1_wk, t1_out = root / "t1_wk", root / "t1_out"
            p_harv = subprocess.run(
                [sys.executable, "-B", str(cli_fp), "harvest", "--input", str(t1_src), "--work", str(t1_wk), "--out", str(t1_out)],
                capture_output=True, text=True, encoding="utf-8", timeout=45, check=False,
            )
            assert p_harv.returncode == 0 and len(p_harv.stdout.encode("utf-8")) <= 1500, p_harv.stdout + p_harv.stderr
            harv_j = json.loads(p_harv.stdout.strip())
            assert harv_j["ok"] is True and harv_j["stage"] == "harvest" and harv_j["status"] == "answered", harv_j
            assert harv_j.get("baseline_complete") is True
            assert harv_j["index"] == "/app/work/atlas_index.md"
            assert all(cp.startswith("/app/work/") for cp in harv_j.get("chunks") or [])
            assert "atlas_state.json" not in p_harv.stdout and "atlas_baseline.json" not in p_harv.stdout
            assert all((t1_out / rel).is_file() for rel in req_companions)
            t1_res = json.loads((t1_out / "result.json").read_text(encoding="utf-8"))
            assert t1_res["status"] == "answered" and 100 <= (t1_out / "result.json").stat().st_size <= 18500
            assert anchor_keys <= set(t1_res.keys())
            assert (t1_wk / "atlas_state.json").is_file() and (t1_wk / "atlas_baseline.json").is_file()
            # Verify Turn-1 standalone baseline preserves legacy EV-LEG IDs, work_id dedup, empty pending definitions & zero scratch leaks
            t1_ev_ids = {e["evidence_id"] for e in json.loads((t1_out / "evidence.json").read_text(encoding="utf-8"))["evidence"]}
            assert "EV-LEG-01" in t1_ev_ids and "EV-LEG-02" in t1_ev_ids, t1_ev_ids
            t1_srcs = json.loads((t1_out / "sources.json").read_text(encoding="utf-8"))["sources"]
            assert len({s["work_id"] for s in t1_srcs}) < len(t1_srcs)
            t1_pend = json.loads((t1_out / "pending.json").read_text(encoding="utf-8"))["terms"]
            assert len(t1_pend) >= 1 and all(p["definition"] == "" and "administrative_status" not in p for p in t1_pend)
            for out_fp in sorted(t1_out.rglob("*")):
                if out_fp.is_file():
                    otxt = out_fp.read_text(encoding="utf-8", errors="replace")
                    for bad_s in forbidden_scratch:
                        assert bad_s not in otxt, f"Turn-1 leaked scratch ref '{bad_s}' in {out_fp.name}"
            idx_fp = t1_wk / "atlas_index.md"
            chunk_fps = sorted(t1_wk.glob("atlas_chunk_*.md"))
            assert idx_fp.is_file() and idx_fp.stat().st_size <= 6000 and len(idx_fp.read_text(encoding="utf-8")) <= 7000
            assert len(chunk_fps) >= 1 and len(chunk_fps) <= 2
            assert all(cf.stat().st_size <= 6000 and len(cf.read_text(encoding="utf-8")) <= 7000 for cf in chunk_fps)
            all_chunk_txt = "\n".join(cf.read_text(encoding="utf-8") for cf in chunk_fps)
            assert "PV01-E1" in all_chunk_txt and "PV02-E1" in all_chunk_txt and "CR-01" in all_chunk_txt
            results.append({"check": "turn1_harvest_complete_answered_12files_and_dossiers", "pass": True})

            # 14. Step-2 enrichment (standard indented JSON <= 10.5KB: atlas_terms.json + atlas_evidence_changes.json
            #     with excerpt_id quote/locator hydration, legacy EV-LEG-01/02 preservation, alias hygiene) + report -> Step-3 finalize --autofix
            t3_terms_obj = {
                "library_version": "1.1.0",
                "executive_summary": "完成钙钛矿/硅叠层光伏术语维护：归并 PV-T01/PV-T01B，补全 PV-T02 边界并新增 PV-T03，受限来源 PV03_LOCKED 诚实转待补证。",
                "terms": [
                    {
                        "term_id": "PV-T01",
                        "concept_id": "CONCEPT-PV-T01",
                        "zh": "准费米能级分裂",
                        "en": "quasi-Fermi level splitting",
                        "subfield": "准费米能级与电压极限",
                        "definition": "稳态光照下半导体吸光层内光生电子与空穴准费米能级之间的化学势差，用于表征无接触提取损失时的理论开路电压上限。",
                        "usage_boundary": "适用于 1.68 eV 宽带隙钙钛矿吸光层在 1-sun AM1.5G 光照下评估内部开路电压极限（区别于实测器件 Voc）。",
                        # Include an overly long explanatory phrase alongside valid short alias to test alias hygiene!
                        "aliases": ["QFLS", "internal free energy optical limit voltage splitting mechanism"],
                        "deprecated_aliases": ["准费米能级劈裂"],
                        "deprecated_reason": "依 CR-01 淘汰旧译“准费米能级劈裂”，统一采用“准费米能级分裂”",
                        "previous_term_ids": ["PV-T01B"],
                        "evidence_ids": ["EV-RENUM-01", "EV-LEG-02"],
                        "administrative_status": "preferredTerm-admn-sts",
                        "status_reason": "verified_from_offline_sources (CR-01)",
                    },
                    {
                        "term_id": "PV-T02",
                        "concept_id": "CONCEPT-PV-T02",
                        "zh": "离子迁移迟滞",
                        "en": "ion migration hysteresis",
                        "subfield": "离子迁移与迟滞表征",
                        "definition": "外部偏压驱动卤化物可移动离子重排引发正反扫电流-电压特性曲线系统偏离的瞬态电学现象。",
                        "usage_boundary": "仅适用于扫描速率 > 50 mV/s 且 25 °C 下相对效率偏差 < 1.5% 的测试判定。",
                        "aliases": [],
                        "evidence_ids": ["EV-NEW-01", "EV-NEW-02"],
                        "administrative_status": "preferredTerm-admn-sts",
                        "status_reason": "verified_from_offline_sources (CR-02)",
                    },
                    {
                        "term_id": "PV-T03",
                        "concept_id": "CONCEPT-PV-T03",
                        "zh": "开路电压亏损",
                        "en": "open-circuit voltage deficit",
                        "subfield": "准费米能级与电压极限",
                        "definition": "半导体光学带隙对应电压与实测太阳电池开路电压之间的差值，定量衡量辐射与非辐射复合引起的电压损失。",
                        "usage_boundary": "用于评估叠层太阳电池光电压损耗，与准费米能级分裂构成互补诊断量。",
                        "aliases": [],
                        "evidence_ids": ["EV-NEW-03"],
                        "administrative_status": "preferredTerm-admn-sts",
                        "status_reason": "verified_from_offline_sources (CR-03)",
                    },
                ],
                "pending": [
                    {
                        "term_id": "PV-T99",
                        "zh": "临时待查项",
                        "en": "provisional candidate",
                        "definition": "故意写入待清除的臆测定义",
                        "administrative_status": "deprecatedTerm-admn-sts",
                        "status_reason": "missing: 测试无证据待补证项自动清空定义并剥离行政状态",
                    }
                ],
                "uncertainties": [{"kind": "offline_scope", "detail": "严格基于离线本地材料完成核验。"}],
                "contract_overrides": {},
            }
            # Step-2 evidence/changes enrichment: OMIT quote & locator on most entries to verify deterministic excerpt_id hydration
            # Also deliberately renumber EV-LEG-01 -> EV-RENUM-01 to verify automatic legacy evidence_id restoration
            t3_ev_ch_obj = {
                "evidence": [
                    {
                        "evidence_id": "EV-RENUM-01",
                        "term_id": "PV-T01",
                        "source_id": "PV01",
                        "excerpt_id": "PV01-E1",
                        "support_type": "definition",
                        "concept_note": "Hydrated verbatim from PV01-E1 and auto-restored to legacy EV-LEG-01",
                    },
                    {
                        "evidence_id": "EV-LEG-02",
                        "term_id": "PV-T01",
                        "source_id": "PV02",
                        "excerpt_id": "PV02-E1",
                        "support_type": "bilingual_mapping",
                        "concept_note": "Preserved legacy EV-LEG-02 hydrated verbatim from PV02-E1",
                    },
                    {
                        "evidence_id": "EV-NEW-01",
                        "term_id": "PV-T02",
                        "source_id": "PV01",
                        "excerpt_id": "PV01-E2",
                        "support_type": "definition",
                        "concept_note": "Hydrated verbatim from PV01-E2",
                    },
                    {
                        "evidence_id": "EV-NEW-02",
                        "term_id": "PV-T02",
                        "source_id": "PV02",
                        "excerpt_id": "PV02-E3",
                        # Slightly imperfect quote (missing one char, sim~0.98) to exercise >=0.78 auto-snap
                        "quote": "离子迁移迟滞（ion migration hysteresis）指外加偏压驱动卤化物离子重排导致的正反扫电流-电压曲线偏离，在扫描速率 < 50 mV/s 且 25 °C 条件可稳定定量测定。",
                        "support_type": "bilingual_mapping",
                        "concept_note": "Near-verbatim snap check",
                    },
                    {
                        "evidence_id": "EV-NEW-03",
                        "term_id": "PV-T03",
                        "source_id": "PV02",
                        "excerpt_id": "PV02-E2",
                        "support_type": "bilingual_mapping",
                        "concept_note": "Hydrated verbatim from PV02-E2",
                    },
                ],
                # Deliberately omit CR-04 to test deterministic backfill of omitted request_id
                "changes": [
                    {
                        "change_id": "CHG-01",
                        "request_id": "CR-01",
                        "action": "merge",
                        "term_id": "PV-T01",
                        "old_term_id": "PV-T01B",
                        "merged_into": "PV-T01",
                        "before": {"zh": "准费米能级劈裂", "en": "QFLS"},
                        "after": {"zh": "准费米能级分裂", "en": "quasi-Fermi level splitting", "aliases": ["QFLS"]},
                        "reason": "依 CR-01 合并重复条目 PV-T01B 至 PV-T01。",
                        "evidence_ids": ["EV-RENUM-01", "EV-LEG-02"],
                    },
                    {
                        "change_id": "CHG-02",
                        "request_id": "CR-02",
                        "action": "modify",
                        "term_id": "PV-T02",
                        "before": {"usage_boundary": "待核实扫描速率与温度边界"},
                        "after": {"usage_boundary": "扫描速率 < 50 mV/s 且 25 °C 下相对效率偏差 < 1.5%"},
                        "reason": "依 CR-02 补全 PV-T02 定量测试边界并说明 PV01/PV01_MIRROR 双入口不重计。",
                        "evidence_ids": ["EV-NEW-01", "EV-NEW-02"],
                    },
                    {
                        "change_id": "CHG-03",
                        "request_id": "CR-03",
                        "action": "add",
                        "term_id": "PV-T03",
                        "before": {"status": "not_in_library"},
                        "after": {"term_id": "PV-T03", "zh": "开路电压亏损", "en": "open-circuit voltage deficit"},
                        "reason": "依 CR-03 新增开路电压亏损正式词条。",
                        "evidence_ids": ["EV-NEW-03"],
                    },
                ],
            }
            t3_report = (
                "### 1. 同论文双入口 work_id 聚类与语料边界\n"
                "PV01 与 PV01_MIRROR 共享 DOI `10.1038/s41560-demo-2024-118`，在 sources.json 中归并同一 work_id 而不重复计作独立论文。\n\n"
                "### 2. 概念演化与量化边界协同辨析\n"
                "准费米能级分裂（quasi-Fermi level splitting, QFLS）刻画吸光层内部化学势上限，与开路电压亏损构成太阳电池复合损耗的互补评估体系；"
                "离子迁移迟滞严格限定于扫描速率 < 50 mV/s、25 °C 与相对偏差 < 1.5% 的测试窗口。\n"
            )
            terms_fp = t1_wk / "atlas_terms.json"
            ev_ch_fp = t1_wk / "atlas_evidence_changes.json"
            report_fp = t1_wk / "atlas_evolution_report.md"
            # Write standard pretty-printed JSON to verify no single-line formatting constraint is required
            terms_fp.write_text(json.dumps(t3_terms_obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            ev_ch_fp.write_text(json.dumps(t3_ev_ch_obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            report_fp.write_text(t3_report, encoding="utf-8")
            assert terms_fp.stat().st_size <= 10500 and ev_ch_fp.stat().st_size <= 10500 and report_fp.stat().st_size <= 10500

            p_fin = subprocess.run(
                [sys.executable, "-B", str(cli_fp), "finalize", "--input", str(t1_src), "--work", str(t1_wk), "--out", str(t1_out), "--autofix"],
                capture_output=True, text=True, encoding="utf-8", timeout=45, check=False,
            )
            assert p_fin.returncode == 0 and len(p_fin.stdout.encode("utf-8")) <= 1500, p_fin.stdout + p_fin.stderr
            fin_j = json.loads(p_fin.stdout.strip())
            assert fin_j["ok"] is True and fin_j.get("verified_all") is True and fin_j["signal"] == "DONE_STOP_NOW" and fin_j["status"] == "answered", fin_j
            assert fin_j["payload_origin"] == "llm_enrichment_reconciled" and fin_j["report_origin"] == "llm_enrichment_report"
            assert all((t1_out / rel).is_file() for rel in req_companions)
            fin_res = json.loads((t1_out / "result.json").read_text(encoding="utf-8"))
            assert fin_res["status"] == "answered" and 100 <= (t1_out / "result.json").stat().st_size <= 18500
            assert anchor_keys <= set(fin_res.keys())
            # Verify excerpt_id hydration, legacy EV-LEG-01/02 preservation, alias hygiene, flipped-inequality repair, omitted CR-04 backfill
            fin_terms = {t["term_id"]: t for t in json.loads((t1_out / "terms.json").read_text(encoding="utf-8"))["terms"]}
            assert fin_terms["PV-T01"]["aliases"] == ["QFLS"], fin_terms["PV-T01"]["aliases"]
            assert "EV-LEG-01" in fin_terms["PV-T01"]["evidence_ids"] and "EV-LEG-02" in fin_terms["PV-T01"]["evidence_ids"]
            assert "< 50 mV/s" in fin_terms["PV-T02"]["usage_boundary"] and "> 50 mV/s" not in fin_terms["PV-T02"]["usage_boundary"]
            fin_ev = {e["evidence_id"]: e for e in json.loads((t1_out / "evidence.json").read_text(encoding="utf-8"))["evidence"]}
            assert "EV-LEG-01" in fin_ev and "EV-LEG-02" in fin_ev and "EV-RENUM-01" not in fin_ev
            assert "quantifies the internal free-energy limit" in fin_ev["EV-LEG-01"]["quote"] and fin_ev["EV-LEG-01"]["locator"] == "Section 2.1"
            assert "stays below 1.5%" in fin_ev["EV-NEW-01"]["quote"] and fin_ev["EV-NEW-01"]["locator"] == "Section 3.4"
            assert "稳定定量测定。" in fin_ev["EV-NEW-02"]["quote"]
            fin_pend = json.loads((t1_out / "pending.json").read_text(encoding="utf-8"))["terms"]
            assert all(p["definition"] == "" and "administrative_status" not in p for p in fin_pend)
            assert any("CR-04" in p.get("request_id", "") or "CR-04" in p.get("status_reason", "") for p in fin_pend)
            fin_sum = (t1_out / "summary.md").read_text(encoding="utf-8")
            assert "互补评估体系" in fin_sum and "TBD" not in fin_sum and ": None" not in fin_sum
            for out_fp in sorted(t1_out.rglob("*")):
                if out_fp.is_file():
                    otxt = out_fp.read_text(encoding="utf-8", errors="replace")
                    for bad_s in forbidden_scratch:
                        assert bad_s not in otxt, f"Leaked scratch ref '{bad_s}' in {out_fp.name}"
            raw_snap_j = json.loads((t1_out / "raw" / "raw_automatic_snapshot.json").read_text(encoding="utf-8"))
            assert raw_snap_j.get("snapshot_stage") == "pre_autofix_llm_draft" and raw_snap_j.get("input_files_sha256")
            results.append({"check": "step2_enrichment_hydration_legacy_ev_and_zero_scratch_leak", "pass": True})

            # 15. 4-Topology CLI + Lossless finalize --autofix fallback (missing / empty / malformed Step-2 enrichment)
            topo_root = root / "topos"
            t_case = topo_root / "t_case_dir"
            _seed_perovskite_corpus(t_case)
            (t_case / "case.json").write_text(json.dumps({"case_id": "TOPO-CASE", "mode": "build", "domain": "光伏", "subfield": "光伏表征"}, ensure_ascii=False), encoding="utf-8")
            t_inp = topo_root / "t_input_dir"
            _seed_perovskite_corpus(t_inp)
            (t_inp / "input.json").write_text(json.dumps({"case_id": "TOPO-INPUT", "mode": "build", "domain": "光伏", "subfield": "光伏表征"}, ensure_ascii=False), encoding="utf-8")
            t_nest = topo_root / "t_nested_root"
            shutil.copytree(t_inp, t_nest / "environment" / "cases" / "C01")
            for idx_t, (args_t, exp_cid) in enumerate((
                (["auto", "--input", str(t_case), "--out", str(topo_root / "o1")], "TOPO-CASE"),
                (["auto", "--input", str(t_inp), "--out", str(topo_root / "o2")], "TOPO-INPUT"),
                (["auto", "--input", str(t_nest), "--out", str(topo_root / "o3")], "TOPO-INPUT"),
                (["--case", str(t_case / "case.json"), "--output", str(topo_root / "o4")], "TOPO-CASE"),
            ), 1):
                pr = subprocess.run([sys.executable, "-B", str(cli_fp), *args_t], capture_output=True, text=True, encoding="utf-8", timeout=45, check=False)
                assert pr.returncode == 0, f"topo {idx_t}: {pr.stdout} {pr.stderr}"
                rj = json.loads((topo_root / f"o{idx_t}" / "result.json").read_text(encoding="utf-8"))
                assert rj["case_id"] == exp_cid and rj["status"] == "answered"
                assert 100 <= (topo_root / f"o{idx_t}" / "result.json").stat().st_size <= 18500

            def _snapshot_hashes(d: Path) -> dict[str, str]:
                return {
                    rel: hashlib.sha256((d / rel).read_bytes()).hexdigest()
                    for rel in req_companions
                }

            # Verify lossless finalize --autofix preserves Turn-1's 12 'answered' files bit-for-bit on missing, empty, & malformed enrichment
            fb_wk, fb_out = topo_root / "fb_wk", topo_root / "fb_out"
            p_fb0 = subprocess.run(
                [sys.executable, "-B", str(cli_fp), "harvest", "--input", str(t1_src), "--work", str(fb_wk), "--out", str(fb_out)],
                capture_output=True, text=True, encoding="utf-8", timeout=45, check=False,
            )
            assert p_fb0.returncode == 0 and json.loads(p_fb0.stdout.strip())["status"] == "answered"
            turn1_hashes = _snapshot_hashes(fb_out)

            # (a) Missing Step-2 enrichment files
            p_miss = subprocess.run(
                [sys.executable, "-B", str(cli_fp), "finalize", "--input", str(t1_src), "--work", str(fb_wk), "--out", str(fb_out), "--autofix"],
                capture_output=True, text=True, encoding="utf-8", timeout=45, check=False,
            )
            miss_j = json.loads(p_miss.stdout.strip())
            assert p_miss.returncode == 0 and miss_j.get("verified_all") is True and miss_j["signal"] == "DONE_STOP_NOW" and miss_j["status"] == "answered" and miss_j.get("lossless_fallback") is True
            assert _snapshot_hashes(fb_out) == turn1_hashes

            # (b) Empty Step-2 enrichment files
            (fb_wk / "atlas_terms.json").write_text("", encoding="utf-8")
            (fb_wk / "atlas_evidence_changes.json").write_text("{}", encoding="utf-8")
            (fb_wk / "atlas_evolution_report.md").write_text("   \n", encoding="utf-8")
            p_emp = subprocess.run(
                [sys.executable, "-B", str(cli_fp), "finalize", "--input", str(t1_src), "--work", str(fb_wk), "--out", str(fb_out), "--autofix"],
                capture_output=True, text=True, encoding="utf-8", timeout=45, check=False,
            )
            emp_j = json.loads(p_emp.stdout.strip())
            assert p_emp.returncode == 0 and emp_j.get("verified_all") is True and emp_j["signal"] == "DONE_STOP_NOW" and emp_j["status"] == "answered" and emp_j.get("lossless_fallback") is True
            assert _snapshot_hashes(fb_out) == turn1_hashes

            # (c) Malformed Step-2 enrichment JSON
            (fb_wk / "atlas_terms.json").write_text("{corrupt json", encoding="utf-8")
            (fb_wk / "atlas_evidence_changes.json").unlink()
            (fb_wk / "atlas_evolution_report.md").unlink()
            p_bad = subprocess.run(
                [sys.executable, "-B", str(cli_fp), "finalize", "--input", str(t1_src), "--work", str(fb_wk), "--out", str(fb_out), "--autofix"],
                capture_output=True, text=True, encoding="utf-8", timeout=45, check=False,
            )
            bad_j = json.loads(p_bad.stdout.strip())
            assert p_bad.returncode == 0 and bad_j.get("verified_all") is True and bad_j["signal"] == "DONE_STOP_NOW" and bad_j["status"] == "answered" and bad_j.get("lossless_fallback") is True
            assert _snapshot_hashes(fb_out) == turn1_hashes
            results.append({"check": "four_topology_cli_and_lossless_finalize_fallback", "pass": True})

    return {"ok": True, "selftest_passed": len(results), "checks": results}
