"""Core terminology normalization, schema-alias decoding, Union-Find work clustering, and pattern miners."""
from __future__ import annotations

from collections import defaultdict
from difflib import SequenceMatcher
import re
from typing import Any, Iterable, NamedTuple
import unicodedata

MODE_ALIASES: dict[str, str] = {
    "audit": "audit",
    "review": "audit",
    "verify": "audit",
    "check": "audit",
    "build": "build",
    "create": "build",
    "new": "build",
    "maintain": "maintain",
    "update": "maintain",
    "evolve": "maintain",
}

ADMIN_STATUS_ALIASES: dict[str, str] = {
    "preferredterm-admn-sts": "preferredTerm-admn-sts",
    "preferred": "preferredTerm-admn-sts",
    "preferredterm": "preferredTerm-admn-sts",
    "canonical": "preferredTerm-admn-sts",
    "admittedterm-admn-sts": "admittedTerm-admn-sts",
    "admitted": "admittedTerm-admn-sts",
    "admittedterm": "admittedTerm-admn-sts",
    "alias": "admittedTerm-admn-sts",
    "synonym": "admittedTerm-admn-sts",
    "deprecatedterm-admn-sts": "deprecatedTerm-admn-sts",
    "deprecated": "deprecatedTerm-admn-sts",
    "deprecatedterm": "deprecatedTerm-admn-sts",
    "rejected": "deprecatedTerm-admn-sts",
    "supersededterm-admn-sts": "supersededTerm-admn-sts",
    "superseded": "supersededTerm-admn-sts",
}

SUPPORT_TYPE_ALIASES: dict[str, str] = {
    "definition": "definition",
    "intensional_definition": "definition",
    "def": "definition",
    "bilingual_mapping": "bilingual_mapping",
    "bilingual": "bilingual_mapping",
    "translation": "bilingual_mapping",
    "mapping": "bilingual_mapping",
    "term_usage": "term_usage",
    "usage": "term_usage",
    "context": "term_usage",
}

CHANGE_ACTION_ALIASES: dict[str, str] = {
    "add": "add",
    "create": "add",
    "insert": "add",
    "modify": "modify",
    "update": "modify",
    "edit": "modify",
    "revise": "modify",
    "correct": "modify",
    "merge": "merge",
    "consolidate": "merge",
    "dedup": "merge",
    "split": "split",
    "disambiguate": "split",
    "deprecate": "deprecate",
    "retire": "deprecate",
    "move_to_pending": "move_to_pending",
    "pending": "move_to_pending",
    "defer": "move_to_pending",
    "demote": "move_to_pending",
}

GAP_CODES: tuple[str, ...] = (
    "missing",
    "unread",
    "access_failed",
    "concept_mismatch",
    "ambiguous_request",
)

SI_NOTATION_FAMILIES: dict[str, tuple[str, tuple[str, ...]]] = {
    "micrometer": ("μm", ("μm", "µm", "um")),
    "celsius": ("°C", ("°C", "℃", "deg C", "degC")),
    "specific_volume": ("cm³/g", ("cm³/g", "cm3/g", "cm^3/g")),
    "specific_area": ("m²/g", ("m²/g", "m2/g", "m^2/g")),
    "rel_pressure": ("p/p₀", ("p/p₀", "p/p0", "P/P0", "P/P₀")),
    "conductivity": ("mS/cm", ("mS/cm", "mS cm-1", "mS·cm⁻¹")),
    "current_density": ("mA/cm²", ("mA/cm²", "mA/cm2", "mA cm-2", "mA·cm⁻²")),
}

DOI_PATTERN = re.compile(r"\b(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)\b")
ZH_PAREN_EN = re.compile(r"((?:[A-Za-z0-9α-ωΑ-Ω\-]{1,4})?[\u4e00-\u9fff][^\s()（）,，;；。:：“”\"'「」]{1,22})\s*[（(]\s*([A-Za-z][A-Za-z0-9\s\-/,.'+]{1,64})\s*[）)]")
EN_PAREN_ZH = re.compile(r"\b([A-Za-z][A-Za-z0-9\s\-/]{2,48})\s*[（(]\s*((?:[A-Za-z0-9α-ωΑ-Ω\-]{1,4})?[\u4e00-\u9fff][^\s()（）,，;；。:：“”\"'「」]{1,22})\s*[）)]")
ABBR_PAREN = re.compile(r"([A-Za-z][A-Za-z0-9\-\s]{4,56}|[\u4e00-\u9fff]{2,18})\s*[（(]\s*([A-Z][A-Z0-9\-]{1,7})\s*[）)]")
BARE_ABBR = re.compile(r"(?<![A-Za-z0-9\-/])([A-Z]{2,6}(?:[0-9][A-Z0-9]*)?)(?![A-Za-z0-9\-])")
INEQ_SCAN = re.compile(
    r"(<=|>=|≤|≥|<|>)\s*(\d+(?:\.\d+)?)\s*(nm|μm|µm|um|Å|eV|mV|V|K|°C|℃|Pa|kPa|MPa|%|mS/cm|cm³/g|cm3/g|m²/g|m2/g|mA/cm²|mA/cm2)?",
    re.IGNORECASE,
)
QUANT_TOKEN = re.compile(
    r"(?:(?:<=|>=|<|>|≤|≥|~|≈)\s*)?\d+(?:\.\d+)?(?:e[+-]?\d+)?(?:\s*[-–—~～至到]\s*\d+(?:\.\d+)?(?:e[+-]?\d+)?)?\s*"
    r"(?:nm|μm|µm|um|mm|Å|eV|meV|mV|V|K|°C|℃|Pa|kPa|MPa|GPa|%|wt%|mol%|RH|"
    r"cm\^-3|cm⁻³|cm³/g|cm3/g|m²/g|m2/g|mL/g|mS/cm|S/cm|mA/cm²|mA/cm2|mAh/g|fs|ps|ns|μs|us|ms|h|min|s)"
    r"|(?:p\s*/\s*p[0₀]\s*(?:<=|>=|<|>|≤|≥|=|≈)?\s*\d+(?:\.\d+)?(?:\s*[-–—~～]\s*\d+(?:\.\d+)?)?)"
    r"|(?:0\.\d{2,4}\s*(?:threshold|判据|criterion))"
    r"|(?:1-sun\s+AM1\.5G)",
    re.IGNORECASE,
)
COMMON_NON_DOMAIN_ABBRS = frozenset({
    "ID", "DOI", "URL", "PDF", "JSON", "CSV", "TSV", "XML", "UTF", "ISO", "TBX",
    "MD", "TXT", "HTML", "HTTP", "HTTPS", "OK", "NA", "TBD", "SI", "RH", "AM",
    "C01", "C02", "C03", "EV", "CR", "CHG", "WORK", "SRC", "TERM", "PEND",
})


class BilingualPair(NamedTuple):
    zh: str
    en: str
    source_id: str
    excerpt_id: str


class InequalityBound(NamedTuple):
    op: str
    value: float
    unit: str


def safe_str(val: Any) -> str:
    """Normalize scalar JSON fields to NFC UTF-8 text while never emitting literal 'None'."""
    if val is None:
        return ""
    if isinstance(val, bool):
        return "true" if val else "false"
    txt = unicodedata.normalize("NFC", str(val)).strip()
    return "" if txt in {"None", "null", "NULL"} else txt


def squash_spaces(val: Any) -> str:
    return re.sub(r"\s+", " ", safe_str(val)).strip()


def fold_key(val: Any) -> str:
    s = unicodedata.normalize("NFKC", safe_str(val)).lower()
    return re.sub(r"[\s\-_.,;:()（）\[\]{}'\"“”‘’/\\·•]+", "", s)


def fold_quote(val: Any) -> str:
    s = squash_spaces(val).lower()
    return s.translate(str.maketrans({"“": '"', "”": '"', "‘": "'", "’": "'"}))


def normalize_doi(raw: Any) -> str:
    s = safe_str(raw)
    if not s:
        return ""
    s = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", s, flags=re.I)
    s = re.sub(r"^doi:\s*", "", s, flags=re.I).strip().rstrip(".,;)]}\"'")
    hit = DOI_PATTERN.search(s)
    return (hit.group(1).rstrip(".,;)]}") if hit else s).lower()


def str_list(raw: Any) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, str):
        v = squash_spaces(raw)
        return [v] if v else []
    if isinstance(raw, Iterable) and not isinstance(raw, (bytes, bytearray, dict)):
        out: list[str] = []
        seen: set[str] = set()
        for item in raw:
            v = squash_spaces(item)
            if v and v not in seen:
                seen.add(v)
                out.append(v)
        return out
    return []


def coerce_mode(raw: Any, fallback: str = "build") -> str:
    return MODE_ALIASES.get(safe_str(raw).lower(), fallback)


def coerce_admin_status(raw: Any, fallback: str = "preferredTerm-admn-sts") -> str:
    return ADMIN_STATUS_ALIASES.get(safe_str(raw).lower(), fallback)


def coerce_support_type(raw: Any) -> str:
    return SUPPORT_TYPE_ALIASES.get(safe_str(raw).lower(), "term_usage")


def coerce_change_action(raw: Any) -> str:
    low = safe_str(raw).lower()
    if "pending" in low:
        return "move_to_pending"
    return CHANGE_ACTION_ALIASES.get(low, "modify")


def detect_gap_code(text: str) -> str:
    low = safe_str(text).lower()
    for code in GAP_CODES:
        if re.search(rf"(?<![a-z0-9_]){re.escape(code)}(?![a-z0-9_])", low):
            return code
    return ""


def contains_cjk(text: str) -> bool:
    return any("\u4e00" <= ch <= "\u9fff" for ch in text)


FULL_AND_ABBR_PAT = re.compile(r"^([A-Za-z][A-Za-z0-9\s\-/']{3,58})[,;]\s*([A-Z][A-Z0-9\-]{1,8})$")
SLASH_BILINGUAL_PAT = re.compile(
    r"([\u4e00-\u9fff][^\s/()（）,，;；。:：“”\"'「」]{1,22})\s*/\s*([A-Za-z][A-Za-z0-9\s\-']{2,56})"
)


def mine_bilingual_pairs(text: str, source_id: str = "", excerpt_id: str = "") -> list[BilingualPair]:
    """Mine co-contextual ZH(EN), EN(ZH), and slash-delimited ZH / EN mappings."""
    found: list[BilingualPair] = []
    seen: set[tuple[str, str]] = set()

    def _emit(zh_raw: str, en_raw: str) -> None:
        zh, en = squash_spaces(zh_raw), squash_spaces(en_raw)
        if not (contains_cjk(zh) and len(en) >= 2):
            return
        split_hit = FULL_AND_ABBR_PAT.match(en)
        clean_en = squash_spaces(split_hit.group(1)) if split_hit else en
        clean_en = re.split(r"[,，;；]", clean_en, maxsplit=1)[0].strip()
        if len(clean_en) < 2:
            return
        if (zh, clean_en) not in seen:
            seen.add((zh, clean_en))
            found.append(BilingualPair(zh, clean_en, source_id, excerpt_id))

    for zh_r, en_r in ZH_PAREN_EN.findall(text):
        _emit(zh_r, en_r)
    for en_r, zh_r in EN_PAREN_ZH.findall(text):
        _emit(zh_r, en_r)
    for zh_r, en_r in SLASH_BILINGUAL_PAT.findall(text):
        _emit(zh_r, en_r)
    return found


def mine_inequalities(text: str) -> list[InequalityBound]:
    op_norm = {"≤": "<=", "≥": ">="}
    bounds: list[InequalityBound] = []
    for op_raw, num_raw, unit_raw in INEQ_SCAN.findall(text):
        try:
            num = float(num_raw)
        except ValueError:
            continue
        unit = safe_str(unit_raw).lower().replace("µ", "u").replace("μ", "u")
        bounds.append(InequalityBound(op_norm.get(op_raw, op_raw), num, unit))
    return bounds


def mine_quant_tokens(text: str) -> list[str]:
    out: list[str] = []
    for m in QUANT_TOKEN.finditer(text):
        tok = squash_spaces(m.group(0))
        if tok and tok not in out:
            out.append(tok)
    return out


def mine_abbreviations(text: str) -> tuple[dict[str, str], list[str]]:
    """Return ({abbr: expansion_text}, [bare_abbrs_in_order_of_appearance])."""
    expansions: dict[str, str] = {}
    for full, abbr in ABBR_PAREN.findall(text):
        if abbr not in COMMON_NON_DOMAIN_ABBRS and abbr not in expansions:
            expansions[abbr] = squash_spaces(full)
    bare: list[str] = []
    for abbr in BARE_ABBR.findall(text):
        if abbr not in COMMON_NON_DOMAIN_ABBRS and not abbr.isdigit():
            bare.append(abbr)
    return expansions, bare


class WorkClusterer:
    """Disjoint-set (Union-Find) deduplicator collapsing multi-entry records of the same paper."""

    def __init__(self, count: int) -> None:
        self._parent = list(range(count))

    def find(self, i: int) -> int:
        while self._parent[i] != i:
            self._parent[i] = self._parent[self._parent[i]]
            i = self._parent[i]
        return i

    def union(self, a: int, b: int) -> bool:
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return False
        if ra < rb:
            self._parent[rb] = ra
        else:
            self._parent[ra] = rb
        return True

    @classmethod
    def cluster_sources(cls, records: list[dict[str, Any]]) -> list[dict[str, str]]:
        """Assign canonical `work_id` in-place and return list of deduplicated link explanations."""
        n = len(records)
        uf = cls(n)
        links: list[dict[str, str]] = []
        title_keys = [fold_key(r.get("title")) for r in records]
        dois = [normalize_doi(r.get("doi") or r.get("url")) for r in records]
        rep_ids = [fold_key(r.get("report_id") or r.get("standard_id")) for r in records]
        explicit_wids = [safe_str(r.get("work_id")) for r in records]

        for i in range(n):
            for j in range(i + 1, n):
                basis = ""
                if dois[i] and dois[i] == dois[j]:
                    basis = "identical_doi"
                elif explicit_wids[i] and explicit_wids[i] == explicit_wids[j]:
                    basis = "shared_work_id"
                elif rep_ids[i] and rep_ids[i] == rep_ids[j]:
                    basis = "identical_report_id"
                elif len(title_keys[i]) >= 12 and len(title_keys[j]) >= 12:
                    ratio = SequenceMatcher(None, title_keys[i], title_keys[j]).ratio()
                    if ratio >= 0.90:
                        basis = f"title_fingerprint(sim={ratio:.2f})"
                if basis:
                    uf.union(i, j)
                    links.append({
                        "source_a": records[i]["source_id"],
                        "source_b": records[j]["source_id"],
                        "basis": basis,
                    })

        groups: dict[int, list[int]] = defaultdict(list)
        for idx in range(n):
            groups[uf.find(idx)].append(idx)

        seq = 1
        for root_idx in sorted(groups):
            members = groups[root_idx]
            chosen_wid = next((explicit_wids[m] for m in members if explicit_wids[m]), "")
            if not chosen_wid:
                chosen_wid = f"WORK-{seq:02d}"
                seq += 1
            for m in members:
                records[m]["work_id"] = chosen_wid

        sid_to_wid = {r["source_id"]: r["work_id"] for r in records}
        for lk in links:
            lk["work_id"] = sid_to_wid.get(lk["source_a"], "")
        return links


def summarize_work_inventory(sources: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute non-double-counted independent-work counts, language mix, and multi-entry groups."""
    by_work: dict[str, list[str]] = defaultdict(list)
    lang_by_work: dict[str, str] = {}
    for src in sources:
        wid = safe_str(src.get("work_id")) or safe_str(src.get("source_id"))
        by_work[wid].append(safe_str(src.get("source_id")))
        lang = safe_str(src.get("language")).lower() or "unknown"
        if wid not in lang_by_work or lang_by_work[wid] == "unknown":
            lang_by_work[wid] = lang

    lang_counts: dict[str, int] = {}
    for lang in lang_by_work.values():
        lang_counts[lang] = lang_counts.get(lang, 0) + 1

    multi_entry = {wid: sorted(set(sids)) for wid, sids in by_work.items() if len(set(sids)) > 1}
    return {
        "source_entries": len(sources),
        "unique_works": len(by_work),
        "languages": lang_counts,
        "multi_entry_works": multi_entry,
    }
