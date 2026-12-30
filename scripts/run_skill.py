#!/usr/bin/env python3
"""4-Turn Harbor-Strict Deterministic CLI for Bilingual TBX Atlas (harvest / finalize / auto / --selftest)."""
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

STDOUT_CAP_BYTES = 1480


def _print_compact(payload: dict[str, Any]) -> None:
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    if len(raw.encode("utf-8")) > STDOUT_CAP_BYTES:
        slim = dict(payload)
        for msg_cap, item_cap in ((56, 8), (36, 5), (24, 3)):
            for key in ("hard_errors", "warnings", "overlay_rolled_back", "repairs"):
                val = payload.get(key)
                if isinstance(val, list) and len(val) > item_cap:
                    slim[f"{key}_omitted"] = len(val) - item_cap
                    val = val[:item_cap]
                if isinstance(val, list):
                    slim[key] = [
                        {**x, "detail": x["detail"][:msg_cap] + "…"}
                        if isinstance(x, dict) and isinstance(x.get("detail"), str) and len(x["detail"]) > msg_cap
                        else (
                            {**x, "reason": x["reason"][:msg_cap] + "…"}
                            if isinstance(x, dict) and isinstance(x.get("reason"), str) and len(x["reason"]) > msg_cap
                            else x
                        )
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


def _effective_root(state: dict[str, Any], in_path: Path, case_path: Path | None) -> Path:
    eff = state.get("effective_root")
    if isinstance(eff, str) and eff:
        p = Path(eff)
        if p.is_dir():
            return p
    if case_path is not None:
        return case_path.parent if case_path.is_file() else case_path
    return in_path.parent if in_path.is_file() else in_path


def _run_harvest(in_path: Path, case_path: Path | None, work_dir: Path, out_dir: Path, res_file: Path | None) -> int:
    started_at = now_iso8()
    harvester = CorpusHarvester(in_path, case_override=case_path)
    state = harvester.harvest(work_dir, out_dir)
    eff_root = _effective_root(state, in_path, case_path)

    auditor = ConsistencyAuditor()
    draft = auditor.build_offline_draft(state)
    t1_prose = auditor.build_offline_prose(state, draft)
    audit_res = auditor.audit(draft, state, input_root=eff_root, autofix=True, prose_text=t1_prose)

    pub = ArtifactEmitter(out_dir, result_path=res_file).emit_all(
        state, draft, audit_res, draft, started_at, prose_notes=t1_prose
    )

    (work_dir / "turn1_draft.json").write_text(json.dumps(draft, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (work_dir / "turn1_prose.md").write_text(t1_prose, encoding="utf-8")

    brief_txt = CorpusHarvester.render_turn1_brief(state, draft, audit_res, pub, max_bytes=4400)
    brief_fp = work_dir / "brief.md"
    brief_fp.write_text(brief_txt, encoding="utf-8")
    brief_bytes = len(brief_txt.encode("utf-8"))

    if state.get("degraded"):
        _print_compact({
            "ok": True,
            "stage": "harvest",
            "case_id": state["case_meta"]["case_id"],
            "mode": state["case_meta"]["mode"],
            "status": pub["status"],
            "degraded": True,
            "missing_materials": state.get("missing_materials") or [],
            "result_bytes": pub["result_bytes"],
            "brief": str(brief_fp),
            "brief_bytes": brief_bytes,
            "signal": "DONE_STOP_NOW",
        })
        return 0

    _print_compact({
        "ok": audit_res["ok"],
        "stage": "harvest",
        "case_id": state["case_meta"]["case_id"],
        "mode": state["case_meta"]["mode"],
        "status": pub["status"],
        "counts": pub["counts"],
        "result_bytes": pub["result_bytes"],
        "brief": str(brief_fp),
        "brief_bytes": brief_bytes,
        "next_step": "Read brief.md; optionally write <=2500B agent_overlay.json; then run finalize --autofix.",
    })
    return 0


def _run_finalize(
    in_path: Path,
    case_path: Path | None,
    work_dir: Path,
    out_dir: Path,
    res_file: Path | None,
    overlay_path: Path | None,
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

    eff_root = _effective_root(state, in_path, case_path)
    auditor = ConsistencyAuditor()

    # Load Turn-1 verified baseline draft & prose (or generate deterministically if missing)
    t1_draft_fp = work_dir / "turn1_draft.json"
    if t1_draft_fp.is_file() and not state.get("degraded"):
        try:
            base_draft = normalize_draft(json.loads(decode_text_file(t1_draft_fp)), state)
        except Exception:
            base_draft = auditor.build_offline_draft(state)
    else:
        base_draft = auditor.build_offline_draft(state)

    cand_overlays = [p for p in (overlay_path, work_dir / "agent_overlay.json") if p is not None]
    chosen_overlay = next((p for p in cand_overlays if p.is_file()), None)

    cand_drafts = [p for p in (draft_path, work_dir / "atlas_draft.json", work_dir / "tbx_draft.json") if p is not None]
    chosen_draft = next((p for p in cand_drafts if p.is_file()), None)

    cand_proses = [p for p in (prose_path, work_dir / "evolution_notes.md", work_dir / "summary_prose.md") if p is not None]
    chosen_prose = next((p for p in cand_proses if p.is_file()), None)
    extra_prose = decode_text_file(chosen_prose).strip() if chosen_prose else ""

    overlay_applied: list[str] = []
    overlay_rolled_back: list[dict[str, str]] = []

    if chosen_overlay is not None and not state.get("degraded"):
        try:
            ov_obj = json.loads(decode_text_file(chosen_overlay))
            if not isinstance(ov_obj, dict):
                raise ValueError("Overlay root must be a JSON object.")
            fresh_base_prose = auditor.build_offline_prose(state, base_draft)
            draft, prose_txt, overlay_applied, overlay_rolled_back = auditor.apply_agent_overlay(
                base_draft, fresh_base_prose, ov_obj, state, input_root=eff_root
            )
            raw_snap: dict[str, Any] = {
                "origin": "turn1_plus_agent_overlay",
                "overlay_applied": overlay_applied,
                "overlay_rolled_back": overlay_rolled_back,
                "overlay_raw": ov_obj,
            }
        except Exception as exc:
            draft = base_draft
            prose_txt = auditor.build_offline_prose(state, draft)
            overlay_rolled_back.append({"item": "agent_overlay.json", "reason": f"parse_error:{exc}"})
            raw_snap = {"origin": "turn1_preserved_on_overlay_error", "error": str(exc)}
    elif chosen_draft is not None and not state.get("degraded"):
        try:
            raw_obj = json.loads(decode_text_file(chosen_draft))
            if not isinstance(raw_obj, dict):
                raise ValueError("Draft root must be a JSON object.")
            draft = normalize_draft(raw_obj, state)
            raw_snap = raw_obj
        except Exception as exc:
            draft = base_draft
            draft["uncertainties"].append({"kind": "draft_parse_error", "detail": f"Draft parse error; Turn-1 baseline preserved: {exc}"})
            raw_snap = {"parse_error": str(exc)}
        prose_txt = auditor.build_offline_prose(state, draft)
    else:
        draft = base_draft
        prose_txt = auditor.build_offline_prose(state, draft)
        raw_snap = {"origin": "turn1_deterministic_verified", "status": draft["status"]}

    if extra_prose and not state.get("degraded"):
        # Merge standalone evolution_notes.md safely with rollback guard
        cand_prose = (prose_txt.rstrip() + "\n\n### 专项补充说明\n\n" + extra_prose + "\n") if prose_txt.strip() else (extra_prose + "\n")
        chk_p = auditor.audit(draft, state, input_root=eff_root, autofix=False, prose_text=cand_prose)
        if chk_p["ok"]:
            prose_txt = cand_prose
            overlay_applied.append("evolution_notes.md")
        else:
            first_err = chk_p["hard_errors"][0]
            overlay_rolled_back.append({"item": "evolution_notes.md", "reason": f"{first_err['code']}:{first_err['detail']}"})

    audit_res = auditor.audit(draft, state, input_root=eff_root, autofix=autofix, prose_text=prose_txt)
    emitter = ArtifactEmitter(out_dir, result_path=res_file)
    pub = emitter.emit_all(state, draft, audit_res, raw_snap, started_at, prose_notes=prose_txt)

    _print_compact({
        "ok": audit_res["ok"],
        "stage": "finalize",
        "signal": "DONE_STOP_NOW" if audit_res["ok"] else "FIX_HARD_ERRORS",
        "case_id": state["case_meta"]["case_id"],
        "mode": state["case_meta"]["mode"],
        "status": pub["status"],
        "counts": pub["counts"],
        "result_bytes": pub["result_bytes"],
        "overlay_applied": overlay_applied,
        "overlay_rolled_back": overlay_rolled_back,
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
    ap.add_argument("--overlay", dest="overlay_arg", default="")
    ap.add_argument("--draft", dest="draft_arg", default="")
    ap.add_argument("--prose", dest="prose_arg", default="")
    ap.add_argument("--autofix", action="store_true", help="Enable non-destructive safe repairs during finalize")
    ap.add_argument("--selftest", action="store_true", help="Run built-in 15-check offline verification suite")
    ns = ap.parse_args(argv if argv is not None else sys.argv[1:])

    if ns.selftest:
        res = run_verification_suite(pkg_root=PKG_ROOT)
        _print_compact(res)
        return 0 if res.get("ok") else 1

    in_path = Path(ns.input_arg)
    case_path = Path(ns.case_arg) if ns.case_arg else None
    out_dir, res_file = _resolve_out_targets(ns.out_arg)
    work_dir = Path(ns.work_arg) if ns.work_arg else (out_dir.parent / "work")
    overlay_path = Path(ns.overlay_arg) if ns.overlay_arg else None
    draft_path = Path(ns.draft_arg) if ns.draft_arg else None
    prose_path = Path(ns.prose_arg) if ns.prose_arg else None

    if ns.action in {"harvest", "auto"}:
        return _run_harvest(in_path, case_path, work_dir, out_dir, res_file)
    return _run_finalize(
        in_path, case_path, work_dir, out_dir, res_file, overlay_path, draft_path, prose_path, autofix=ns.autofix
    )


if __name__ == "__main__":
    raise SystemExit(main())
