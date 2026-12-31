"""Offline multi-format corpus harvester, source-card merger, and chunked Paradigm-1 dossier generator."""
from __future__ import annotations

from collections import defaultdict
import contextlib
import csv
import hashlib
import io
import json
import logging
from pathlib import Path
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
import zlib
from typing import Any, Mapping

from bilingual_tbx_atlas.concept_graph import (
    DOI_PATTERN,
    WorkClusterer,
    coerce_mode,
    contains_cjk,
    fold_key,
    mine_bilingual_pairs,
    mine_quant_tokens,
    normalize_doi,
    safe_str,
    squash_spaces,
    str_list,
    summarize_work_inventory,
)

for _quiet_logger in ("fitz", "pypdf", "pypdf._reader", "pypdf._page", "pdfminer"):
    logging.getLogger(_quiet_logger).setLevel(logging.CRITICAL)

CARD_KV_PAT = re.compile(r"^\s*[-*]?\s*\**([A-Za-z0-9_\u4e00-\u9fff ]{2,24})\**\s*[:：]\s*(.+?)\s*$")
BLOCKQUOTE_PAT = re.compile(r"(?m)^\s*>\s*(.+)$")
EXCERPT_ID_PAT = re.compile(r"(?:excerpt_id|摘录编号|片段编号|ID)\s*[:：=]\s*([A-Za-z0-9_\-]+)", re.I)
LOCATOR_PAT = re.compile(r"(?:locator|位置|定位|出处)\s*[:：=]\s*([^\n|]+)", re.I)
HEADING_SPLIT_PAT = re.compile(r"(?m)^(#{1,3})\s+(.+?)\s*$")


def sha256_path(fp: Path) -> str:
    digest = hashlib.sha256()
    with fp.open("rb") as fh:
        while chunk := fh.read(65536):
            digest.update(chunk)
    return digest.hexdigest()


def decode_text_file(fp: Path) -> str:
    blob = fp.read_bytes()
    for codec in ("utf-8-sig", "utf-8", "gb18030", "latin-1"):
        try:
            return blob.decode(codec)
        except UnicodeDecodeError:
            continue
    return blob.decode("utf-8", errors="replace")


def parse_json_file(fp: Path) -> Any:
    try:
        return json.loads(decode_text_file(fp))
    except Exception:
        return None


def extract_pdf_silently(fp: Path) -> list[tuple[str, str]]:
    """Optional multi-tier PDF text extraction guarded strictly against missing third-party wheels."""
    if not fp.is_file() or fp.stat().st_size == 0:
        return []
    pages: list[tuple[str, str]] = []
    try:
        import fitz  # type: ignore

        with contextlib.redirect_stderr(io.StringIO()):
            if hasattr(fitz, "TOOLS") and hasattr(fitz.TOOLS, "mupdf_display_errors"):
                fitz.TOOLS.mupdf_display_errors(False)
            with fitz.open(str(fp)) as doc:
                for pno in range(len(doc)):
                    txt = squash_spaces(doc[pno].get_text("text") or "")
                    if txt:
                        pages.append((f"p.{pno + 1}", txt[:1500]))
        if pages:
            return pages
    except ImportError:
        pass
    except Exception:
        pass

    try:
        from pypdf import PdfReader  # type: ignore

        with contextlib.redirect_stderr(io.StringIO()):
            reader = PdfReader(str(fp), strict=False)
            for idx, pg in enumerate(reader.pages, 1):
                txt = squash_spaces(pg.extract_text() or "")
                if txt:
                    pages.append((f"p.{idx}", txt[:1500]))
        if pages:
            return pages
    except ImportError:
        pass
    except Exception:
        pass

    pdftotext_bin = shutil.which("pdftotext")
    if pdftotext_bin:
        try:
            proc = subprocess.run([pdftotext_bin, str(fp), "-"], capture_output=True, timeout=15, check=False)
            if proc.returncode == 0 and proc.stdout.strip():
                txt = squash_spaces(proc.stdout.decode("utf-8", errors="replace"))
                if txt:
                    return [("pdf_text", txt[:3000])]
        except Exception:
            pass

    try:
        raw = fp.read_bytes()
        if raw.startswith(b"%PDF"):
            chunks: list[str] = []
            for sm in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", raw, flags=re.S):
                seg = sm.group(1)
                try:
                    seg = zlib.decompress(seg)
                except Exception:
                    pass
                for tj in re.finditer(rb"\(([^()\\]*(?:\\.[^()\\]*)*)\)\s*Tj", seg):
                    chunks.append(tj.group(1).decode("latin-1", errors="ignore"))
            merged = squash_spaces(" ".join(chunks))
            if merged:
                return [("pdf_stream", merged[:2000])]
    except Exception:
        pass
    return []


def split_markdown_sections(text: str, origin_file: str) -> list[dict[str, str]]:
    """Split a Markdown/text manuscript into named sections for cross-section consistency auditing."""
    matches = list(HEADING_SPLIT_PAT.finditer(text))
    if not matches:
        clean = text.strip()
        return [{"section": origin_file, "file": origin_file, "text": clean}] if clean else []
    sections: list[dict[str, str]] = []
    lead = text[: matches[0].start()].strip()
    if lead:
        sections.append({"section": f"{origin_file}::preamble", "file": origin_file, "text": lead})
    for idx, m in enumerate(matches):
        start = m.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
        body = text[start:end].strip()
        if body:
            sections.append({"section": squash_spaces(m.group(2)), "file": origin_file, "text": body})
    return sections


def _parse_tbx_terms(fp: Path) -> list[dict[str, Any]]:
    """Parse an existing ISO 30042 TBX v2/v3 file into legacy library rows if supplied as input."""
    rows: list[dict[str, Any]] = []
    try:
        root = ET.fromstring(decode_text_file(fp))
    except Exception:
        return rows
    strip_ns = lambda tag: tag.rsplit("}", 1)[-1]
    entries = [el for el in root.iter() if strip_ns(el.tag) in {"conceptEntry", "termEntry"}]
    for idx, entry in enumerate(entries, 1):
        cid = safe_str(entry.attrib.get("id")) or f"TBX-{idx:02d}"
        zh, en, defn, subf = "", "", "", ""
        aliases: list[str] = []
        for el in entry.iter():
            local = strip_ns(el.tag)
            if local == "descrip":
                dtype = safe_str(el.attrib.get("type")).lower()
                if dtype == "definition" and not defn:
                    defn = squash_spaces(el.text)
                elif dtype == "subjectfield" and not subf:
                    subf = squash_spaces(el.text)
            elif local in {"langSec", "langSet"}:
                lang = ""
                for ak, av in el.attrib.items():
                    if ak.endswith("lang"):
                        lang = safe_str(av).lower()
                terms_in_lang = [squash_spaces(t.text) for t in el.iter() if strip_ns(t.tag) == "term" and squash_spaces(t.text)]
                if terms_in_lang:
                    if lang.startswith("zh"):
                        zh = zh or terms_in_lang[0]
                        aliases.extend(terms_in_lang[1:])
                    elif lang.startswith("en"):
                        en = en or terms_in_lang[0]
                        aliases.extend(terms_in_lang[1:])
        if zh or en:
            rows.append({
                "term_id": cid,
                "concept_id": cid,
                "zh": zh,
                "en": en,
                "subfield": subf,
                "definition": defn,
                "usage_boundary": "",
                "aliases": aliases,
                "evidence_ids": [],
                "status": "collected",
            })
    return rows


class CorpusHarvester:
    """Discovers offline terminology inputs, deduplicates works, and emits Stage-1 briefings."""

    def __init__(self, input_target: Path, case_override: Path | None = None) -> None:
        self.input_target = input_target
        self.case_override = case_override

    def harvest(self, work_dir: Path, out_dir: Path) -> dict[str, Any]:
        work_dir.mkdir(parents=True, exist_ok=True)
        out_dir.mkdir(parents=True, exist_ok=True)

        root_dir, cfg_meta, raw_cfg, missing_flag, empty_flag, missing_notes = self._resolve_envelope_meta()
        if missing_flag or empty_flag:
            state = self._make_degraded_state(cfg_meta, missing_flag, empty_flag, missing_notes)
            (work_dir / "atlas_state.json").write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            self.render_chunked_dossiers(state, work_dir)
            return state

        base_dir = root_dir
        sources_map: dict[str, dict[str, Any]] = {}
        sources_order: list[str] = []
        existing_terms: list[dict[str, Any]] = []
        existing_evidence: list[dict[str, Any]] = []
        change_requests: list[dict[str, Any]] = []
        manuscript_sections: list[dict[str, str]] = []
        extra_docs: list[dict[str, str]] = []
        file_hashes: dict[str, str] = {}
        lib_version_in = "1.0.0"

        # 1. Inline payloads inside case.json / input.json (for Harbor inline fixtures)
        if isinstance(raw_cfg.get("sources"), list):
            for idx, item in enumerate(raw_cfg["sources"], 1):
                if isinstance(item, Mapping):
                    self._register_source(sources_map, sources_order, self._normalize_source(item, idx))
        if isinstance(raw_cfg.get("existing_terms"), list):
            existing_terms.extend(dict(r) for r in raw_cfg["existing_terms"] if isinstance(r, Mapping))
        if isinstance(raw_cfg.get("existing_evidence"), list):
            existing_evidence.extend(dict(r) for r in raw_cfg["existing_evidence"] if isinstance(r, Mapping))
        if isinstance(raw_cfg.get("change_requests"), list):
            change_requests.extend(dict(r) for r in raw_cfg["change_requests"] if isinstance(r, Mapping))
        if isinstance(raw_cfg.get("sections"), list):
            for idx, sec in enumerate(raw_cfg["sections"], 1):
                if isinstance(sec, Mapping):
                    manuscript_sections.append({
                        "section": safe_str(sec.get("title") or sec.get("section") or f"Section-{idx}"),
                        "file": "inline_case",
                        "text": safe_str(sec.get("text") or sec.get("content")),
                    })
                elif isinstance(sec, str) and sec.strip():
                    manuscript_sections.append({"section": f"Section-{idx}", "file": "inline_case", "text": sec.strip()})
        if isinstance(raw_cfg.get("manuscript_text"), str) and raw_cfg["manuscript_text"].strip():
            manuscript_sections.extend(split_markdown_sections(raw_cfg["manuscript_text"], "inline_manuscript"))

        # 2. Check declared relative references in input.json / case.json
        for field_key in ("source_index", "existing_library", "evidence_file", "change_requests"):
            val = raw_cfg.get(field_key)
            if isinstance(val, str) and val.strip():
                resolved = Path(val) if Path(val).is_absolute() else (base_dir / val)
                if not resolved.is_file():
                    missing_notes.append(f"{field_key}:{val}")

        # 3. Walk files under root_dir deterministically
        all_files = sorted(p for p in root_dir.rglob("*") if p.is_file())
        card_files: list[tuple[str, Path]] = []

        for fp in all_files:
            rel = fp.relative_to(root_dir).as_posix()
            if any(part.startswith(".") or part == "__pycache__" for part in Path(rel).parts):
                continue
            file_hashes[rel] = sha256_path(fp)
            fname = fp.name.lower()
            ext = fp.suffix.lower()
            rel_low = rel.lower()

            if fname in {"input.json", "case.json"}:
                continue

            if ext == ".json":
                obj = parse_json_file(fp)
                if obj is None:
                    continue
                lib_version_in = self._dispatch_json_file(
                    rel_low, obj, sources_map, sources_order,
                    existing_terms, existing_evidence, change_requests, extra_docs, lib_version_in,
                )
            elif ext in {".md", ".txt"}:
                txt = decode_text_file(fp)
                extra_docs.append({"file": rel, "text": txt[:24000]})
                if "source-card" in rel_low or "cards/" in rel_low:
                    card_files.append((rel, fp))
                elif "manuscript" in rel_low or "sections/" in rel_low or "draft" in rel_low:
                    manuscript_sections.extend(split_markdown_sections(txt, rel))
                elif fname not in {"task.md", "readme.md"}:
                    # Could be a standalone source card or section text
                    if any(k in txt[:500].lower() for k in ("source_id", "work_id", "doi:", "reading_scope", "excerpt")):
                        card_files.append((rel, fp))
                    else:
                        manuscript_sections.extend(split_markdown_sections(txt, rel))
            elif ext in {".csv", ".tsv"}:
                txt = decode_text_file(fp)
                extra_docs.append({"file": rel, "text": txt[:20000]})
                sep = "\t" if ext == ".tsv" else ","
                try:
                    rows = [dict(r) for r in csv.DictReader(io.StringIO(txt), delimiter=sep) if any(safe_str(v) for v in r.values())]
                except Exception:
                    rows = []
                if "change" in rel_low or "request" in rel_low:
                    change_requests.extend(rows)
                elif "source" in rel_low:
                    for idx, r in enumerate(rows, 1):
                        self._register_source(sources_map, sources_order, self._normalize_source(r, len(sources_order) + idx))
                elif "term" in rel_low or "library" in rel_low or "glossary" in rel_low:
                    existing_terms.extend(rows)
            elif ext in {".tbx", ".xml"}:
                tbx_rows = _parse_tbx_terms(fp)
                if tbx_rows:
                    existing_terms.extend(tbx_rows)
            elif ext in {".bib", ".yaml", ".yml"}:
                txt = decode_text_file(fp)
                extra_docs.append({"file": rel, "text": txt[:24000]})
            elif ext == ".pdf":
                pages = extract_pdf_silently(fp)
                if pages:
                    sid = fp.stem
                    rec = {
                        "source_id": sid,
                        "work_id": "",
                        "title": fp.stem,
                        "doi": "",
                        "url": "",
                        "year": None,
                        "language": "zh" if contains_cjk(pages[0][1][:300]) else "en",
                        "reading_scope": "pdf_extracted",
                        "access_status": "available",
                        "excerpts": [{"excerpt_id": f"{sid}-P{i}", "quote": body, "locator": loc} for i, (loc, body) in enumerate(pages, 1)],
                        "source_card_file": "",
                        "card_raw_text": "",
                    }
                    self._register_source(sources_map, sources_order, rec)

        # Merge source-cards into existing source records without double-counting
        for rel, fp in card_files:
            card_rec = self._parse_card_markdown(rel, fp, len(sources_order) + 1)
            if card_rec is not None:
                self._register_source(sources_map, sources_order, card_rec)

        # Infer mode if not explicitly provided
        if not raw_cfg.get("mode"):
            if change_requests:
                cfg_meta["mode"] = "maintain"
            elif existing_terms:
                cfg_meta["mode"] = "audit"
            else:
                cfg_meta["mode"] = "build"

        # Guarantee every change request has a stable request_id
        for idx, cr in enumerate(change_requests, 1):
            if not safe_str(cr.get("request_id") or cr.get("id")):
                cr["request_id"] = f"CR-{idx:02d}"

        sources = [sources_map[sid] for sid in sources_order]
        dup_links = WorkClusterer.cluster_sources(sources)
        work_stats = summarize_work_inventory(sources)

        # Check empty corpus after full scan
        if not sources and not existing_terms and not change_requests and not manuscript_sections and not cfg_meta.get("domain"):
            state = self._make_degraded_state(cfg_meta, False, True, missing_notes or ["no_terminology_materials_found"])
            (work_dir / "atlas_state.json").write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            self.render_chunked_dossiers(state, work_dir)
            return state

        bilingual_hints, competing_pairs = self._scan_bilingual_landscape(sources)
        legacy_alerts = self._scan_legacy_health(existing_terms, existing_evidence)

        state = {
            "degraded": False,
            "input_missing": False,
            "input_empty": False,
            "effective_root": str(root_dir),
            "missing_materials": missing_notes,
            "case_meta": cfg_meta,
            "library_version_in": lib_version_in,
            "input_files": sorted(file_hashes.keys()),
            "file_hashes": file_hashes,
            "sources": sources,
            "duplicate_work_links": dup_links,
            "work_stats": work_stats,
            "existing_terms": existing_terms,
            "existing_evidence": existing_evidence,
            "legacy_alerts": legacy_alerts,
            "change_requests": change_requests,
            "bilingual_hints": bilingual_hints,
            "competing_translations": competing_pairs,
            "manuscript_sections": manuscript_sections,
            "extra_docs": extra_docs,
        }

        manifest = self.render_chunked_dossiers(state, work_dir)
        state["dossier_manifest"] = manifest
        (work_dir / "atlas_state.json").write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return state

    def _resolve_envelope_meta(self) -> tuple[Path, dict[str, Any], dict[str, Any], bool, bool, list[str]]:
        missing_notes: list[str] = []
        meta: dict[str, Any] = {
            "case_id": "UNSPECIFIED-TBX",
            "mode": "build",
            "title": "专业领域中英术语库建设",
            "domain": "",
            "subfield": "",
            "scope": [],
            "target_term_count": None,
            "network_policy": "offline_materials_only",
            "output_directory": "",
            "output_contract": {},
            "output_contract_keys": [],
            "allowed_statuses": [],
        }

        target = self.case_override if self.case_override is not None else self.input_target
        if not target.exists():
            return target, meta, {}, True, False, [f"input_path_not_found:{target}"]

        case_obj: dict[str, Any] = {}
        input_obj: dict[str, Any] = {}

        if target.is_file():
            root_dir = target.parent
            parsed = parse_json_file(target)
            if not isinstance(parsed, Mapping):
                return root_dir, meta, {}, False, True, [f"unreadable_json:{target.name}"]
            if target.name.lower() == "case.json":
                case_obj = dict(parsed)
                sib = root_dir / "input.json"
                if sib.is_file():
                    s_obj = parse_json_file(sib)
                    if isinstance(s_obj, Mapping):
                        input_obj = dict(s_obj)
            else:
                input_obj = dict(parsed)
                sib = root_dir / "case.json"
                if sib.is_file():
                    s_obj = parse_json_file(sib)
                    if isinstance(s_obj, Mapping):
                        case_obj = dict(s_obj)
        else:
            root_dir = target
            if not (root_dir / "input.json").is_file() and not (root_dir / "case.json").is_file():
                nested = self._discover_nested_case_root(root_dir)
                if nested is not None:
                    root_dir = nested
            if (root_dir / "input.json").is_file():
                p = parse_json_file(root_dir / "input.json")
                if isinstance(p, Mapping):
                    input_obj = dict(p)
            if (root_dir / "case.json").is_file():
                p = parse_json_file(root_dir / "case.json")
                if isinstance(p, Mapping):
                    case_obj = dict(p)

        merged: dict[str, Any] = {}
        merged.update(input_obj)
        for k, v in case_obj.items():
            if v is not None and (k not in merged or not merged[k]):
                merged[k] = v
        if isinstance(case_obj.get("output_contract"), (Mapping, list)):
            merged["output_contract"] = case_obj["output_contract"]

        non_cfg_files = [
            p for p in root_dir.rglob("*")
            if p.is_file() and p.name.lower() not in {"input.json", "case.json", "task.md"}
        ]
        if not merged and not non_cfg_files:
            return root_dir, meta, {}, False, True, ["empty_case_and_materials"]

        meta["case_id"] = safe_str(merged.get("case_id") or merged.get("id")) or root_dir.name or meta["case_id"]
        meta["mode"] = coerce_mode(merged.get("mode"), "build")
        meta["title"] = safe_str(merged.get("title") or merged.get("topic_title") or merged.get("task_instruction")) or meta["title"]
        meta["domain"] = safe_str(merged.get("domain"))
        meta["subfield"] = safe_str(merged.get("subfield") or merged.get("subject_field"))
        meta["scope"] = str_list(merged.get("scope"))
        t_cnt = merged.get("target_term_count")
        meta["target_term_count"] = int(t_cnt) if isinstance(t_cnt, (int, float)) and int(t_cnt) > 0 else None
        meta["network_policy"] = safe_str(merged.get("network_policy")) or "offline_materials_only"
        meta["output_directory"] = safe_str(merged.get("output_directory"))

        oc = merged.get("output_contract")
        if isinstance(oc, Mapping):
            meta["output_contract"] = dict(oc)
            meta["output_contract_keys"] = list(oc.keys())
            st_spec = safe_str(oc.get("status"))
            if "|" in st_spec:
                meta["allowed_statuses"] = [tok.strip() for tok in st_spec.split("|") if tok.strip()]
        elif isinstance(oc, list):
            meta["output_contract"] = {safe_str(k): "any" for k in oc if safe_str(k)}
            meta["output_contract_keys"] = [safe_str(k) for k in oc if safe_str(k)]

        return root_dir, meta, merged, False, False, missing_notes

    @staticmethod
    def _discover_nested_case_root(base: Path) -> Path | None:
        """Auto-discover Wenyon nested case layouts (environment/cases/*/input.json, cases/*/input.json, etc.)."""
        patterns = (
            "environment/cases/*/input.json",
            "environment/cases/*/case.json",
            "cases/*/input.json",
            "cases/*/case.json",
            "*/input.json",
            "*/case.json",
            "*/*/input.json",
            "*/*/case.json",
        )
        for pat in patterns:
            hits = sorted(
                p for p in base.glob(pat)
                if p.is_file() and not any(part.startswith(".") or part == "__pycache__" for part in p.relative_to(base).parts)
            )
            if hits:
                return hits[0].parent
        return None

    @staticmethod
    def _make_degraded_state(meta: dict[str, Any], missing: bool, empty: bool, notes: list[str]) -> dict[str, Any]:
        return {
            "degraded": True,
            "input_missing": missing,
            "input_empty": empty,
            "effective_root": "",
            "missing_materials": notes,
            "case_meta": meta,
            "library_version_in": "1.0.0",
            "input_files": [],
            "file_hashes": {},
            "sources": [],
            "duplicate_work_links": [],
            "work_stats": {"source_entries": 0, "unique_works": 0, "languages": {}, "multi_entry_works": {}},
            "existing_terms": [],
            "existing_evidence": [],
            "legacy_alerts": [],
            "change_requests": [],
            "bilingual_hints": [],
            "competing_translations": {},
            "manuscript_sections": [],
            "extra_docs": [],
        }

    def _dispatch_json_file(
        self,
        rel_low: str,
        obj: Any,
        sources_map: dict[str, dict[str, Any]],
        sources_order: list[str],
        existing_terms: list[dict[str, Any]],
        existing_evidence: list[dict[str, Any]],
        change_requests: list[dict[str, Any]],
        extra_docs: list[dict[str, str]],
        lib_ver: str,
    ) -> str:
        if isinstance(obj, Mapping):
            if ("existing" in rel_low and "library" in rel_low) or (
                isinstance(obj.get("terms"), list) and ("library" in rel_low or "existing" in rel_low or "terms" in rel_low)
            ):
                if safe_str(obj.get("library_version")):
                    lib_ver = safe_str(obj.get("library_version"))
                existing_terms.extend(dict(t) for t in obj.get("terms", []) if isinstance(t, Mapping))
                return lib_ver
            if "evidence" in rel_low or (isinstance(obj.get("evidence"), list) and "sources" not in obj):
                existing_evidence.extend(dict(e) for e in obj.get("evidence", []) if isinstance(e, Mapping))
                return lib_ver
            if "change" in rel_low or "request" in rel_low:
                for key in ("change_requests", "requests", "changes", "items"):
                    if isinstance(obj.get(key), list):
                        change_requests.extend(dict(c) for c in obj[key] if isinstance(c, Mapping))
                        return lib_ver
            if isinstance(obj.get("sources"), list):
                for idx, s in enumerate(obj["sources"], 1):
                    if isinstance(s, Mapping):
                        self._register_source(sources_map, sources_order, self._normalize_source(s, len(sources_order) + idx))
                return lib_ver
            extra_docs.append({"file": rel_low, "text": json.dumps(obj, ensure_ascii=False)[:14000]})
            return lib_ver

        if isinstance(obj, list):
            if "change" in rel_low or "request" in rel_low:
                change_requests.extend(dict(c) for c in obj if isinstance(c, Mapping))
            elif "evidence" in rel_low:
                existing_evidence.extend(dict(e) for e in obj if isinstance(e, Mapping))
            elif "library" in rel_low or "term" in rel_low:
                existing_terms.extend(dict(t) for t in obj if isinstance(t, Mapping))
            elif "source" in rel_low:
                for idx, s in enumerate(obj, 1):
                    if isinstance(s, Mapping):
                        self._register_source(sources_map, sources_order, self._normalize_source(s, len(sources_order) + idx))
        return lib_ver

    @staticmethod
    def _normalize_source(raw: Mapping[str, Any], seq: int) -> dict[str, Any]:
        sid = safe_str(raw.get("source_id") or raw.get("id")) or f"SRC-{seq:02d}"
        title = squash_spaces(raw.get("title") or raw.get("name") or raw.get("citation")) or sid
        doi = normalize_doi(raw.get("doi") or raw.get("DOI") or raw.get("url"))
        lang = safe_str(raw.get("language") or raw.get("lang")).lower()
        if not lang:
            lang = "zh" if contains_cjk(title) else "en"
        ex_list: list[dict[str, str]] = []
        raw_ex = raw.get("excerpts") or []
        if isinstance(raw_ex, list):
            for idx, ex in enumerate(raw_ex, 1):
                if isinstance(ex, Mapping):
                    q = squash_spaces(ex.get("quote") or ex.get("text") or ex.get("excerpt"))
                    if q:
                        ex_list.append({
                            "excerpt_id": safe_str(ex.get("excerpt_id") or ex.get("id")) or f"{sid}-E{idx:02d}",
                            "quote": q,
                            "locator": squash_spaces(ex.get("locator") or ex.get("location") or ex.get("page")) or "excerpt",
                            "context_note": squash_spaces(ex.get("context_note") or ex.get("note")),
                        })
                elif isinstance(ex, str) and ex.strip():
                    ex_list.append({"excerpt_id": f"{sid}-E{idx:02d}", "quote": squash_spaces(ex), "locator": "excerpt", "context_note": ""})
        yr = raw.get("year") or raw.get("pub_year")
        if isinstance(yr, str) and yr.strip().isdigit():
            yr = int(yr.strip())
        return {
            "source_id": sid,
            "work_id": safe_str(raw.get("work_id")),
            "title": title,
            "doi": doi,
            "report_id": safe_str(raw.get("report_id") or raw.get("standard_id")),
            "url": safe_str(raw.get("url") or raw.get("link")),
            "year": yr if isinstance(yr, (int, str)) and safe_str(yr) else None,
            "language": lang,
            "reading_scope": safe_str(raw.get("reading_scope") or raw.get("actual_reading_scope") or raw.get("scope")) or "excerpts_only",
            "access_status": safe_str(raw.get("access_status") or raw.get("status")) or "available",
            "excerpts": ex_list,
            "source_card_file": "",
            "card_raw_text": "",
        }

    @staticmethod
    def _register_source(
        sources_map: dict[str, dict[str, Any]],
        sources_order: list[str],
        incoming: dict[str, Any],
    ) -> None:
        sid = incoming["source_id"]
        target_sid = sid
        if target_sid not in sources_map:
            inc_k = fold_key(sid)
            for existing_sid in sources_order:
                if fold_key(existing_sid) == inc_k:
                    target_sid = existing_sid
                    break
        if target_sid not in sources_map and incoming.get("source_card_file") and incoming.get("doi"):
            doi_matches = [
                existing_sid for existing_sid in sources_order
                if sources_map[existing_sid].get("doi") == incoming["doi"]
            ]
            if len(doi_matches) == 1:
                target_sid = doi_matches[0]
        if target_sid not in sources_map:
            sources_map[sid] = incoming
            sources_order.append(sid)
            return

        cur = sources_map[target_sid]
        for fld in ("work_id", "doi", "report_id", "url", "source_card_file"):
            if not cur.get(fld) and incoming.get(fld):
                cur[fld] = incoming[fld]
        if (not cur.get("title") or cur["title"] == cur["source_id"]) and incoming.get("title"):
            cur["title"] = incoming["title"]
        if cur.get("year") is None and incoming.get("year") is not None:
            cur["year"] = incoming["year"]
        if incoming.get("card_raw_text") and not cur.get("card_raw_text"):
            cur["card_raw_text"] = incoming["card_raw_text"]

        seen_q = {squash_spaces(ex["quote"]) for ex in cur["excerpts"]}
        seen_ids = {ex["excerpt_id"] for ex in cur["excerpts"]}
        for ex in incoming.get("excerpts") or []:
            q = squash_spaces(ex.get("quote"))
            if not q or q in seen_q:
                continue
            eid = ex["excerpt_id"]
            if eid in seen_ids:
                eid = f"{target_sid}-C{len(cur['excerpts']) + 1:02d}"
            cur["excerpts"].append({
                "excerpt_id": eid,
                "quote": q,
                "locator": ex.get("locator") or "source_card",
                "context_note": ex.get("context_note") or "",
            })
            seen_q.add(q)
            seen_ids.add(eid)

    @staticmethod
    def _parse_card_markdown(rel: str, fp: Path, seq: int) -> dict[str, Any] | None:
        txt = decode_text_file(fp)
        if not txt.strip():
            return None
        kv: dict[str, str] = {}
        for ln in txt.splitlines()[:45]:
            m = CARD_KV_PAT.match(ln)
            if m:
                k = fold_key(m.group(1))
                v = safe_str(m.group(2)).strip("`")
                if k and v and k not in kv:
                    kv[k] = v
        sid = kv.get("sourceid") or kv.get("来源编号") or fp.stem
        title = kv.get("title") or kv.get("标题") or kv.get("题名") or next(
            (ln.lstrip("# ").strip() for ln in txt.splitlines() if len(ln.strip()) > 6), sid
        )
        doi = normalize_doi(kv.get("doi") or (DOI_PATTERN.findall(txt[:2000])[0] if DOI_PATTERN.findall(txt[:2000]) else ""))
        excerpts: list[dict[str, str]] = []
        for idx, bq in enumerate(BLOCKQUOTE_PAT.findall(txt), 1):
            q = squash_spaces(bq).strip("“”\"'")
            if len(q) >= 8:
                excerpts.append({"excerpt_id": f"{sid}-C{idx:02d}", "quote": q, "locator": rel, "context_note": ""})
        for idx, blk in enumerate(re.split(r"(?m)^#{2,4}\s+", txt), 1):
            qm = re.search(r'(?:quote|原文|引文)\s*[:：]\s*[“"]?(.+?)[”"]?\s*(?:\n|$)', blk, re.I)
            if qm:
                q = squash_spaces(qm.group(1)).strip("“”\"'")
                if len(q) >= 6:
                    em = EXCERPT_ID_PAT.search(blk)
                    lm = LOCATOR_PAT.search(blk)
                    excerpts.append({
                        "excerpt_id": em.group(1) if em else f"{sid}-CE{idx:02d}",
                        "quote": q,
                        "locator": squash_spaces(lm.group(1)) if lm else rel,
                        "context_note": "",
                    })
        return {
            "source_id": sid,
            "work_id": kv.get("workid") or kv.get("文献编号") or "",
            "title": title[:160],
            "doi": doi,
            "report_id": kv.get("reportid") or kv.get("标准号") or "",
            "url": kv.get("url") or kv.get("链接") or "",
            "year": int(kv["year"]) if kv.get("year", "").isdigit() else None,
            "language": (kv.get("language") or kv.get("语种") or ("zh" if contains_cjk(txt[:400]) else "en")).lower(),
            "reading_scope": kv.get("readingscope") or kv.get("阅读范围") or "source_card_only",
            "access_status": kv.get("accessstatus") or kv.get("访问状态") or "available",
            "excerpts": excerpts,
            "source_card_file": rel,
            "card_raw_text": txt[:2400],
        }

    @staticmethod
    def _scan_bilingual_landscape(sources: list[dict[str, Any]]) -> tuple[list[dict[str, str]], dict[str, list[str]]]:
        hints: list[dict[str, str]] = []
        zh_to_en: dict[str, set[str]] = defaultdict(set)
        seen: set[tuple[str, str]] = set()
        for src in sources:
            for ex in src.get("excerpts") or []:
                for pair in mine_bilingual_pairs(ex.get("quote", ""), src["source_id"], ex["excerpt_id"]):
                    zh_to_en[pair.zh].add(pair.en)
                    if (pair.zh, pair.en) not in seen:
                        seen.add((pair.zh, pair.en))
                        hints.append({
                            "zh": pair.zh,
                            "en": pair.en,
                            "source_id": pair.source_id,
                            "excerpt_id": pair.excerpt_id,
                        })
        competing = {zh: sorted(ens) for zh, ens in zh_to_en.items() if len(ens) > 1}
        return hints, competing

    @staticmethod
    def _scan_legacy_health(existing_terms: list[dict[str, Any]], existing_evidence: list[dict[str, Any]]) -> list[str]:
        alerts: list[str] = []
        ev_ids = {safe_str(e.get("evidence_id") or e.get("id")) for e in existing_evidence}
        by_zh: dict[str, list[str]] = defaultdict(list)
        by_en: dict[str, list[str]] = defaultdict(list)
        for row in existing_terms:
            tid = safe_str(row.get("term_id") or row.get("id") or "?")
            zh, en = squash_spaces(row.get("zh")), squash_spaces(row.get("en"))
            if zh:
                by_zh[fold_key(zh)].append(tid)
            if en:
                by_en[fold_key(en)].append(tid)
            tevs = str_list(row.get("evidence_ids"))
            if not tevs:
                alerts.append(f"{tid} (`{zh}/{en}`) has empty evidence_ids")
            elif ev_ids:
                missing_fk = [e for e in tevs if e not in ev_ids]
                if missing_fk:
                    alerts.append(f"{tid} references missing legacy evidence_ids={missing_fk}")
        for grp in (*by_zh.values(), *by_en.values()):
            if len(grp) > 1:
                alerts.append(f"Duplicate/homograph surface form across {grp}")
        return alerts

    @staticmethod
    def _utf8_len(text: str) -> int:
        return len(text.encode("utf-8"))

    @classmethod
    def _split_long_block(cls, label: str, header: str, body: str, max_bytes: int) -> list[tuple[str, str]]:
        """Split an oversized text block cleanly across chunks without losing a single character."""
        full = f"{header}{body}".rstrip() + "\n"
        if cls._utf8_len(full) <= max_bytes:
            return [(label, full)]
        cont_hdr = header.rstrip() + " (cont.)\n"
        lines = body.splitlines()
        out: list[tuple[str, str]] = []
        cur_hdr = header
        cur_lines: list[str] = []

        def _flush() -> None:
            nonlocal cur_hdr, cur_lines
            if cur_lines:
                out.append((label, f"{cur_hdr}" + "\n".join(cur_lines).rstrip() + "\n"))
                cur_lines = []
                cur_hdr = cont_hdr

        for raw_ln in lines:
            piece_list = [raw_ln]
            budget_ln = max(400, max_bytes - cls._utf8_len(cont_hdr) - 32)
            if cls._utf8_len(raw_ln) > budget_ln:
                # Split exceptionally long single line cleanly on sentence or whitespace boundaries
                segs = re.split(r"(?<=[。！？.!?;；])\s+", raw_ln)
                piece_list = []
                acc = ""
                for seg in segs:
                    if cls._utf8_len(seg) > budget_ln:
                        if acc:
                            piece_list.append(acc)
                            acc = ""
                        buf = ""
                        for ch in seg:
                            if cls._utf8_len(buf + ch) > budget_ln:
                                piece_list.append(buf)
                                buf = ch
                            else:
                                buf += ch
                        if buf:
                            piece_list.append(buf)
                    elif acc and cls._utf8_len(acc + " " + seg) > budget_ln:
                        piece_list.append(acc)
                        acc = seg
                    else:
                        acc = f"{acc} {seg}".strip() if acc else seg
                if acc:
                    piece_list.append(acc)

            for piece in piece_list:
                cand_txt = f"{cur_hdr}" + "\n".join(cur_lines + [piece]).rstrip() + "\n"
                if cur_lines and cls._utf8_len(cand_txt) > max_bytes:
                    _flush()
                cur_lines.append(piece)
        _flush()
        return out or [(label, full[:max_bytes])]

    @classmethod
    def render_chunked_dossiers(
        cls,
        state: Mapping[str, Any],
        work_dir: Path,
        max_chunk_bytes: int = 5750,
    ) -> dict[str, Any]:
        """Write /app/work/atlas_index.md + /app/work/atlas_chunk_01..NN.md, strictly <= 6,000 B each, ZERO truncated excerpts."""
        work_dir.mkdir(parents=True, exist_ok=True)
        for stale in work_dir.glob("atlas_chunk_*.md"):
            try:
                stale.unlink()
            except Exception:
                pass

        meta = state["case_meta"]
        ws = state["work_stats"]
        index_fp = work_dir / "atlas_index.md"

        if state.get("degraded"):
            deg_status = "input_error" if state.get("input_missing") else "insufficient_evidence"
            idx_txt = (
                f"# Bilingual TBX Atlas Index (`{meta['case_id']}` | DEGRADED=`{deg_status}`)\n\n"
                f"- **Degraded Reason**: `{'; '.join(state.get('missing_materials') or []) or 'empty input'}`\n"
                f"- **Next Step**: Already finalized honestly with `{deg_status}`; STOP immediately.\n"
            )
            index_fp.write_text(idx_txt, encoding="utf-8")
            return {"index_path": str(index_fp), "index_bytes": cls._utf8_len(idx_txt), "chunks": []}

        # Build atomic zero-truncation content blocks for atlas_chunk_01..NN.md
        blocks: list[tuple[str, str]] = []
        body_budget = max_chunk_bytes - 160

        # 1. Existing legacy terms (FULL)
        ex_terms = state.get("existing_terms") or []
        if ex_terms:
            t_lines: list[str] = []
            for row in ex_terms:
                t_lines.append(
                    f"- **`{safe_str(row.get('term_id') or row.get('id'))}`** | zh=`{squash_spaces(row.get('zh'))}` | "
                    f"en=`{squash_spaces(row.get('en'))}` | subfield=`{squash_spaces(row.get('subfield'))}` | "
                    f"status=`{safe_str(row.get('status'))}` | aliases=`{str_list(row.get('aliases'))}` | "
                    f"evidence_ids=`{str_list(row.get('evidence_ids'))}`\n"
                    f"  - definition: {squash_spaces(row.get('definition')) or '(empty)'}\n"
                    f"  - usage_boundary: {squash_spaces(row.get('usage_boundary')) or '(empty)'}"
                )
            if state.get("legacy_alerts"):
                t_lines.append("- **Legacy Pre-Audit Alerts**: " + " ; ".join(state["legacy_alerts"]))
            blocks.extend(cls._split_long_block("existing_terms", "## Legacy Existing Terms (Preserve Stable term_id)\n", "\n".join(t_lines) + "\n", body_budget))

        # 2. Existing legacy evidence (FULL — flag VALID IDs to preserve vs BROKEN IDs to drop!)
        ex_ev = state.get("existing_evidence") or []
        valid_legacy_ev_ids: list[str] = []
        broken_legacy_ev_ids: list[str] = []
        src_map_idx = {s["source_id"]: s for s in (state.get("sources") or [])}
        if ex_ev:
            ev_lines: list[str] = []
            for ev in ex_ev:
                eid = safe_str(ev.get("evidence_id") or ev.get("id"))
                esid = safe_str(ev.get("source_id"))
                eq = squash_spaces(ev.get("quote"))
                src_obj = src_map_idx.get(esid)
                is_valid_leg = bool(
                    src_obj is not None
                    and eq
                    and any(fold_key(eq) in fold_key(ex.get("quote")) or fold_key(ex.get("quote")) in fold_key(eq) for ex in (src_obj.get("excerpts") or []))
                )
                if is_valid_leg and eid:
                    valid_legacy_ev_ids.append(eid)
                    tag = "VALID_PRESERVE_ID"
                else:
                    if eid:
                        broken_legacy_ev_ids.append(eid)
                    tag = "BROKEN_OR_UNGROUNDED_DROP"
                ev_lines.append(
                    f"- **`{eid}`** [`{tag}`] "
                    f"(term=`{safe_str(ev.get('term_id'))}`, src=`{esid}`, "
                    f"excerpt=`{safe_str(ev.get('excerpt_id'))}`, loc=`{squash_spaces(ev.get('locator'))}`, "
                    f"type=`{safe_str(ev.get('support_type'))}`)\n"
                    f"  - QUOTE: {eq}"
                )
            blocks.extend(cls._split_long_block("existing_evidence", "## Legacy Existing Evidence (PRESERVE valid IDs verbatim; name new ones EV-NEW-01..)\n", "\n".join(ev_lines) + "\n", body_budget))

        # 3. Change requests (FULL — handle 100% of request_id!)
        crs = state.get("change_requests") or []
        if crs:
            cr_lines: list[str] = []
            for cr in crs:
                rid = safe_str(cr.get("request_id") or cr.get("id"))
                act = safe_str(cr.get("action") or cr.get("type"))
                desc = squash_spaces(cr.get("description") or cr.get("instruction") or cr.get("detail"))
                extras = {
                    k: v for k, v in cr.items()
                    if k not in {"request_id", "id", "action", "type", "description", "instruction", "detail"} and v not in (None, "", [], {})
                }
                ext_s = f" | extra={json.dumps(extras, ensure_ascii=False)}" if extras else ""
                cr_lines.append(f"- **`{rid}`** (`{act}`): {desc or json.dumps(cr, ensure_ascii=False)}{ext_s}")
            blocks.extend(cls._split_long_block("change_requests", f"## Change Requests ({len(crs)} total — Cover EVERY request_id)\n", "\n".join(cr_lines) + "\n", body_budget))

        # 4. Full verbatim source excerpts (ZERO TRUNCATION!)
        for src in state.get("sources") or []:
            s_hdr = (
                f"## Source `{src['source_id']}` (work_id=`{src['work_id']}` | lang=`{src['language']}` | "
                f"year=`{src.get('year') or 'unspecified'}` | scope=`{src['reading_scope']}` | "
                f"access=`{src['access_status']}` | doi=`{src.get('doi') or 'none'}`)\n"
            )
            s_lines = [f"- **Title**: {src['title']}"]
            if src.get("source_card_file"):
                s_lines.append(f"- **Merged Reading Card**: `{src['source_card_file']}` (already merged; do NOT double-count)")
            excerpts = src.get("excerpts") or []
            if not excerpts:
                s_lines.append("- **(NO VERBATIM EXCERPTS AVAILABLE — do NOT fabricate quotes or definitions; evaluate access_failed/unread/missing honestly!)**")
            for ex in excerpts:
                quants = mine_quant_tokens(ex["quote"])
                q_tag = f" | quants={quants}" if quants else ""
                s_lines.append(
                    f"- **EXCERPT_ID**: `{ex['excerpt_id']}` | **SOURCE_ID**: `{src['source_id']}` | **LOCATOR**: `{ex.get('locator') or 'excerpt'}`{q_tag}\n"
                    f"  - QUOTE: {ex['quote']}"
                )
                if ex.get("context_note"):
                    s_lines.append(f"  - NOTE_DO_NOT_QUOTE: {ex['context_note']}")
            blocks.extend(cls._split_long_block(f"source:{src['source_id']}", s_hdr, "\n".join(s_lines) + "\n", body_budget))

        # 5. Bilingual anchors & competing translations
        b_hints = state.get("bilingual_hints") or []
        comp_tr = state.get("competing_translations") or {}
        if b_hints or comp_tr:
            bh_lines = [
                f"- `{h['zh']}` <-> `{h['en']}` (`{h['source_id']}/{h['excerpt_id']}`)"
                for h in b_hints
            ]
            if comp_tr:
                bh_lines.append(f"- **Competing EN Variants**: `{json.dumps(comp_tr, ensure_ascii=False)}`")
            blocks.extend(cls._split_long_block("bilingual_anchors", "## Co-Contextual Bilingual Anchors & Competing Variants\n", "\n".join(bh_lines) + "\n", body_budget))

        # 6. Manuscript sections for 5-dim consistency auditing (FULL)
        m_secs = state.get("manuscript_sections") or []
        for idx, sec in enumerate(m_secs, 1):
            sec_hdr = f"## Manuscript Section {idx}: `{sec['section']}` (file=`{sec['file']}`)\n"
            blocks.extend(cls._split_long_block(f"manuscript:{sec['section'][:32]}", sec_hdr, sec["text"] + "\n", body_budget))

        if not blocks:
            blocks.append(("corpus_summary", "## Corpus Summary\n- No structured excerpts or manuscript sections detected.\n"))

        # Pack blocks greedily into <= max_chunk_bytes files
        chunk_records: list[dict[str, Any]] = []
        cur_items: list[tuple[str, str]] = []
        cur_bytes = 0

        def _write_chunk(seq_no: int, items: list[tuple[str, str]]) -> None:
            ch_fp = work_dir / f"atlas_chunk_{seq_no:02d}.md"
            hdr = f"# Bilingual TBX Atlas Dossier Chunk {seq_no:02d} (`{meta['case_id']}` | mode=`{meta['mode']}`)\n\n"
            body_txt = "\n".join(txt.strip() for _, txt in items).strip() + "\n"
            full_txt = hdr + body_txt
            ch_fp.write_text(full_txt, encoding="utf-8")
            sec_tags: list[str] = []
            for lbl, _ in items:
                if lbl not in sec_tags:
                    sec_tags.append(lbl)
            chunk_records.append({
                "file": ch_fp.name,
                "path": str(ch_fp),
                "bytes": cls._utf8_len(full_txt),
                "sections": sec_tags,
            })

        chunk_no = 1
        hdr_reserve = 120
        for lbl, blk_txt in blocks:
            blk_b = cls._utf8_len(blk_txt) + 2
            if cur_items and (hdr_reserve + cur_bytes + blk_b) > max_chunk_bytes:
                _write_chunk(chunk_no, cur_items)
                chunk_no += 1
                cur_items = []
                cur_bytes = 0
            cur_items.append((lbl, blk_txt))
            cur_bytes += blk_b
        if cur_items:
            _write_chunk(chunk_no, cur_items)

        # Render atlas_index.md strictly <= max_chunk_bytes
        idx_lines = [
            f"# Bilingual TBX Atlas Master Index (`{meta['case_id']}` | mode=`{meta['mode']}`)",
            "",
            f"- **Title**: {meta['title']}",
            f"- **Domain / Subfield**: `{meta['domain'] or 'unspecified'}` / `{meta['subfield'] or 'unspecified'}` | **Target Count**: `{meta['target_term_count'] or 'unbounded'}` (never fabricate)",
            f"- **Scope**: `{', '.join(meta['scope']) or 'per input'}` | **Input Version**: `{state.get('library_version_in') or '1.0.0'}` | **Network**: `{meta['network_policy']}`",
            f"- **Independent Works**: `{ws['unique_works']}` unique works from `{ws['source_entries']}` source entries (langs=`{ws['languages']}`)",
            f"- **Inventory**: existing_terms=`{len(ex_terms)}`, existing_evidence=`{len(ex_ev)}`, change_requests=`{len(crs)}`, manuscript_sections=`{len(m_secs)}`",
            f"- **Output Contract Keys**: `{', '.join(meta['output_contract_keys']) or 'standard 12-file TBX+Wenyon contract'}`",
            "",
        ]
        if state.get("duplicate_work_links"):
            idx_lines.append("## 1. Same-Paper Dual-Entry `work_id` Deduplication Map (Do NOT Double-Count)")
            for lk in state["duplicate_work_links"]:
                idx_lines.append(f"- `{lk['work_id']}`: `{lk['source_a']}` <-> `{lk['source_b']}` (`{lk['basis']}`)")
            idx_lines.append("")

        if crs:
            cr_ids = [safe_str(cr.get("request_id") or cr.get("id")) for cr in crs]
            idx_lines.append(f"## 2. Change-Request Coverage Checklist ({len(cr_ids)} — Account for 100%)")
            idx_lines.append(f"- Required `request_id`s: `{', '.join(cr_ids)}`")
            idx_lines.append("")

        if state.get("legacy_alerts") or valid_legacy_ev_ids or broken_legacy_ev_ids:
            idx_lines.append("## 3. Legacy Library Pre-Audit Alerts & Evidence ID Continuity")
            if valid_legacy_ev_ids:
                idx_lines.append(f"- **PRESERVE valid legacy `evidence_id`s verbatim**: `{', '.join(valid_legacy_ev_ids)}` (name newly added evidence `EV-NEW-01`, `EV-NEW-02`, ...)")
            if broken_legacy_ev_ids:
                idx_lines.append(f"- **DROP dangling/ungrounded legacy `evidence_id`s**: `{', '.join(broken_legacy_ev_ids)}`")
            for al in (state.get("legacy_alerts") or [])[:8]:
                idx_lines.append(f"- {al}")
            idx_lines.append("")

        idx_lines.append("## 4. Source Metadata Overview")
        for s in (state.get("sources") or [])[:16]:
            idx_lines.append(
                f"- `{s['source_id']}` | `{s['work_id']}` | `{s['language']}` | scope=`{s['reading_scope']}` | "
                f"access=`{s['access_status']}` | excerpts=`{len(s.get('excerpts') or [])}` | doi=`{s.get('doi') or '-'}`"
            )
        if len(state.get("sources") or []) > 16:
            idx_lines.append(f"- *(+{len(state['sources']) - 16} additional sources listed in chunks below)*")
        idx_lines.append("")

        manifest_lines = [
            "## 5. Dossier Chunks (Read ALL in Parallel in Turn 2)",
            "| Chunk File | Bytes | Contents |",
            "|---|---|---|",
        ]
        for cr in chunk_records:
            manifest_lines.append(f"| `/app/work/{cr['file']}` | `{cr['bytes']} B` | `{', '.join(cr['sections'][:6])}` |")
        manifest_lines.extend([
            "",
            "## 6. Fast Split-Turn Execution Protocol (Write Each File STRICTLY ONCE — Zero Rewrite Loops!)",
            "1. **Turn 2**: Call `read_file` in parallel on ALL `/app/work/atlas_chunk_*.md` files above.",
            "2. **Turn 3A-1**: Call `write_file` ONCE (`<= 6,500 B`, **minified single-line JSON, NO indentation**) to `/app/work/atlas_terms.json` with `library_version`, `executive_summary`, `terms[]` (short attested `aliases` <= 4 words only), `pending[]` (`definition: \"\"` & NO `administrative_status` + 5 gap codes), `uncertainties[]`, `contract_overrides`.",
            "3. **Turn 3A-2**: Call `write_file` ONCE (`<= 6,500 B`, **minified single-line JSON, NO indentation**) to `/app/work/atlas_evidence_changes.json` with `evidence[]` (**OMIT `quote` & `locator` — `finalize` deterministically hydrates 100% verbatim `quote` & `locator` from `excerpt_id`!** Preserve valid legacy `evidence_id`s & use `EV-NEW-01`.. for new ones) + `changes[]` (100% `request_id`/`term_id` coverage).",
            "4. **Turn 3B**: Call `write_file` ONCE (`<= 8,500 B`) to `/app/work/atlas_evolution_report.md` with deep cross-document concept evolution, synonym-cluster disambiguation, `work_id` dedup analysis, and quantitative boundary reconciliation.",
            "5. **Turn 4**: Run `python3 /skills/weekly-skill/scripts/run_skill.py finalize --input /input --work /app/work --out /app/output --autofix` and STOP immediately on `DONE_STOP_NOW`.",
        ])

        tail_txt = "\n".join(manifest_lines).strip() + "\n"
        head_txt = "\n".join(idx_lines).strip() + "\n\n"
        budget = max_chunk_bytes - cls._utf8_len(tail_txt)
        if cls._utf8_len(head_txt) > budget:
            head_b = head_txt.encode("utf-8")[: max(300, budget - 48)].decode("utf-8", errors="ignore").rstrip()
            head_txt = head_b + "\n...(overview trimmed; full metadata inside chunks)\n\n"
        idx_full = head_txt + tail_txt
        if cls._utf8_len(idx_full) > max_chunk_bytes:
            idx_full = idx_full.encode("utf-8")[: max_chunk_bytes - 4].decode("utf-8", errors="ignore").rstrip() + "\n"
        index_fp.write_text(idx_full, encoding="utf-8")
        return {
            "index_path": str(index_fp),
            "index_bytes": cls._utf8_len(idx_full),
            "chunks": chunk_records,
        }
