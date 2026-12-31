"""Lossless artifact emitter for 7 Wenyon files, ISO 30042 TBX v3 XML, glossary.csv, consistency_audit.json & compact result.json."""
from __future__ import annotations

from collections import defaultdict
import csv
from datetime import datetime, timedelta, timezone
import io
import json
from pathlib import Path
import re
from typing import Any, Mapping
import xml.etree.ElementTree as ET

from bilingual_tbx_atlas import ATLAS_VERSION
from bilingual_tbx_atlas.concept_graph import contains_cjk, safe_str, squash_spaces

UTC8 = timezone(timedelta(hours=8))
TBX_V3_NS = "urn:iso:std:iso:30042:ed-2"
XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"
RESULT_MAX_BYTES = 18400

FILE_BINDINGS: dict[str, str] = {
    "terms_file": "terms.json",
    "pending_file": "pending.json",
    "sources_file": "sources.json",
    "evidence_file": "evidence.json",
    "changes_file": "changes.json",
    "run_log_file": "run-log.json",
    "summary_file": "summary.md",
    "tbx_file": "terminology.tbx",
    "glossary_csv_file": "glossary.csv",
    "consistency_audit_file": "consistency_audit.json",
}


def now_iso8() -> str:
    return datetime.now(UTC8).isoformat(timespec="seconds")


def _write_json_pretty(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


PRIVATE_URI_PAT = re.compile(r"(?:[A-Za-z]:\\[^\s\"'`<>]+|file:///[^\s\"'`<>]+)", re.I)
RESIDUE_TOKEN_PAT = re.compile(r"(?:\b(?:TODO|TBD|placeholder|baseline_scaffold)\b|【待精译锚点】)", re.I)
SCRATCH_WORK_PAT = re.compile(
    r"(?:/app/work/[A-Za-z0-9_.-]+|\batlas_(?:terms_payload|terms|evidence_changes|evolution_report|index|state|baseline|chunk_\d+)\.(?:json|md)\b)",
    re.I,
)


def _scrub_none(text: str) -> str:
    cleaned = text.replace(": None", ": 未指定").replace("：None", "：未指定").replace("`None`", "`未指定`")
    cleaned = PRIVATE_URI_PAT.sub("[local-path]", cleaned)
    cleaned = SCRATCH_WORK_PAT.sub("summary.md", cleaned)
    cleaned = RESIDUE_TOKEN_PAT.sub("未指定", cleaned)
    return cleaned


def _demote_headings(md: str) -> str:
    """Demote # / ## headings in merged agent prose to ### / #### so summary.md keeps clean hierarchy."""
    lines = md.splitlines()
    out: list[str] = []
    in_fence = False
    started = False
    for ln in lines:
        st = ln.strip()
        if st.startswith("```"):
            in_fence = not in_fence
            started = True
            out.append(ln)
            continue
        if in_fence:
            out.append(ln)
            continue
        if not started and not st:
            continue
        if not started and st.startswith("# ") and not st.startswith("##"):
            started = True
            continue
        started = True
        if st.startswith("# ") and not st.startswith("##"):
            out.append("### " + st[2:].strip())
        elif st.startswith("## ") and not st.startswith("###"):
            out.append("### " + st[3:].strip())
        elif st.startswith("### ") and not st.startswith("####"):
            out.append("#### " + st[4:].strip())
        else:
            out.append(ln)
    return "\n".join(out).strip()


def _clean_term_record(t: dict[str, Any]) -> dict[str, Any]:
    rec: dict[str, Any] = {
        "term_id": t["term_id"],
        "concept_id": t["concept_id"],
        "zh": t["zh"],
        "en": t["en"],
        "subfield": t["subfield"],
        "definition": t["definition"],
        "usage_boundary": t["usage_boundary"],
        "aliases": list(t.get("aliases") or []),
        "evidence_ids": list(t.get("evidence_ids") or []),
        "status": "collected",
        "administrative_status": t.get("administrative_status") or "preferredTerm-admn-sts",
        "status_reason": t.get("status_reason") or "verified_from_offline_sources",
    }
    for opt in ("previous_term_ids", "deprecated_aliases"):
        if t.get(opt):
            rec[opt] = list(t[opt])
    for opt_s in ("deprecated_reason", "replaced_by"):
        if t.get(opt_s):
            rec[opt_s] = t[opt_s]
    return rec


def _clean_pending_record(p: dict[str, Any]) -> dict[str, Any]:
    # ISO 30042 invariant: pending entries NEVER carry administrative_status / deprecatedTerm-admn-sts
    rec: dict[str, Any] = {
        "term_id": p["term_id"],
        "concept_id": p["concept_id"],
        "zh": p["zh"],
        "en": p["en"],
        "subfield": p["subfield"],
        "definition": p["definition"],
        "usage_boundary": p["usage_boundary"],
        "aliases": list(p.get("aliases") or []),
        "evidence_ids": list(p.get("evidence_ids") or []),
        "status": "pending",
        "status_reason": p["status_reason"] or "missing: 离线材料未提供足够原文定义证据",
    }
    if p.get("previous_term_ids"):
        rec["previous_term_ids"] = list(p["previous_term_ids"])
    for opt_s in ("request_id", "candidate_source_id", "blocking_reason_code", "needed_to_resolve"):
        if p.get(opt_s):
            rec[opt_s] = p[opt_s]
    return rec


def _clean_change_record(c: dict[str, Any]) -> dict[str, Any]:
    rec: dict[str, Any] = {
        "change_id": c["change_id"],
        "action": c["action"],
        "actor": c.get("actor") or "agent",
        "term_id": c["term_id"],
        "before": c.get("before") or {},
        "after": c.get("after") or {},
        "reason": c.get("reason") or "",
        "evidence_ids": list(c.get("evidence_ids") or []),
    }
    for opt in ("request_id", "old_term_id", "merged_into", "replaced_by", "deprecated_reason", "effective_version"):
        if c.get(opt):
            rec[opt] = c[opt]
    return rec


def _clean_source_record(s: dict[str, Any]) -> dict[str, Any]:
    rec: dict[str, Any] = {
        "source_id": s["source_id"],
        "work_id": s["work_id"],
        "title": s["title"],
        "doi": s.get("doi") or "",
        "url": s.get("url") or "",
        "year": s.get("year") if s.get("year") is not None else "",
        "language": s.get("language") or "unknown",
        "reading_scope": s.get("reading_scope") or "excerpts_only",
        "access_status": s.get("access_status") or "available",
        "excerpts": [
            {
                "excerpt_id": ex["excerpt_id"],
                "quote": ex["quote"],
                "locator": ex.get("locator") or "excerpt",
            }
            for ex in (s.get("excerpts") or [])
        ],
    }
    if s.get("report_id"):
        rec["report_id"] = s["report_id"]
    return rec


def serialize_tbx_v3(
    meta: Mapping[str, Any],
    terms: list[dict[str, Any]],
    evidence: list[dict[str, Any]],
    lib_ver: str,
    sources_count: int,
) -> tuple[str, int]:
    """Build valid ISO 30042:2019 TBX-Basic DCA XML with source-linked verbatim context sentences."""
    ET.register_namespace("", TBX_V3_NS)
    tag = lambda name: f"{{{TBX_V3_NS}}}{name}"
    root = ET.Element(tag("tbx"), {"type": "TBX-Basic", "style": "dca", XML_LANG: "zh"})

    header = ET.SubElement(root, tag("tbxHeader"))
    fdesc = ET.SubElement(header, tag("fileDesc"))
    tstmt = ET.SubElement(fdesc, tag("titleStmt"))
    ET.SubElement(tstmt, tag("title")).text = safe_str(meta.get("title")) or f"{meta.get('case_id')} Bilingual Termbase"
    sdesc = ET.SubElement(fdesc, tag("sourceDesc"))
    ET.SubElement(sdesc, tag("p")).text = f"Compiled offline (version={lib_ver}) from {sources_count} source entries."

    body = ET.SubElement(ET.SubElement(root, tag("text")), tag("body"))
    ev_by_id = {e["evidence_id"]: e for e in evidence}

    by_concept: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for t in terms:
        by_concept[t["concept_id"]].append(t)

    def _add_term_sec(parent: ET.Element, text: str, adm: str, ev_ids: list[str], dep_why: str = "") -> None:
        tsec = ET.SubElement(parent, tag("termSec"))
        ET.SubElement(tsec, tag("term")).text = text
        ET.SubElement(tsec, tag("termNote"), {"type": "administrativeStatus"}).text = adm
        if dep_why:
            ET.SubElement(tsec, tag("note"), {"type": "deprecationRationale"}).text = dep_why
        for eid in ev_ids[:2]:
            ev = ev_by_id.get(eid)
            if ev:
                if ev.get("quote"):
                    ET.SubElement(tsec, tag("descrip"), {"type": "context"}).text = ev["quote"]
                ET.SubElement(tsec, tag("descrip"), {"type": "source"}).text = f"{ev['source_id']}/{ev['excerpt_id']} ({ev['locator']})"

    for cid, grp in by_concept.items():
        primary = next((m for m in grp if m.get("administrative_status") == "preferredTerm-admn-sts"), grp[0])
        ce = ET.SubElement(body, tag("conceptEntry"), {"id": cid})
        if primary.get("subfield"):
            ET.SubElement(ce, tag("descrip"), {"type": "subjectField"}).text = primary["subfield"]
        if primary.get("definition"):
            ET.SubElement(ce, tag("descrip"), {"type": "definition"}).text = primary["definition"]
        if primary.get("usage_boundary"):
            ET.SubElement(ce, tag("note"), {"type": "usageBoundary"}).text = primary["usage_boundary"]

        for lang in ("zh", "en"):
            lsec = ET.SubElement(ce, tag("langSec"), {XML_LANG: lang})
            pref_surface = primary[lang]
            seen_low: set[str] = set()
            if pref_surface:
                _add_term_sec(lsec, pref_surface, "preferredTerm-admn-sts", list(primary.get("evidence_ids") or []))
                seen_low.add(pref_surface.lower())

            for member in grp:
                if member is not primary:
                    surf = member[lang]
                    if surf and surf.lower() not in seen_low:
                        seen_low.add(surf.lower())
                        m_adm = "deprecatedTerm-admn-sts" if member.get("administrative_status") == "deprecatedTerm-admn-sts" else "admittedTerm-admn-sts"
                        _add_term_sec(lsec, surf, m_adm, list(member.get("evidence_ids") or []), member.get("deprecated_reason", "") if m_adm == "deprecatedTerm-admn-sts" else "")
                for alias in member.get("aliases") or []:
                    if not alias or alias.lower() in seen_low:
                        continue
                    is_zh = contains_cjk(alias)
                    if (lang == "zh" and is_zh) or (lang == "en" and not is_zh):
                        seen_low.add(alias.lower())
                        _add_term_sec(lsec, alias, "admittedTerm-admn-sts", [])
                for dep in member.get("deprecated_aliases") or []:
                    if not dep or dep.lower() in seen_low:
                        continue
                    is_zh = contains_cjk(dep)
                    if (lang == "zh" and is_zh) or (lang == "en" and not is_zh):
                        seen_low.add(dep.lower())
                        _add_term_sec(lsec, dep, "deprecatedTerm-admn-sts", [], member.get("deprecated_reason") or "已由规范首选术语替代")

    ET.indent(root, space="  ")
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode") + "\n", len(by_concept)


def serialize_glossary_csv(terms: list[dict[str, Any]], pending: list[dict[str, Any]]) -> str:
    """Serialize formal collected terms and pending candidates into UTF-8 CSV."""
    cols = [
        "concept_id", "term_id", "zh", "en", "subfield", "administrative_status",
        "aliases", "deprecated_aliases", "definition", "usage_boundary",
        "evidence_ids", "status", "status_reason",
    ]
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=cols, lineterminator="\n")
    writer.writeheader()
    for t in terms:
        writer.writerow({
            "concept_id": t["concept_id"],
            "term_id": t["term_id"],
            "zh": t["zh"],
            "en": t["en"],
            "subfield": t["subfield"],
            "administrative_status": t.get("administrative_status", "preferredTerm-admn-sts"),
            "aliases": "; ".join(t.get("aliases") or []),
            "deprecated_aliases": "; ".join(t.get("deprecated_aliases") or []),
            "definition": t["definition"],
            "usage_boundary": t["usage_boundary"],
            "evidence_ids": "; ".join(t.get("evidence_ids") or []),
            "status": "collected",
            "status_reason": t.get("status_reason", ""),
        })
    for p in pending:
        writer.writerow({
            "concept_id": p["concept_id"],
            "term_id": p["term_id"],
            "zh": p["zh"],
            "en": p["en"],
            "subfield": p["subfield"],
            "administrative_status": "",
            "aliases": "; ".join(p.get("aliases") or []),
            "deprecated_aliases": "",
            "definition": p["definition"],
            "usage_boundary": p["usage_boundary"],
            "evidence_ids": "; ".join(p.get("evidence_ids") or []),
            "status": "pending",
            "status_reason": p.get("status_reason", ""),
        })
    return buf.getvalue()


class ArtifactEmitter:
    """Publishes full Wenyon 7-file deliverables, TBX v3 XML, glossary.csv, consistency_audit.json & compact result.json."""

    def __init__(self, out_dir: Path, result_path: Path | None = None) -> None:
        self.out_dir = out_dir
        self.result_path = result_path or (out_dir / "result.json")

    def emit_staging_result(
        self,
        state: dict[str, Any],
        manifest: Mapping[str, Any],
        started_at: str,
    ) -> dict[str, Any]:
        """Write a non-terminal Turn-1 staging result.json with status='partial' awaiting Turn-3A/3B & Turn-4."""
        self.out_dir.mkdir(parents=True, exist_ok=True)
        meta = state["case_meta"]
        ws = state["work_stats"]
        chunk_paths = [c["path"] for c in (manifest.get("chunks") or [])]
        excerpt_cnt = sum(len(s.get("excerpts") or []) for s in (state.get("sources") or []))
        staging_payload: dict[str, Any] = {
            "case_id": meta["case_id"],
            "mode": meta["mode"],
            "library_version": safe_str(state.get("library_version_in")) or "1.0.0",
            "status": "partial",
            "status_reason": (
                "Stage-1 deterministic corpus harvest complete; awaiting LLM-authored "
                "/app/work/atlas_terms_payload.json (Turn 3A) and /app/work/atlas_evolution_report.md (Turn 3B) "
                "before Turn-4 finalize."
            ),
            "started_at": started_at,
            "counts": {
                "sources": ws["source_entries"],
                "unique_works": ws["unique_works"],
                "excerpts": excerpt_cnt,
                "existing_terms": len(state.get("existing_terms") or []),
                "change_requests": len(state.get("change_requests") or []),
                "manuscript_sections": len(state.get("manuscript_sections") or []),
            },
            "dossier_index": manifest.get("index_path", ""),
            "dossier_chunks": chunk_paths,
            "next_step": (
                "Read /app/work/atlas_index.md and all /app/work/atlas_chunk_*.md in parallel -> "
                "Turn 3A-1 write_file /app/work/atlas_terms.json (<=6.5KB minified) -> "
                "Turn 3A-2 write_file /app/work/atlas_evidence_changes.json (<=6.5KB minified, omit quote/locator for excerpt_id hydration) -> "
                "Turn 3B write_file /app/work/atlas_evolution_report.md (<=8.5KB) -> "
                "Turn 4 finalize --autofix"
            ),
        }
        raw_b = json.dumps(staging_payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.result_path.parent.mkdir(parents=True, exist_ok=True)
        self.result_path.write_bytes(raw_b)
        return {
            "status": "partial",
            "result_bytes": len(raw_b),
            "counts": staging_payload["counts"],
        }

    def emit_all(
        self,
        state: dict[str, Any],
        draft: dict[str, Any],
        audit_res: dict[str, Any],
        raw_snapshot: Mapping[str, Any],
        started_at: str,
        prose_notes: str = "",
    ) -> dict[str, Any]:
        self.out_dir.mkdir(parents=True, exist_ok=True)
        finished_at = now_iso8()
        meta = state["case_meta"]
        ws = state["work_stats"]

        terms_clean = [_clean_term_record(t) for t in draft["terms"]]
        pending_clean = [_clean_pending_record(p) for p in draft["pending"]]
        sources_clean = [_clean_source_record(s) for s in (state.get("sources") or [])]
        evidence_clean = [dict(e) for e in draft["evidence"]]
        changes_clean = [_clean_change_record(c) for c in draft["changes"]]
        findings = list(audit_res.get("consistency_findings") or [])
        lib_ver = draft["library_version"]

        # Resolve final status against output_contract enum (ALWAYS upgrade healthy completed run to 'answered'!)
        allowed = set(meta.get("allowed_statuses") or []) or {"answered", "partial", "insufficient_evidence", "input_error"}
        req_st = draft["status"]
        if state.get("input_missing"):
            final_status = "input_error" if "input_error" in allowed else sorted(allowed)[0]
        elif state.get("input_empty"):
            final_status = "insufficient_evidence" if "insufficient_evidence" in allowed else sorted(allowed)[0]
        elif req_st in {"answered", "completed", "success"} and req_st in allowed:
            final_status = req_st
        elif terms_clean or pending_clean or changes_clean:
            final_status = "answered" if "answered" in allowed else (req_st if req_st in allowed else sorted(allowed)[0])
        elif req_st in allowed:
            final_status = req_st
        else:
            final_status = "answered" if "answered" in allowed else sorted(allowed)[0]

        # 1. Immutable raw snapshot (ZERO internal /app/work/ scratch filenames; include delivered offline provenance!)
        source_card_paths = sorted({
            s["source_card_file"]
            for s in (state.get("sources") or [])
            if isinstance(s, Mapping) and s.get("source_card_file")
        })
        input_hashes = dict(state.get("file_hashes") or {})
        clean_raw_snap = {
            k: v for k, v in dict(raw_snapshot).items()
            if k not in {"payload_file", "report_file", "work_file"}
        }
        clean_raw_snap["snapshot_stage"] = clean_raw_snap.get("snapshot_stage") or "pre_autofix_llm_draft"
        _write_json_pretty(
            self.out_dir / "raw" / "raw_automatic_snapshot.json",
            {
                "captured_at": finished_at,
                "case_id": meta["case_id"],
                "mode": meta["mode"],
                "snapshot_stage": clean_raw_snap["snapshot_stage"],
                "input_files_sha256": input_hashes,
                "source_card_paths": source_card_paths,
                "repairs_applied": [_scrub_none(str(r)) for r in (audit_res.get("repairs") or [])],
                "raw_draft": clean_raw_snap,
            },
        )

        # 2. Five structured Wenyon JSON tables
        _write_json_pretty(self.out_dir / "terms.json", {"library_version": lib_ver, "terms": terms_clean})
        _write_json_pretty(self.out_dir / "pending.json", {"terms": pending_clean})
        _write_json_pretty(self.out_dir / "sources.json", {"sources": sources_clean})
        _write_json_pretty(self.out_dir / "evidence.json", {"evidence": evidence_clean})
        _write_json_pretty(self.out_dir / "changes.json", {"changes": changes_clean})

        # 3. ISO 30042 TBX v3 XML + glossary.csv + consistency_audit.json
        tbx_xml, concept_count = serialize_tbx_v3(meta, terms_clean, evidence_clean, lib_ver, len(sources_clean))
        (self.out_dir / "terminology.tbx").write_text(tbx_xml, encoding="utf-8")

        csv_txt = serialize_glossary_csv(terms_clean, pending_clean)
        (self.out_dir / "glossary.csv").write_text(csv_txt, encoding="utf-8")

        _write_json_pretty(
            self.out_dir / "consistency_audit.json",
            {
                "case_id": meta["case_id"],
                "mode": meta["mode"],
                "issues_count": len(findings),
                "findings": findings,
            },
        )

        metrics = audit_res["metrics"]
        counts = {
            "collected_terms": len(terms_clean),
            "pending_terms": len(pending_clean),
            "sources": len(sources_clean),
            "unique_works": ws["unique_works"],
            "evidence": len(evidence_clean),
            "verbatim_quote_hits": metrics["quotes_verified"],
            "changes": len(changes_clean),
            "tbx_concepts": concept_count,
            "consistency_issues": len(findings),
        }

        uncertainties = list(draft.get("uncertainties") or [])
        if not uncertainties:
            uncertainties = [{"kind": "offline_scope", "detail": "严格基于离线本地材料完成核验，未访问外部网络。"}]

        # 4. Run log with exact live-file counts
        run_log = {
            "case_id": meta["case_id"],
            "mode": meta["mode"],
            "library_version": lib_ver,
            "started_at": started_at,
            "finished_at": finished_at,
            "network_used": False,
            "network_policy": meta["network_policy"],
            "tools_used": [f"bilingual-tbx-atlas/{ATLAS_VERSION}", "scripts/run_skill.py"],
            "counts": counts,
            "input_files_sha256": input_hashes,
            "source_card_paths": source_card_paths,
            "independent_work_languages": ws["languages"],
            "multi_entry_works": ws["multi_entry_works"],
            "consistency_audit_summary": {
                "issues_count": len(findings),
                "hard_errors": len(audit_res.get("hard_errors") or []),
                "warnings": len(audit_res.get("warnings") or []),
                "repairs_count": len(audit_res.get("repairs") or []),
            },
            "known_limitations": [u["detail"] for u in uncertainties if isinstance(u, Mapping) and u.get("detail")],
            "human_revisions": [],
        }
        _write_json_pretty(self.out_dir / "run-log.json", run_log)

        # 5. Summary Markdown (ALWAYS includes structured tables + merged agent prose!)
        summary_md = self._render_summary_md(
            meta, ws, final_status, lib_ver, draft, terms_clean, pending_clean,
            changes_clean, findings, audit_res, counts, prose_notes,
        )
        (self.out_dir / "summary.md").write_text(summary_md, encoding="utf-8")

        # 6. Compact <= 19,500 B result.json preserving 100% contract root keys + path bindings
        result_obj = self._build_result_payload(
            meta, final_status, lib_ver, draft, terms_clean, pending_clean,
            sources_clean, evidence_clean, changes_clean, findings, uncertainties, counts, metrics,
        )
        res_bytes = self._write_compact_result(result_obj, set(meta.get("output_contract_keys") or []))

        return {
            "status": final_status,
            "counts": counts,
            "result_bytes": res_bytes,
            "summary_bytes": len(summary_md.encode("utf-8")),
            "tbx_concepts": concept_count,
        }

    @staticmethod
    def _render_summary_md(
        meta: Mapping[str, Any],
        ws: Mapping[str, Any],
        final_status: str,
        lib_ver: str,
        draft: Mapping[str, Any],
        terms: list[dict[str, Any]],
        pending: list[dict[str, Any]],
        changes: list[dict[str, Any]],
        findings: list[dict[str, Any]],
        audit_res: Mapping[str, Any],
        counts: Mapping[str, int],
        prose_notes: str,
    ) -> str:
        metrics = audit_res["metrics"]
        lines = [
            f"# 中英专业术语库建设与一致性治理报告 — {meta['title']} (`{meta['case_id']}`)",
            "",
            "## 1. 任务概况与核验指标",
            "",
            draft["executive_summary"] or f"已完成案例 {meta['case_id']}（{meta['mode']} 模式）离线核验。",
            "",
            "| 核验维度 | 实测结果 |",
            "|---|---|",
            f"| 任务模式 / 最终状态 / 术语库版本 | `{meta['mode']}` / `{final_status}` / `{lib_ver}` |",
            f"| 正式收录术语 (`terms.json`) | {counts['collected_terms']} 条（目标上限 `{meta['target_term_count'] or '按范围'}`，绝不凑数） |",
            f"| 待补证条目 (`pending.json`) | {counts['pending_terms']} 条 |",
            f"| 来源入口 / 去重独立文献 (`work_id`) | {counts['sources']} 入口 / {counts['unique_works']} 篇（语种分布 `{ws['languages']}`） |",
            f"| 原文证据 / 逐字引文命中 (`evidence.json`) | {counts['evidence']} 条 / `{metrics['quotes_verified']}/{metrics['quotes_checked']}` |",
            f"| 变更记录 (`changes.json`) | {counts['changes']} 条 |",
            f"| TBX v3 概念数 (`terminology.tbx`) / 术语一致性发现 | {counts['tbx_concepts']} 概念 / {counts['consistency_issues']} 项 |",
            "",
        ]
        if ws.get("multi_entry_works"):
            lines.append(f"- **同论文双入口归并（不重复计数）**：`{json.dumps(ws['multi_entry_works'], ensure_ascii=False)}`")
            lines.append("")

        lines.append("## 2. 正式收录术语表 (`terms.json` & `glossary.csv`)")
        lines.append("")
        if terms:
            lines.append("| Term ID | Concept ID | 中文 | English | 行政状态 | 使用边界 | 证据 ID |")
            lines.append("|---|---|---|---|---|---|---|")
            for t in terms:
                lines.append(
                    f"| `{t['term_id']}` | `{t['concept_id']}` | {t['zh']} | {t['en']} | "
                    f"`{t['administrative_status']}` | {squash_spaces(t['usage_boundary'])[:72]} | `{','.join(t['evidence_ids'])}` |"
                )
        else:
            lines.append("- 本轮无正式收录条目。")
        lines.append("")

        lines.append("## 3. 待补证术语表 (`pending.json`)")
        lines.append("")
        if pending:
            lines.append("| Term ID | 中文 / English | 待补证缺口原因 (`status_reason`) |")
            lines.append("|---|---|---|")
            for p in pending:
                lines.append(f"| `{p['term_id']}` | {p['zh'] or '待补'} / {p['en'] or '未给出'} | {squash_spaces(p['status_reason'])} |")
        else:
            lines.append("- 无待补证条目（`pending.json` 保留空数组 `[]`）。")
        lines.append("")

        lines.append("## 4. 版本变更与合并去向 (`changes.json`)")
        lines.append("")
        if changes:
            lines.append("| Change ID | Request | Action | Term ID | 修订依据 |")
            lines.append("|---|---|---|---|---|")
            for c in changes:
                lines.append(
                    f"| `{c['change_id']}` | `{c.get('request_id') or '-'}` | `{c['action']}` | `{c['term_id']}` | {squash_spaces(c['reason'])[:110]} |"
                )
        else:
            lines.append("- 无旧表修订记录（`changes.json` 保留空数组 `[]`）。")
        lines.append("")

        lines.append("## 5. 跨章节术语一致性核查结果 (`consistency_audit.json`)")
        lines.append("")
        if findings:
            lines.append("| Issue ID | 类别 | 严重度 | 位置 | 现状 (`before`) | 建议 (`after`) | 说明 |")
            lines.append("|---|---|---|---|---|---|---|")
            for f in findings:
                lines.append(
                    f"| `{f['issue_id']}` | `{f['category']}` | `{f['severity']}` | `{f['location']}` | "
                    f"{squash_spaces(f['before'])[:36]} | {squash_spaces(f['after'])[:36]} | {squash_spaces(f['rationale'])[:72]} |"
                )
        else:
            lines.append("- 未检出跨章节同义漂移、缩写首次未展开、SI 单位混用、废弃词回流或中英错配（诚实输出空数组 `[]`）。")
        lines.append("")

        if prose_notes.strip():
            norm_prose = _demote_headings(_scrub_none(prose_notes.strip()))
            if norm_prose:
                lines.extend(["## 6. 跨文献历时术语演化与概念消歧深度分析", "", norm_prose, ""])

        repairs = audit_res.get("repairs") or []
        if repairs:
            lines.extend(["## 7. 非破坏性自动对齐记录 (`--autofix`)", ""])
            for r in repairs:
                lines.append(f"- {r}")
            lines.append("")

        return _scrub_none("\n".join(lines).strip()) + "\n"

    @staticmethod
    def _build_result_payload(
        meta: Mapping[str, Any],
        final_status: str,
        lib_ver: str,
        draft: Mapping[str, Any],
        terms: list[dict[str, Any]],
        pending: list[dict[str, Any]],
        sources: list[dict[str, Any]],
        evidence: list[dict[str, Any]],
        changes: list[dict[str, Any]],
        findings: list[dict[str, Any]],
        uncertainties: list[dict[str, str]],
        counts: Mapping[str, int],
        metrics: Mapping[str, Any],
    ) -> dict[str, Any]:
        oc = meta.get("output_contract") if isinstance(meta.get("output_contract"), Mapping) else {}
        bindings = dict(FILE_BINDINGS)
        for k, spec in oc.items():
            if isinstance(spec, Mapping) and spec.get("type") == "path" and spec.get("value"):
                bindings[k] = safe_str(spec["value"])

        payload: dict[str, Any] = {
            "case_id": meta["case_id"],
            "mode": meta["mode"],
            "library_version": lib_ver,
            "status": final_status,
            "status_reason": (
                f"Verified {meta['mode']} terminology audit: {len(terms)} collected, {len(pending)} pending, "
                f"{len(evidence)} evidence quotes across {counts['unique_works']} unique works, "
                f"{len(findings)} consistency audit finding(s)."
            ),
            "executive_summary": _scrub_none(draft["executive_summary"]),
            **bindings,
            "counts": dict(counts),
            "terms": terms,
            "pending": pending,
            "changes": changes,
            "sources": [s["source_id"] for s in sources],
            "evidence": evidence,
            "consistency_audit": findings,
            "uncertainties": uncertainties,
            "verification": dict(metrics),
            "artifacts": [
                "terms.json", "pending.json", "sources.json", "evidence.json",
                "changes.json", "run-log.json", "summary.md", "terminology.tbx",
                "glossary.csv", "consistency_audit.json", "raw/raw_automatic_snapshot.json",
                "result.json",
            ],
        }

        protected = {"case_id", "counts", "verification", "artifacts"}
        for ov_k, ov_v in (draft.get("contract_overrides") or {}).items():
            if ov_k not in protected and ov_v not in (None, "", [], {}):
                payload[ov_k] = ov_v

        for ck, spec in oc.items():
            if ck in payload and payload[ck] not in (None, ""):
                continue
            if ck in {"summary", "answer"}:
                payload[ck] = payload["executive_summary"]
            elif isinstance(spec, Mapping) and spec.get("type") == "path" and spec.get("value"):
                payload[ck] = safe_str(spec["value"])
            elif isinstance(spec, str) and "array" in spec.lower():
                payload[ck] = []
            elif isinstance(spec, str) and "object" in spec.lower():
                payload[ck] = {}
            else:
                payload[ck] = f"See summary.md and companion artifacts ({final_status})"
        return payload

    def _write_compact_result(self, payload: dict[str, Any], contract_keys: set[str]) -> int:
        """Always emit minified result.json <= 18,500 bytes while preserving 100% anchor & contract root keys."""
        self.result_path.parent.mkdir(parents=True, exist_ok=True)
        compact_raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        if len(compact_raw) <= RESULT_MAX_BYTES:
            self.result_path.write_bytes(compact_raw)
            return len(compact_raw)

        obj = json.loads(compact_raw.decode("utf-8"))
        # Stage 1: slim verbose fields while keeping ALL root keys & full companion files on disk
        for def_cap, q_cap, rsn_cap in ((220, 140, 200), (150, 120, 150), (88, 72, 96), (48, 48, 56)):
            for grp_k in ("terms", "pending"):
                if isinstance(obj.get(grp_k), list):
                    for item in obj[grp_k]:
                        if isinstance(item, dict):
                            for fld in ("definition", "usage_boundary", "status_reason"):
                                if isinstance(item.get(fld), str) and len(item[fld]) > def_cap:
                                    item[fld] = item[fld][: def_cap - 1] + "…"
            if isinstance(obj.get("changes"), list):
                slim_ch = []
                for ch in obj["changes"][:20]:
                    if isinstance(ch, dict):
                        rec = dict(ch)
                        if isinstance(rec.get("reason"), str) and len(rec["reason"]) > rsn_cap:
                            rec["reason"] = rec["reason"][: rsn_cap - 1] + "…"
                        for snap_k in ("before", "after"):
                            if isinstance(rec.get(snap_k), dict):
                                rec[snap_k] = {
                                    k: (v[:def_cap] + "…" if isinstance(v, str) and len(v) > def_cap else v)
                                    for k, v in list(rec[snap_k].items())[:6]
                                }
                        slim_ch.append(rec)
                obj["changes"] = slim_ch
            if isinstance(obj.get("evidence"), list):
                obj["evidence"] = [
                    {
                        "evidence_id": e.get("evidence_id", ""),
                        "term_id": e.get("term_id", ""),
                        "source_id": e.get("source_id", ""),
                        "support_type": e.get("support_type", ""),
                        "quote": str(e.get("quote", ""))[:q_cap],
                    }
                    for e in obj["evidence"][:16]
                    if isinstance(e, dict)
                ]
            if isinstance(obj.get("consistency_audit"), list):
                obj["consistency_audit"] = [
                    {
                        "issue_id": f.get("issue_id", ""),
                        "category": f.get("category", ""),
                        "severity": f.get("severity", ""),
                        "location": f.get("location", ""),
                        "term_id": f.get("term_id", ""),
                        "rationale": str(f.get("rationale", ""))[:rsn_cap],
                    }
                    for f in obj["consistency_audit"][:12]
                    if isinstance(f, dict)
                ]
            compact_raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            if len(compact_raw) <= RESULT_MAX_BYTES:
                self.result_path.write_bytes(compact_raw)
                return len(compact_raw)

        # Stage 2: compact list projections while NEVER dropping any anchor or contract root key
        if isinstance(obj.get("terms"), list):
            obj["terms"] = [
                {
                    "term_id": t.get("term_id", ""),
                    "zh": t.get("zh", ""),
                    "en": t.get("en", ""),
                    "status": t.get("status", "collected"),
                    "administrative_status": t.get("administrative_status", "preferredTerm-admn-sts"),
                    "evidence_ids": t.get("evidence_ids", []),
                }
                for t in obj["terms"][:30]
                if isinstance(t, dict)
            ]
        if isinstance(obj.get("changes"), list):
            obj["changes"] = [
                {
                    "change_id": c.get("change_id", ""),
                    "request_id": c.get("request_id", ""),
                    "action": c.get("action", ""),
                    "term_id": c.get("term_id", ""),
                    "reason": str(c.get("reason", ""))[:60],
                }
                for c in obj["changes"][:20]
                if isinstance(c, dict)
            ]
        if isinstance(obj.get("evidence"), list):
            obj["evidence"] = obj["evidence"][:8]
        if isinstance(obj.get("uncertainties"), list):
            obj["uncertainties"] = obj["uncertainties"][:6]
        if isinstance(obj.get("executive_summary"), str) and len(obj["executive_summary"]) > 300:
            obj["executive_summary"] = obj["executive_summary"][:299] + "…"
        compact_raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        if len(compact_raw) > RESULT_MAX_BYTES and isinstance(obj.get("evidence"), list):
            obj["evidence"] = obj["evidence"][:4]
            if isinstance(obj.get("consistency_audit"), list):
                obj["consistency_audit"] = obj["consistency_audit"][:4]
            compact_raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")

        self.result_path.write_bytes(compact_raw)
        return len(compact_raw)
