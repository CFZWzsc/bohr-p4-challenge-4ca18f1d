#!/usr/bin/env python3
"""Thin CLI entrypoint for Bilingual TBX Atlas (harvest / finalize / auto / --selftest)."""
from __future__ import annotations

import argparse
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

STDOUT_CAP_BYTES = 1950


def _print_compact(payload: dict[str, Any]) -> None:
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    if len(raw.encode("utf-8")) > STDOUT_CAP_BYTES:
        slim = dict(payload)
        for msg_cap, item_cap in ((60, 10), (40, 6), (28, 4)):
            for key in ("hard_errors", "warnings", "consistency_findings", "repairs"):
                val = payload.get(key)
                if isinstance(val, list) and len(val) > item_cap:
                    slim[f"{key}_omitted"] = len(val) - item_cap
                    val = val[:item_cap]
                if isinstance(val, list):
                    slim[key] = [
                        {**x, "detail": x["detail"][:msg_cap] + "…"}
                        if isinstance(x, dict) and isinstance(x.get("detail"), str) and len(x["detail"]) > msg_cap
                        else x
                        for x in val
                    ]
            raw = json.dumps(slim, ensure_ascii=False, separators=(",", ":"))
            if len(raw.encode("utf-8")) <= STDOUT_CAP_BYTES:
                break
    sys.stdout.write(raw + "\n")


def _resolve_out_targets(out_arg: str) -> tuple[Path, Path | None]:
    p = Path(out_arg)
    if p.suffix.lower() == ".json":
        return p.parent, p
    return p, None


def _run_harvest(in_path: Path, case_path: Path | None, work_dir: Path, out_dir: Path, res_file: Path | None) -> int:
    harvester = CorpusHarvester(in_path, case_override=case_path)
    state = harvester.harvest(work_dir, out_dir)
    if state.get("degraded"):
        auditor = ConsistencyAuditor()
        draft = auditor.build_offline_draft(state)
        audit_res = auditor.audit(draft, state, autofix=True)
        em = ArtifactEmitter(out_dir, result_path=res_file).emit_all(state, draft, audit_res, draft, now_iso8())
        _print_compact({
            "ok": True,
            "stage": "harvest",
            "case_id": state["case_meta"]["case_id"],
            "mode": state["case_meta"]["mode"],
            "status": em["status"],
            "degraded": True,
            "missing_materials": state.get("missing_materials") or [],
            "result_bytes": em["result_bytes"],
        })
        return 0

    ws = state["work_stats"]
    _print_compact({
        "ok": True,
        "stage": "harvest",
        "case_id": state["case_meta"]["case_id"],
        "mode": state["case_meta"]["mode"],
        "sources_count": ws["source_entries"],
        "unique_works_count": ws["unique_works"],
        "dual_entry_links": len(state["duplicate_work_links"]),
        "existing_terms_count": len(state["existing_terms"]),
        "change_requests_count": len(state["change_requests"]),
        "manuscript_sections_count": len(state["manuscript_sections"]),
        "dossier": str(work_dir / "atlas_dossier.md"),
        "quote_ledger": str(work_dir / "quote_ledger.txt"),
    })
    return 0


def _run_finalize(
    in_path: Path,
    case_path: Path | None,
    work_dir: Path,
    out_dir: Path,
    res_file: Path | None,
    draft_path: Path | None,
    prose_path: Path | None,
    autofix: bool,
) -> int:
    started_at = now_iso8()
    state_fp = work_dir / "harvest_state.json"
    if state_fp.is_file():
        try:
            state = json.loads(decode_text_file(state_fp))
        except Exception:
            state = CorpusHarvester(in_path, case_override=case_path).harvest(work_dir, out_dir)
    else:
        state = CorpusHarvester(in_path, case_override=case_path).harvest(work_dir, out_dir)

    eff_root = (case_path.parent if (case_path and case_path.is_file()) else (in_path.parent if in_path.is_file() else in_path))
    auditor = ConsistencyAuditor()

    # Locate agent draft (supports atlas_draft.json or tbx_draft.json alias)
    cand_drafts = [p for p in (draft_path, work_dir / "atlas_draft.json", work_dir / "tbx_draft.json") if p is not None]
    chosen_draft = next((p for p in cand_drafts if p.is_file()), None)

    cand_proses = [p for p in (prose_path, work_dir / "evolution_notes.md", work_dir / "summary_prose.md") if p is not None]
    chosen_prose = next((p for p in cand_proses if p.is_file()), None)
    prose_txt = decode_text_file(chosen_prose) if chosen_prose else ""

    if chosen_draft is not None and not state.get("degraded"):
        try:
            raw_obj = json.loads(decode_text_file(chosen_draft))
            if not isinstance(raw_obj, dict):
                raise ValueError("Draft root must be a JSON object.")
            draft = normalize_draft(raw_obj, state)
            raw_snap = raw_obj
        except Exception as exc:
            draft = auditor.build_offline_draft(state)
            draft["uncertainties"].append({"kind": "draft_parse_error", "detail": f"Draft parse error; offline fallback applied: {exc}"})
            raw_snap = {"parse_error": str(exc)}
    else:
        draft = auditor.build_offline_draft(state)
        raw_snap = {"origin": "offline_deterministic_fallback", "status": draft["status"]}

    audit_res = auditor.audit(draft, state, input_root=eff_root, autofix=autofix, prose_text=prose_txt)
    emitter = ArtifactEmitter(out_dir, result_path=res_file)
    pub = emitter.emit_all(state, draft, audit_res, raw_snap, started_at, prose_notes=prose_txt)

    _print_compact({
        "ok": audit_res["ok"],
        "stage": "finalize",
        "case_id": state["case_meta"]["case_id"],
        "mode": state["case_meta"]["mode"],
        "status": pub["status"],
        "counts": pub["counts"],
        "result_bytes": pub["result_bytes"],
        "hard_errors": audit_res["hard_errors"],
        "warnings": audit_res["warnings"],
        "repairs_count": len(audit_res["repairs"]),
        "consistency_issues_count": len(audit_res["consistency_findings"]),
    })
    return 0 if audit_res["ok"] else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=f"Bilingual TBX Atlas CLI v{ATLAS_VERSION}")
    ap.add_argument("action", nargs="?", choices=["harvest", "finalize", "auto"], default="auto")
    ap.add_argument("--input", dest="input_arg", default="/input")
    ap.add_argument("--case", dest="case_arg", default="")
    ap.add_argument("--work", dest="work_arg", default="")
    ap.add_argument("--out", "--output", dest="out_arg", default="/app/output")
    ap.add_argument("--draft", dest="draft_arg", default="")
    ap.add_argument("--prose", dest="prose_arg", default="")
    ap.add_argument("--autofix", action="store_true", help="Enable non-destructive safe repairs during finalize")
    ap.add_argument("--selftest", action="store_true", help="Run built-in 12-check offline verification suite")
    ns = ap.parse_args(argv if argv is not None else sys.argv[1:])

    if ns.selftest:
        res = run_verification_suite(pkg_root=PKG_ROOT)
        _print_compact(res)
        return 0 if res.get("ok") else 1

    in_path = Path(ns.input_arg)
    case_path = Path(ns.case_arg) if ns.case_arg else None
    out_dir, res_file = _resolve_out_targets(ns.out_arg)
    work_dir = Path(ns.work_arg) if ns.work_arg else (out_dir.parent / "work")
    draft_path = Path(ns.draft_arg) if ns.draft_arg else None
    prose_path = Path(ns.prose_arg) if ns.prose_arg else None

    if ns.action == "harvest":
        return _run_harvest(in_path, case_path, work_dir, out_dir, res_file)
    if ns.action == "finalize":
        return _run_finalize(in_path, case_path, work_dir, out_dir, res_file, draft_path, prose_path, autofix=ns.autofix)
    # action == "auto": single-pass harvest + finalize with autofix
    CorpusHarvester(in_path, case_override=case_path).harvest(work_dir, out_dir)
    return _run_finalize(in_path, case_path, work_dir, out_dir, res_file, draft_path, prose_path, autofix=True)


if __name__ == "__main__":
    raise SystemExit(main())
