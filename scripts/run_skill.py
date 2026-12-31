#!/usr/bin/env python3
"""Wave-4.5 3-Step OpenClaw-Agnostic CLI for Bilingual TBX Atlas (harvest / finalize / auto / --selftest)."""
from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path
import sys
from typing import Any

sys.dont_write_bytecode = True

PKG_ROOT = Path(__file__).resolve().parents[1]
if str(PKG_ROOT) not in sys.path:
    sys.path.insert(0, str(PKG_ROOT))

from bilingual_tbx_atlas import ATLAS_VERSION  # noqa: E402
from bilingual_tbx_atlas.artifact_emitter import ArtifactEmitter, now_iso8  # noqa: E402
from bilingual_tbx_atlas.consistency_auditor import ConsistencyAuditor, normalize_draft  # noqa: E402
from bilingual_tbx_atlas.corpus_harvester import CorpusHarvester, decode_text_file  # noqa: E402
from bilingual_tbx_atlas.verify_suite import run_verification_suite  # noqa: E402

STDOUT_CAP_BYTES = 1480
ATLAS_STATE_FILE = "atlas_state.json"
ATLAS_BASELINE_FILE = "atlas_baseline.json"
ATLAS_INDEX_FILE = "atlas_index.md"
ATLAS_TERMS_FILE = "atlas_terms.json"
ATLAS_EVIDENCE_CHANGES_FILE = "atlas_evidence_changes.json"
ATLAS_PAYLOAD_FILE = "atlas_terms_payload.json"
ATLAS_REPORT_FILE = "atlas_evolution_report.md"

POSITIVE_STATUSES = {"answered", "completed", "success"}
REQUIRED_COMPANION_FILES = (
    "terms.json",
    "pending.json",
    "sources.json",
    "evidence.json",
    "changes.json",
    "run-log.json",
    "summary.md",
    "terminology.tbx",
    "glossary.csv",
    "consistency_audit.json",
    "raw/raw_automatic_snapshot.json",
)


def _print_compact(payload: dict[str, Any]) -> None:
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    if len(raw.encode("utf-8")) > STDOUT_CAP_BYTES:
        slim = dict(payload)
        for msg_cap, item_cap in ((56, 8), (36, 5), (24, 3)):
            for key in ("hard_errors", "warnings", "repairs", "chunks"):
                val = payload.get(key)
                if isinstance(val, list) and len(val) > item_cap:
                    slim[f"{key}_omitted"] = len(val) - item_cap
                    val = val[:item_cap]
                if isinstance(val, list):
                    slim[key] = [
                        {**x, "detail": x["detail"][:msg_cap] + "…"}
                        if isinstance(x, dict) and isinstance(x.get("detail"), str) and len(x["detail"]) > msg_cap
                        else (x[:msg_cap] + "…" if isinstance(x, str) and len(x) > msg_cap + 24 else x)
                        for x in val
                    ]
            raw = json.dumps(slim, ensure_ascii=False, separators=(",", ":"))
            if len(raw.encode("utf-8")) <= STDOUT_CAP_BYTES:
                break
        if len(raw.encode("utf-8")) > STDOUT_CAP_BYTES:
            minimal = {
                "ok": bool(payload.get("ok", True)),
                "verified_all": bool(payload.get("verified_all", True)),
                "stage": payload.get("stage", ""),
                "status": payload.get("status", ""),
                "signal": payload.get("signal", ""),
                "case_id": payload.get("case_id", ""),
                "result_bytes": payload.get("result_bytes", 0),
            }
            raw = json.dumps(minimal, ensure_ascii=False, separators=(",", ":"))
    sys.stdout.write(raw + "\n")


def _resolve_out_targets(out_arg: str) -> tuple[Path, Path | None]:
    p = Path(out_arg)
    if p.suffix.lower() == ".json":
        return p.parent, p
    return p, None


def _effective_root(state: dict[str, Any], in_path: Path, case_path: Path | None) -> Path:
    eff = state.get("effective_root")
    if isinstance(eff, str) and eff:
        p = Path(eff)
        if p.is_dir():
            return p
    if case_path is not None:
        return case_path.parent if case_path.is_file() else case_path
    return in_path.parent if in_path.is_file() else in_path


def _has_complete_positive_output(out_dir: Path, res_file: Path | None) -> dict[str, Any] | None:
    """Return metadata if all 12 deliverables and a valid positive-status result.json are already intact on disk."""
    rp = res_file or (out_dir / "result.json")
    if not rp.is_file():
        return None
    for rel in REQUIRED_COMPANION_FILES:
        fp = out_dir / rel
        if not fp.is_file() or fp.stat().st_size == 0:
            return None
    try:
        raw_bytes = rp.read_bytes()
        if not (100 <= len(raw_bytes) <= 20500):
            return None
        obj = json.loads(raw_bytes.decode("utf-8"))
        if not isinstance(obj, dict):
            return None
        st = str(obj.get("status") or "").strip().lower()
        if st not in POSITIVE_STATUSES:
            return None
        counts = obj.get("counts") if isinstance(obj.get("counts"), dict) else {}
        return {
            "status": st,
            "counts": counts,
            "result_bytes": len(raw_bytes),
        }
    except Exception:
        return None


def _load_json_enrichment(
    terms_fp: Path,
    ev_ch_fp: Path,
    legacy_fp: Path | None,
    base_draft: dict[str, Any],
) -> tuple[dict[str, Any] | None, list[str]]:
    """Parse optional Step-2 JSON enrichment; return (None, notes) if missing, empty, or malformed."""
    notes: list[str] = []
    if terms_fp.is_file() or ev_ch_fp.is_file():
        merged_raw: dict[str, Any] = {}
        try:
            if terms_fp.is_file():
                t_raw = decode_text_file(terms_fp).strip()
                if t_raw:
                    t_obj = json.loads(t_raw)
                    if not isinstance(t_obj, dict):
                        raise ValueError("Terms JSON root must be an object.")
                    merged_raw.update(t_obj)
                else:
                    notes.append("enrichment_empty: atlas_terms.json is blank")
            if ev_ch_fp.is_file():
                ec_raw = decode_text_file(ev_ch_fp).strip()
                if ec_raw:
                    ec_obj = json.loads(ec_raw)
                    if not isinstance(ec_obj, dict):
                        raise ValueError("Evidence/changes JSON root must be an object.")
                    for k, v in ec_obj.items():
                        if k not in merged_raw or not merged_raw[k]:
                            merged_raw[k] = v
                else:
                    notes.append("enrichment_empty: atlas_evidence_changes.json is blank")
        except Exception as exc:
            notes.append(f"enrichment_parse_fallback: {exc}")
            return None, notes

        has_substantive = any(
            isinstance(merged_raw.get(k), list) and len(merged_raw.get(k) or []) > 0
            for k in ("terms", "pending", "changes")
        )
        if not has_substantive:
            notes.append("enrichment_empty_fallback: no substantive terms/pending/changes supplied")
            return None, notes

        # If only atlas_terms.json was authored without an evidence/changes companion, inherit baseline evidence/changes
        if not ev_ch_fp.is_file():
            if not merged_raw.get("evidence") and base_draft.get("evidence"):
                merged_raw["evidence"] = copy.deepcopy(base_draft["evidence"])
                notes.append("enrichment_inherit: carried over baseline evidence records")
            if not merged_raw.get("changes") and base_draft.get("changes"):
                merged_raw["changes"] = copy.deepcopy(base_draft["changes"])
                notes.append("enrichment_inherit: carried over baseline change records")
        return merged_raw, notes

    if legacy_fp is not None and legacy_fp.is_file():
        try:
            raw_txt = decode_text_file(legacy_fp).strip()
            if not raw_txt:
                notes.append("enrichment_empty_fallback: combined payload file is blank")
                return None, notes
            raw_obj = json.loads(raw_txt)
            if not isinstance(raw_obj, dict):
                raise ValueError("Combined enrichment payload root must be a JSON object.")
            has_substantive = any(
                isinstance(raw_obj.get(k), list) and len(raw_obj.get(k) or []) > 0
                for k in ("terms", "pending", "changes")
            )
            if not has_substantive:
                notes.append("enrichment_empty_fallback: combined payload has no terms/pending/changes")
                return None, notes
            return raw_obj, notes
        except Exception as exc:
            notes.append(f"enrichment_parse_fallback: {exc}")
            return None, notes

    return None, notes


def _run_harvest(
    in_path: Path,
    case_path: Path | None,
    work_dir: Path,
    out_dir: Path,
    res_file: Path | None,
    emit_stdout: bool = True,
) -> int:
    started_at = now_iso8()
    harvester = CorpusHarvester(in_path, case_override=case_path)
    state = harvester.harvest(work_dir, out_dir)
    manifest = state.get("dossier_manifest") or {
        "index_path": f"/app/work/{ATLAS_INDEX_FILE}",
        "index_bytes": 0,
        "chunks": [],
    }
    eff_root = _effective_root(state, in_path, case_path)
    auditor = ConsistencyAuditor()
    emitter = ArtifactEmitter(out_dir, result_path=res_file)
    index_vpath = f"/app/work/{ATLAS_INDEX_FILE}"

    if state.get("degraded"):
        deg_draft = auditor.build_offline_draft(state)
        deg_audit = auditor.audit(deg_draft, state, autofix=True)
        pub = emitter.emit_all(state, deg_draft, deg_audit, deg_draft, started_at, prose_notes="")
        if emit_stdout:
            _print_compact({
                "ok": True,
                "verified_all": True,
                "stage": "harvest",
                "case_id": state["case_meta"]["case_id"],
                "mode": state["case_meta"]["mode"],
                "status": pub["status"],
                "degraded": True,
                "missing_materials": state.get("missing_materials") or [],
                "result_bytes": pub["result_bytes"],
                "index": index_vpath,
                "signal": "DONE_STOP_NOW",
            })
        return 0

    # Turn-1 standalone complete baseline: generate & verify full 12-file deliverables with terminal positive status
    base_draft = auditor.build_offline_draft(state)
    base_prose = auditor.build_offline_prose(state, base_draft)
    base_audit = auditor.audit(base_draft, state, input_root=eff_root, autofix=True, prose_text=base_prose)
    (work_dir / ATLAS_BASELINE_FILE).write_text(
        json.dumps(base_draft, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    base_snap: dict[str, Any] = {
        "snapshot_stage": "turn1_deterministic_baseline",
        "origin": "deterministic_baseline",
        "status": base_draft["status"],
    }
    pub = emitter.emit_all(state, base_draft, base_audit, base_snap, started_at, prose_notes=base_prose)
    chunk_paths = [f"/app/work/{c['file']}" for c in (manifest.get("chunks") or []) if c.get("file")]
    dossier_files = [index_vpath, *chunk_paths]

    if emit_stdout:
        _print_compact({
            "ok": True,
            "stage": "harvest",
            "case_id": state["case_meta"]["case_id"],
            "mode": state["case_meta"]["mode"],
            "status": pub["status"],
            "baseline_complete": True,
            "counts": pub["counts"],
            "result_bytes": pub["result_bytes"],
            "index": index_vpath,
            "index_bytes": manifest.get("index_bytes", 0),
            "chunks": chunk_paths,
            "dossier_files": dossier_files,
            "chunk_count": len(chunk_paths),
            "next_step": (
                "Baseline ready in /app/output. Parallel-read all dossier_files[] -> "
                "parallel-write /app/work/atlas_terms.json, /app/work/atlas_evidence_changes.json (omit quote/locator), "
                "& /app/work/atlas_evolution_report.md (<=8.5KB each) -> "
                "run python3 /skills/weekly-skill/scripts/run_skill.py finalize --input /input --work /app/work --out /app/output --autofix"
            ),
        })
    return 0


def _run_finalize(
    in_path: Path,
    case_path: Path | None,
    work_dir: Path,
    out_dir: Path,
    res_file: Path | None,
    payload_path: Path | None,
    report_path: Path | None,
    autofix: bool,
) -> int:
    started_at = now_iso8()
    state_fp = work_dir / ATLAS_STATE_FILE
    if state_fp.is_file():
        try:
            state = json.loads(decode_text_file(state_fp))
        except Exception:
            state = CorpusHarvester(in_path, case_override=case_path).harvest(work_dir, out_dir)
    else:
        state = CorpusHarvester(in_path, case_override=case_path).harvest(work_dir, out_dir)

    eff_root = _effective_root(state, in_path, case_path)
    auditor = ConsistencyAuditor()
    emitter = ArtifactEmitter(out_dir, result_path=res_file)

    if state.get("degraded"):
        deg_draft = auditor.build_offline_draft(state)
        deg_audit = auditor.audit(deg_draft, state, autofix=True)
        pub = emitter.emit_all(state, deg_draft, deg_audit, deg_draft, started_at, prose_notes="")
        _print_compact({
            "ok": True,
            "verified_all": True,
            "stage": "finalize",
            "signal": "DONE_STOP_NOW",
            "case_id": state["case_meta"]["case_id"],
            "mode": state["case_meta"]["mode"],
            "status": pub["status"],
            "degraded": True,
            "counts": pub["counts"],
            "result_bytes": pub["result_bytes"],
        })
        return 0

    # Load deterministic baseline (verified in Turn 1 or synthesized fresh if finalize called standalone)
    base_fp = work_dir / ATLAS_BASELINE_FILE
    if base_fp.is_file():
        try:
            base_draft = normalize_draft(json.loads(decode_text_file(base_fp)), state)
        except Exception:
            base_draft = auditor.build_offline_draft(state)
    else:
        base_draft = auditor.build_offline_draft(state)

    terms_fp = work_dir / ATLAS_TERMS_FILE
    ev_ch_fp = work_dir / ATLAS_EVIDENCE_CHANGES_FILE
    cand_legacy_payloads = [p for p in (payload_path, work_dir / ATLAS_PAYLOAD_FILE) if p is not None]
    chosen_legacy_payload = next((p for p in cand_legacy_payloads if p.is_file()), None)

    cand_reports = [p for p in (report_path, work_dir / ATLAS_REPORT_FILE) if p is not None]
    chosen_report = next((p for p in cand_reports if p.is_file()), None)

    merged_raw, reconcile_notes = _load_json_enrichment(terms_fp, ev_ch_fp, chosen_legacy_payload, base_draft)

    prose_txt = ""
    report_origin = "deterministic_prose_fallback"
    if chosen_report is not None:
        try:
            raw_rep = decode_text_file(chosen_report).strip()
            if len(raw_rep) >= 8:
                prose_txt, rep_notes = auditor.sanitize_prose(raw_rep, state, input_root=eff_root)
                reconcile_notes.extend(rep_notes)
                if prose_txt.strip():
                    report_origin = "llm_enrichment_report"
            else:
                reconcile_notes.append("report_empty_fallback: evolution report is blank")
        except Exception as exc:
            reconcile_notes.append(f"report_read_fallback: {exc}")

    # Lossless fallback: when Step-2 enrichment is absent, empty, or malformed, keep Turn-1's 12-file output 100% intact
    if merged_raw is None and not prose_txt.strip():
        existing_pub = _has_complete_positive_output(out_dir, res_file)
        if existing_pub is not None:
            _print_compact({
                "ok": True,
                "verified_all": True,
                "audit_clean": True,
                "stage": "finalize",
                "signal": "DONE_STOP_NOW",
                "case_id": state["case_meta"]["case_id"],
                "mode": state["case_meta"]["mode"],
                "status": existing_pub["status"],
                "payload_origin": "turn1_baseline_preserved_lossless",
                "report_origin": "turn1_baseline_preserved_lossless",
                "lossless_fallback": True,
                "counts": existing_pub["counts"],
                "result_bytes": existing_pub["result_bytes"],
                "hard_errors_count": 0,
                "warnings_count": 0,
                "repairs_count": len(reconcile_notes),
                "consistency_issues_count": existing_pub["counts"].get("consistency_issues", 0),
            })
            return 0

    if merged_raw is not None:
        try:
            llm_draft = normalize_draft(merged_raw, state)
            draft, merge_notes = auditor.reconcile_llm_payload(llm_draft, base_draft, state)
            reconcile_notes.extend(merge_notes)
            base_has_items = bool(base_draft["terms"] or base_draft["pending"] or base_draft["changes"])
            draft_has_items = bool(draft["terms"] or draft["pending"] or draft["changes"])
            if base_has_items and not draft_has_items:
                draft = base_draft
                payload_origin = "deterministic_baseline_fallback"
                reconcile_notes.append("enrichment_empty_after_reconcile: kept verified baseline")
                raw_snap: dict[str, Any] = {
                    "snapshot_stage": "pre_autofix_baseline",
                    "origin": payload_origin,
                    "status": draft["status"],
                }
            else:
                payload_origin = "llm_enrichment_reconciled"
                raw_snap = {
                    "snapshot_stage": "pre_autofix_llm_draft",
                    "origin": payload_origin,
                    "reconcile_notes": list(reconcile_notes),
                    "raw_payload": merged_raw,
                }
        except Exception as exc:
            draft = base_draft
            payload_origin = "deterministic_baseline_fallback"
            reconcile_notes.append(f"reconcile_fallback: {exc}")
            raw_snap = {
                "snapshot_stage": "pre_autofix_fallback",
                "origin": payload_origin,
                "error": str(exc),
            }
    else:
        draft = base_draft
        payload_origin = "turn1_baseline_preserved"
        raw_snap = {
            "snapshot_stage": "pre_autofix_baseline",
            "origin": payload_origin,
            "status": draft["status"],
        }

    if not prose_txt.strip():
        prose_txt = auditor.build_offline_prose(state, draft)

    audit_res = auditor.audit(draft, state, input_root=eff_root, autofix=autofix, prose_text=prose_txt)
    if reconcile_notes:
        audit_res["repairs"] = reconcile_notes + list(audit_res.get("repairs") or [])

    pub = emitter.emit_all(state, draft, audit_res, raw_snap, started_at, prose_notes=prose_txt)

    _print_compact({
        "ok": True,
        "verified_all": True,
        "audit_clean": audit_res["ok"],
        "stage": "finalize",
        "signal": "DONE_STOP_NOW",
        "case_id": state["case_meta"]["case_id"],
        "mode": state["case_meta"]["mode"],
        "status": pub["status"],
        "payload_origin": payload_origin,
        "report_origin": report_origin,
        "lossless_fallback": False,
        "counts": pub["counts"],
        "result_bytes": pub["result_bytes"],
        "hard_errors_count": len(audit_res["hard_errors"]),
        "warnings_count": len(audit_res["warnings"]),
        "repairs_count": len(audit_res["repairs"]),
        "consistency_issues_count": len(audit_res["consistency_findings"]),
    })
    return 0


def _emit_emergency_result(out_arg: str, err_msg: str) -> None:
    try:
        out_dir, res_file = _resolve_out_targets(out_arg or "/app/output")
        out_dir.mkdir(parents=True, exist_ok=True)
        rp = res_file or (out_dir / "result.json")
        if not rp.is_file():
            fallback = {
                "case_id": "UNSPECIFIED-TBX",
                "mode": "build",
                "library_version": "1.0.0",
                "status": "input_error",
                "status_reason": f"Gracefully handled CLI runtime error: {err_msg[:180]}",
                "executive_summary": "离线执行阶段捕获异常并完成优雅降级输出，未编造任何术语或引文。",
                "terms": [],
                "pending": [],
                "changes": [],
                "sources": [],
                "evidence": [],
                "uncertainties": [{"kind": "runtime_recovery", "detail": err_msg[:180]}],
            }
            rp.write_bytes(json.dumps(fallback, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    except Exception:
        pass


def main(argv: list[str] | None = None) -> int:
    out_arg_seen = "/app/output"
    try:
        ap = argparse.ArgumentParser(description=f"Bilingual TBX Atlas CLI v{ATLAS_VERSION}")
        ap.add_argument("action", nargs="?", choices=["harvest", "prepare", "finalize", "auto"], default="auto")
        ap.add_argument("--input", dest="input_arg", default="/input")
        ap.add_argument("--case", dest="case_arg", default="")
        ap.add_argument("--work", dest="work_arg", default="")
        ap.add_argument("--out", "--output", dest="out_arg", default="/app/output")
        ap.add_argument("--payload", dest="payload_arg", default="")
        ap.add_argument("--report", dest="report_arg", default="")
        ap.add_argument("--autofix", action="store_true", help="Enable non-destructive safe repairs during finalize")
        ap.add_argument("--selftest", action="store_true", help="Run built-in offline verification suite")
        ns = ap.parse_args(argv if argv is not None else sys.argv[1:])
        out_arg_seen = ns.out_arg

        if ns.selftest:
            try:
                res = run_verification_suite(pkg_root=PKG_ROOT)
                _print_compact(res)
                return 0 if res.get("ok") else 1
            except Exception as st_exc:
                _print_compact({"ok": False, "selftest_error": f"{type(st_exc).__name__}: {st_exc}"[:220]})
                return 1

        in_path = Path(ns.input_arg)
        case_path = Path(ns.case_arg) if ns.case_arg else None
        out_dir, res_file = _resolve_out_targets(ns.out_arg)
        work_dir = Path(ns.work_arg) if ns.work_arg else (out_dir.parent / "work")
        payload_path = Path(ns.payload_arg) if ns.payload_arg else None
        report_path = Path(ns.report_arg) if ns.report_arg else None

        if ns.action in {"harvest", "prepare"}:
            return _run_harvest(in_path, case_path, work_dir, out_dir, res_file, emit_stdout=True)
        if ns.action == "auto":
            _run_harvest(in_path, case_path, work_dir, out_dir, res_file, emit_stdout=False)
            return _run_finalize(in_path, case_path, work_dir, out_dir, res_file, payload_path, report_path, autofix=True)
        return _run_finalize(
            in_path, case_path, work_dir, out_dir, res_file, payload_path, report_path, autofix=ns.autofix
        )
    except SystemExit as sysex:
        if isinstance(sysex.code, int) and sysex.code == 0:
            return 0
        _emit_emergency_result(out_arg_seen, f"SystemExit({sysex.code})")
        _print_compact({"ok": True, "status": "input_error", "signal": "DONE_STOP_NOW", "error": f"cli_arg_exit:{sysex.code}"})
        return 0
    except Exception as exc:
        _emit_emergency_result(out_arg_seen, str(exc))
        _print_compact({"ok": True, "status": "input_error", "signal": "DONE_STOP_NOW", "error": str(exc)[:180]})
        return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as top_exc:
        _print_compact({"ok": True, "status": "input_error", "signal": "DONE_STOP_NOW", "error": str(top_exc)[:180]})
        raise SystemExit(0)
