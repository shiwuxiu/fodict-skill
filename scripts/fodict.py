#!/usr/bin/env python3
"""
fodict.py — Zero-dependency CLI for dict.fo (FoDict) public read-only APIs.

Covers all public read-only capabilities on https://dict.fo:
  - lookup   : Unified one-shot lookup (AI Wiki + Sanskrit lexicon + Character aux + 292 dictionaries)
  - wiki     : 4-language AI Buddhist encyclopedia (zh-Hans / zh-Hant / en / ja) with citations & divergences
  - dicts    : Multi-dictionary search across 292 Buddhist, Sanskrit/Pali/Tibetan & Chinese lexicons
  - sanskrit : 43,000+ Sanskrit word/root lookup (IAST, ASCII-stripped, or Chinese reverse lookup)
  - tts      : 48kHz Sanskrit pronunciation WAV synthesis (male / female)
  - char     : Single-character phonology, radicals, strokes & variant auxiliary data
  - suggest  : Headword autocomplete suggestions
  - batch    : Concurrent batch lookup for term lists
  - health   : Live service status and dictionary/entry scale

Standard library only (Python 3.8+). No authentication or API key required.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
import json
import os
import re
import sys
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

DEFAULT_BASE_URL = os.environ.get("FODICT_BASE_URL", "https://dict.fo").rstrip("/")
USER_AGENT = "fodict-skill/2.0 (+https://github.com/shiwuxiu/fodict-skill)"
DEFAULT_TIMEOUT = 15

# Mirror dict.fo frontend cleaning rules (definitionClean.ts)
NAV_BOILERPLATE_RE = re.compile(
    r"^(?:返回首页|返回目录|回首页|上一条\s*下一条|上一词\s*下一词|上一条|下一条|上一词|下一词)$"
)
PAGE_REF_RE = re.compile(
    r"^(?:第?\d{1,5}[页頁]|(?:p{1,2}\.?\s*|第?\d{1,3}[卷冊册]\s*)\d{1,5}[a-dA-D]?|\d{1,5}[a-dA-D]|\d{1,5}\s*[-–~—]\s*\d{1,2}[a-dA-D]?)"
    r"(?:\s*[-–~—]\s*\d{1,5}[a-dA-D]?)?$"
)
DATE_OR_YEAR_RANGE_RE = re.compile(r"^(?:\d{4}[-/.]\d{1,2}[-/.]\d{1,2}|\d{3,4}\s*[-–~—]\s*\d{3,4})$")
VALID_CATEGORIES = ("buddhist", "hanzi", "sanskrit_pali", "tibetan", "foreign")
CATEGORY_LABELS = {
    "buddhist": "佛学",
    "hanzi": "汉语",
    "sanskrit_pali": "梵巴",
    "tibetan": "藏学",
    "foreign": "外语",
}
ORIGIN_BOILERPLATE_RE = re.compile(r"^(?:[来來]自|From\s*[:：])\s*(.+)$", re.IGNORECASE)
LINK_REDIRECT_RE = re.compile(r"^@@@LINK=(.+)$", re.IGNORECASE)

# Preserve literal angle-bracket glosses in Tibetan/philological entries (e.g., <badzra>)
HTML_TAG_NAMES = (
    "a|abbr|article|b|blockquote|body|br|center|cite|code|dd|div|dl|dt|em|font|"
    "h[1-6]|head|hr|html|i|img|li|link|meta|noscript|ol|p|pre|rp|rt|ruby|s|script|"
    "section|small|span|strong|style|sub|sup|table|tbody|td|template|th|thead|title|tr|u|ul|wbr"
)
LITERAL_ANGLE_RE = re.compile(
    rf"<(?!/?(?:{HTML_TAG_NAMES})(?=[\s/>])[^<>]*>|!--|!doctype\b)",
    re.IGNORECASE,
)
BLOCK_CLOSE_RE = re.compile(
    r"<br\b[^>]*>|</(?:p|div|li|tr|h[1-6]|section|article|blockquote)\s*>",
    re.IGNORECASE,
)
INLINE_ADJ_RE = re.compile(
    r"([A-Za-z\u00c0-\u024f0-9])</(?:a|span|td|th|dt|dd)><(?:a|span|td|th|dt|dd)\b[^>]*>(?=[A-Za-z\u00c0-\u024f0-9])",
    re.IGNORECASE,
)

MATCH_LABELS = {
    "exact": "精确",
    "term": "精确",
    "reviewed_alias": "别名",
    "dictionary_alias": "别名",
    "canonical_alias": "关联",
    "alias": "别名",
    "normalized": "规范形",
    "normalized_form": "规范形",
    "script_variant": "异体",
    "concept": "同概念",
    "query_anchor": "语境",
    "semantic": "语义关联",
    "prefix": "前缀",
}

LANGUAGE_LABELS = {
    "zh": "汉语",
    "en": "英语",
    "ja": "日语",
    "ko": "韩语",
    "de": "德语",
    "pi": "巴利语",
    "pa": "巴利语",
    "sa": "梵语",
    "bo": "藏语",
    "mixed": "多语对照",
    "pra": "健陀罗语",
    "si": "僧伽罗语",
}


class _PlainTextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_depth = 0
        self._skip_tags = {"script", "style", "template", "noscript"}
        self._parts: List[str] = []

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        if tag.lower() in self._skip_tags:
            self._skip_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in self._skip_tags and self._skip_depth > 0:
            self._skip_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0:
            self._parts.append(data)

    def text(self) -> str:
        return "".join(self._parts)


def decode_dictionary_html(value: str) -> str:
    if not value:
        return ""
    text = value
    markup = LITERAL_ANGLE_RE.sub("&lt;", value)
    if "<" in markup or re.search(r"&(?:#\d+|#x[\da-f]+|[a-z][a-z0-9]+);", value, re.IGNORECASE):
        source = INLINE_ADJ_RE.sub(r"\1 ", markup)
        source = BLOCK_CLOSE_RE.sub("\n", source)
        parser = _PlainTextExtractor()
        parser.feed(source)
        parser.close()
        text = parser.text()
    return text.replace("\r\n", "\n").replace("\r", "\n").replace("\u00a0", " ")


_TRAD_TO_SIMP_SOURCE = str.maketrans("辭詞織廣說學語漢譯經論傳華國書體編", "辞词织广说学语汉译经论传华国书体编")


def _norm_source_name(value: str) -> str:
    s = unicodedata.normalize("NFKC", value)
    s = re.sub(r"\s+", "", s).translate(_TRAD_TO_SIMP_SOURCE)
    return s.lower()


def _is_origin_boilerplate(line: str, source_dict: Optional[str] = None) -> bool:
    m = ORIGIN_BOILERPLATE_RE.match(line)
    if not m:
        return False
    name = _norm_source_name(m.group(1))
    if name in ("nakamura", "nakamura佛教辞典", "fodict"):
        return True
    return bool(source_dict and name == _norm_source_name(source_dict))


def clean_definition_text(
    raw: str,
    term: Optional[str] = None,
    source_dict: Optional[str] = None,
    excerpt: Optional[str] = None,
) -> Dict[str, Any]:
    raw_stripped = (raw or "").strip()
    m_link = LINK_REDIRECT_RE.match(raw_stripped)
    if m_link:
        return {
            "text": "",
            "page_ref": None,
            "is_stub_only": True,
            "redirect_target": m_link.group(1).strip(),
        }

    decoded = decode_dictionary_html(raw or "")
    body = decode_dictionary_html(excerpt or "") if (excerpt and not decoded.strip()) else decoded
    lines = body.split("\n")
    norm_term = unicodedata.normalize("NFC", term.strip()) if term else None

    def is_margin(line: str) -> bool:
        return (not line) or bool(NAV_BOILERPLATE_RE.match(line)) or _is_origin_boilerplate(line, source_dict)

    start = 0
    end = len(lines)
    echoes: List[str] = []
    while start < end:
        line = lines[start].strip()
        if not is_margin(line):
            if norm_term is None or unicodedata.normalize("NFC", line) != norm_term:
                break
            echoes.append(line)
        start += 1
    while end > start and is_margin(lines[end - 1].strip()):
        end -= 1

    cleaned = "\n".join(lines[start:end])
    cleaned = re.sub(r"[ \t]+\n", "\n", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    cleaned = re.sub(r"(^|\n)([^\n]{1,18})\n\n(?=[^\n]{1,18}(?:\n|$))", r"\1\2\n", cleaned)
    cleaned = cleaned.strip()

    # Detect single-line or multi-line page-reference-only stubs (e.g. "671c\n1056b", "1437-2")
    # while preserving dates (2026-12-14) and lifespan year ranges (0602–0664).
    non_empty_lines = [ln.strip() for ln in cleaned.split("\n") if ln.strip()]
    non_echo_lines = [
        ln for ln in non_empty_lines
        if norm_term is None or unicodedata.normalize("NFC", ln) != norm_term
    ]
    if non_echo_lines and all((not DATE_OR_YEAR_RANGE_RE.match(ln)) and PAGE_REF_RE.match(ln) for ln in non_echo_lines):
        return {
            "text": "",
            "page_ref": ", ".join(non_echo_lines),
            "is_stub_only": True,
            "redirect_target": None,
        }

    if cleaned and echoes and (len(echoes) > 1 or re.match(r"^[者，。、：；]", cleaned)):
        cleaned = "\n".join(echoes + [cleaned])

    return {
        "text": cleaned,
        "page_ref": None,
        "is_stub_only": not bool(cleaned),
        "redirect_target": None,
    }


def format_language(lang: Optional[str]) -> str:
    if not lang:
        return ""
    parts = [LANGUAGE_LABELS.get(p, p) for p in re.split(r"[-_/]", lang.lower()) if p]
    return " · ".join(parts)


def format_match(kind: Optional[str]) -> str:
    if not kind:
        return ""
    return MATCH_LABELS.get(kind, kind)


def _http_get(path: str, params: Optional[Dict[str, Any]] = None, base_url: str = DEFAULT_BASE_URL, timeout: int = DEFAULT_TIMEOUT) -> Tuple[int, str, bytes]:
    url = base_url + path
    if params:
        clean_params = {k: str(v) for k, v in params.items() if v is not None and v != ""}
        if clean_params:
            sep = "&" if "?" in url else "?"
            url = url + sep + urllib.parse.urlencode(clean_params)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json, audio/wav, */*"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.headers.get("Content-Type", ""), resp.read()
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        raise RuntimeError(f"HTTP {e.code} requesting {url}: {body[:240]}") from e
    except urllib.error.URLError as e:
        raise RuntimeError(f"Network error requesting {url}: {e.reason}") from e


def fetch_json(path: str, params: Optional[Dict[str, Any]] = None, base_url: str = DEFAULT_BASE_URL, timeout: int = DEFAULT_TIMEOUT) -> Any:
    _, _, body = _http_get(path, params=params, base_url=base_url, timeout=timeout)
    return json.loads(body.decode("utf-8"))


def sanitize_item(item: Dict[str, Any], base_url: str = DEFAULT_BASE_URL) -> Dict[str, Any]:
    """Strip non-user-facing internal keys and attach cleaned definition + absolute scan URLs."""
    cleaned = clean_definition_text(
        item.get("definition") or "",
        term=item.get("term"),
        source_dict=item.get("source_dict"),
        excerpt=item.get("definition_excerpt"),
    )
    scans = []
    for asset in item.get("scan_assets") or []:
        url = asset.get("url") or ""
        if url.startswith("/"):
            url = base_url + url
        scans.append({"title": asset.get("title"), "page": asset.get("page"), "url": url})

    out: Dict[str, Any] = {
        "term": item.get("term"),
        "source_dict": item.get("source_dict"),
        "category": item.get("category"),
        "language": item.get("language"),
        "match_kind": item.get("match_kind"),
        "matched_form": item.get("matched_form"),
        "synonyms": item.get("synonyms") or [],
        "text": cleaned["text"],
        "page_ref": cleaned["page_ref"],
        "is_stub_only": cleaned["is_stub_only"],
        "redirect_target": cleaned["redirect_target"],
        "has_scan_references": bool(item.get("has_scan_references") or scans),
        "scan_assets": scans,
    }
    if item.get("detail_url"):
        du = item["detail_url"]
        out["detail_url"] = base_url + du if du.startswith("/") else du
    return out


def group_and_rank_items(
    items: List[Dict[str, Any]],
    dict_filter: Optional[str] = None,
    lang_filter: Optional[str] = None,
    include_stubs: bool = False,
    base_url: str = DEFAULT_BASE_URL,
) -> Tuple[List[Dict[str, Any]], int]:
    """Group items by source_dict, apply filters, and sink shell-only groups (matching dict.fo UI)."""
    groups: Dict[str, List[Dict[str, Any]]] = {}
    order: List[str] = []
    seen = set()

    for raw in items:
        s = sanitize_item(raw, base_url=base_url)
        src = (s.get("source_dict") or "未标明来源").strip()
        if dict_filter and dict_filter.lower() not in src.lower():
            continue
        if lang_filter:
            item_lang = (s.get("language") or "").lower()
            parts = set(re.split(r"[-_/]", item_lang)) if item_lang else set()
            if lang_filter.lower() not in parts and lang_filter.lower() != item_lang:
                continue
        dedup_key = (src, s.get("term"), s.get("text"), s.get("page_ref"), len(s.get("scan_assets") or []))
        if dedup_key in seen:
            continue
        seen.add(dedup_key)
        if src not in groups:
            groups[src] = []
            order.append(src)
        groups[src].append(s)

    text_rich: List[Dict[str, Any]] = []
    scan_only: List[Dict[str, Any]] = []
    shells: List[Dict[str, Any]] = []
    for src in order:
        src_items = groups[src]
        has_text = any(not x["is_stub_only"] for x in src_items)
        has_scans = any(x["has_scan_references"] for x in src_items)
        entry = {"source_dict": src, "is_shell_only": not (has_text or has_scans), "items": src_items}
        if has_text:
            text_rich.append(entry)
        elif has_scans:
            scan_only.append(entry)
        else:
            shells.append(entry)

    ranked = text_rich + scan_only
    if include_stubs:
        return ranked + shells, len(shells)
    return ranked, len(shells)


def truncate(text: str, max_chars: int) -> str:
    if max_chars <= 0 or len(text) <= max_chars:
        return text
    return text[:max_chars].rstrip() + "…（已截断，加 `--max-chars 0` 查看全文）"


def resolve_wiki_view(entry: Dict[str, Any], lang: str) -> Dict[str, Any]:
    if lang == "zh-Hans" or lang not in (entry.get("translations") or {}):
        return {
            "lang": "zh-Hans",
            "canonicalTerm": entry.get("canonicalTerm"),
            "category": entry.get("category"),
            "leadSummary": entry.get("leadSummary"),
            "sections": entry.get("sections") or [],
            "divergences": entry.get("divergences") or [],
            "relatedTerms": entry.get("relatedTerms") or [],
            "senses": entry.get("senses") or [],
        }
    tr = entry["translations"][lang]
    return {
        "lang": lang,
        "canonicalTerm": tr.get("canonicalTerm") or entry.get("canonicalTerm"),
        "category": tr.get("category") or entry.get("category"),
        "leadSummary": tr.get("leadSummary") or "",
        "sections": tr.get("sections") or [],
        "divergences": tr.get("divergences") or [],
        "relatedTerms": tr.get("relatedTerms") or [],
        "senses": tr.get("senses") or [],
    }


def render_wiki(
    data: Dict[str, Any],
    lang: str = "zh-Hans",
    sense: Optional[str] = None,
    show_sources: bool = False,
    compact: bool = False,
) -> str:
    if not data or not data.get("found") or not data.get("entry"):
        return "（未收录于 AI 佛学百科，以下请以原辞典释义为准）"
    entry = data["entry"]
    langs = entry.get("availableLanguages") or ["zh-Hans"]
    view = resolve_wiki_view(entry, lang)
    lines: List[str] = []

    title = view["canonicalTerm"]
    cat = view.get("category") or ""
    avail = "/".join(langs)
    header = f"### AI 佛学百科：{title}"
    if cat:
        header += f"  [{cat}]"
    lines.append(header)

    meta: List[str] = []
    if entry.get("matchedViaAlias"):
        meta.append(f"别名命中：`{entry['matchedViaAlias']}`")
    if entry.get("sanskritPali"):
        meta.append("梵/巴：" + " / ".join(entry["sanskritPali"]))
    if entry.get("aliases"):
        meta.append("异名：" + "、".join(entry["aliases"][:10]))
    meta.append(f"可用语言：{avail}（当前：{view['lang']}）")
    if entry.get("coverage"):
        meta.append(f"综合辞典数：{entry['coverage']}")
    lines.append("- " + " ｜ ".join(meta))

    senses = view.get("senses") or []
    if senses:
        lines.append(f"- 多义项：共 {len(senses)} 个义项")
        chosen_senses = senses
        if sense and sense != "all":
            try:
                idx = int(sense) - 1
                if 0 <= idx < len(senses):
                    chosen_senses = [senses[idx]]
            except ValueError:
                matched = [s for s in senses if sense in (s.get("senseId") or "") or sense in (s.get("senseTitle") or "")]
                if matched:
                    chosen_senses = matched
        for idx, s in enumerate(chosen_senses, 1):
            lines.append(f"\n#### 义项 {idx}：{s.get('senseTitle') or s.get('senseId')}")
            if s.get("leadSummary"):
                lines.append(s["leadSummary"])
            if not compact:
                for sec in s.get("sections") or []:
                    lines.append(f"\n**{sec.get('heading', '')}**")
                    for p in sec.get("paragraphs") or []:
                        cite = "".join(f"[{sid}]" for sid in (p.get("sourceIds") or []))
                        lines.append(f"{p.get('text', '')}{cite}")
                for div in s.get("divergences") or []:
                    lines.append(f"\n**学界/诸典分歧：{div.get('topic', '')}**")
                    for v in div.get("views") or []:
                        cite = "".join(f"[{sid}]" for sid in (v.get("sourceIds") or []))
                        lines.append(f"- {v.get('position', '')}{cite}")
    else:
        if view.get("leadSummary"):
            lines.append(f"\n{view['leadSummary']}")
        if not compact:
            for sec in view.get("sections") or []:
                lines.append(f"\n**{sec.get('heading', '')}**")
                for p in sec.get("paragraphs") or []:
                    cite = "".join(f"[{sid}]" for sid in (p.get("sourceIds") or []))
                    lines.append(f"{p.get('text', '')}{cite}")
            for div in view.get("divergences") or []:
                lines.append(f"\n**学界/诸典分歧：{div.get('topic', '')}**")
                for v in div.get("views") or []:
                    cite = "".join(f"[{sid}]" for sid in (v.get("sourceIds") or []))
                    lines.append(f"- {v.get('position', '')}{cite}")

    rel = view.get("relatedTerms") or []
    if rel:
        lines.append("\n- 相关术语：" + "、".join(rel[:12]))

    if show_sources and entry.get("sources"):
        lines.append("\n**百科来源溯源**")
        for src in entry["sources"]:
            excerpt = (src.get("excerpt") or "").replace("\n", " ").strip()
            if len(excerpt) > 160:
                excerpt = excerpt[:160] + "…"
            lines.append(f"- [{src.get('id')}] 《{src.get('dictionary')}》·「{src.get('headword')}」：{excerpt}")

    disclaimer = entry.get("disclaimer") or "AI 整理，仅供参考（附来源溯源）"
    lines.append(f"\n> {disclaimer}")
    return "\n".join(lines)


def render_sanskrit(data: Dict[str, Any], core_only: bool = False, limit: int = 10) -> str:
    if not data or not data.get("found") or not data.get("items"):
        return "（梵文词根词典无命中）"
    items = data["items"]
    if core_only:
        items = [x for x in items if x.get("isCore")]
    items = items[:limit] if limit > 0 else items
    if not items:
        return "（按核心过滤后无命中）"
    lines = [f"### 梵汉英词根词典（命中 {len(items)} 条）"]
    for it in items:
        core = " ★" if it.get("isCore") else ""
        iast = it.get("iast") or ""
        zh = it.get("zh") or ""
        en = it.get("en") or ""
        lines.append(f"- **{iast}**{core} — {zh}" + (f" ｜ {en}" if en else ""))
    return "\n".join(lines)


def render_character_data(char_data: Optional[Dict[str, Any]]) -> str:
    if not char_data or not char_data.get("items"):
        return ""
    lines = [f"### 单字辅助资料：「{char_data.get('query', '')}」（共 {char_data.get('total_item_count', len(char_data['items']))} 组）"]
    for block in char_data["items"]:
        src = block.get("source") or "字形资料"
        fields = [f"{f.get('label')}: {f.get('value')}" for f in (block.get("fields") or []) if f.get("value")]
        if fields:
            lines.append(f"- **{src}**：" + "；".join(fields))
    if char_data.get("has_more"):
        lines.append(f"  （仍有更多，可运行 `fodict.py char {char_data.get('query', '')} --all` 获取完整资料）")
    return "\n".join(lines)


def render_dicts(
    res: Dict[str, Any],
    *,
    dict_filter: Optional[str] = None,
    lang_filter: Optional[str] = None,
    top: int = 8,
    max_chars: int = 800,
    show_scans: bool = False,
    include_stubs: bool = False,
    base_url: str = DEFAULT_BASE_URL,
) -> str:
    cov = res.get("coverage") or {}
    groups, shell_count = group_and_rank_items(
        res.get("items") or [],
        dict_filter=dict_filter,
        lang_filter=lang_filter,
        include_stubs=include_stubs,
        base_url=base_url,
    )
    lines = [
        f"### 原辞典释义（检索 {cov.get('searched_dictionary_count', '?')} 部，命中 {cov.get('hit_dictionary_count', len(groups))} 部，共 {cov.get('total_item_count', 0)} 条）"
    ]
    cats = res.get("categories") or []
    if len(cats) >= 2:
        cat_summary = " · ".join(f"{c.get('label')}({c.get('key')}) {c.get('dictionary_count')}" for c in cats)
        lines.append(f"- 分类分布：{cat_summary}（可用 `--category <key>` 精准筛选）")
    if shell_count and not include_stubs:
        lines.append(f"- 注：已自动折叠 {shell_count} 部仅含页码/无正文的索引条目（加 `--include-stubs` 可展开）。")
    if cov.get("truncated_dictionary_count"):
        lines.append(
            f"- 注：有 {cov['truncated_dictionary_count']} 部辞典条目数超过当前每部上限 `{cov.get('per_dictionary_limit')}`（可调大 `--limit` 最多至 100）。"
        )
    if not groups:
        lines.append("（无符合条件的辞典释义）")
        return "\n".join(lines)

    shown = groups[:top] if top > 0 else groups
    for g in shown:
        src = g["source_dict"]
        lines.append(f"\n#### 《{src}》（{len(g['items'])} 条）")
        for it in g["items"]:
            tags = []
            ml = format_match(it.get("match_kind"))
            if ml and ml != "精确":
                tags.append(ml)
            ll = format_language(it.get("language"))
            if ll and it.get("language") != "zh":
                tags.append(ll)
            tag_str = f" [{' / '.join(tags)}]" if tags else ""
            lines.append(f"**{it.get('term', '')}**{tag_str}")
            if it.get("redirect_target"):
                lines.append(f"→ 跳转至：`{it['redirect_target']}`")
            elif it.get("text"):
                lines.append(truncate(it["text"], max_chars))
            elif it.get("page_ref"):
                lines.append(f"（原书页码索引：{it['page_ref']}）")
            elif it.get("has_scan_references"):
                lines.append("（本条以原书扫描图呈现）")
            else:
                lines.append("（原辞典仅收词头，无正文释义）")

            if it.get("synonyms"):
                lines.append("同义/异名：" + "、".join(it["synonyms"][:8]))
            if it.get("scan_assets") and (show_scans or it.get("is_stub_only")):
                max_scans = 6 if show_scans else 3
                scan_links = ", ".join(f"p.{a.get('page')} {a.get('url')}" for a in it["scan_assets"][:max_scans])
                lines.append(f"扫描原图：{scan_links}")

    hidden = len(groups) - len(shown)
    if hidden > 0:
        other_names = "、".join(g["source_dict"] for g in groups[len(shown):len(shown) + 12])
        suffix = " 等" if hidden > 12 else ""
        lines.append(f"\n> 其余 {hidden} 部命中辞典未展开（{other_names}{suffix}），可加 `--top 0` 查看全部或用 `--dict <词典名>` 精准筛选。")
    return "\n".join(lines)


def cmd_health(args: argparse.Namespace) -> int:
    data = fetch_json("/api/health", base_url=args.base_url)
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 0
    shards = data.get("local_shards") or {}
    comps = data.get("components") or {}
    print(f"Status: {data.get('status')}")
    print(f"Site:   {args.base_url}")
    if shards:
        print(f"Scale:  {shards.get('dictionaries', '?')} 部辞典 / {shards.get('entries', '?'):,} 词条")
    print(f"Wiki:   {'ready' if comps.get('wiki') else 'unavailable'}")
    print(f"Dicts:  {'ready' if comps.get('dictionary') else 'unavailable'}")
    return 0


def cmd_suggest(args: argparse.Namespace) -> int:
    data = fetch_json("/api/terms/suggestions", {"q": args.query}, base_url=args.base_url)
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 0
    if not data:
        print(f"无「{args.query}」的词头建议。")
        return 0
    for i, item in enumerate(data, 1):
        print(f"{i}. {item.get('term')}  （{item.get('source_dict', '')}）")
    return 0


def cmd_wiki(args: argparse.Namespace) -> int:
    data = fetch_json("/api/wiki/entry", {"q": args.term}, base_url=args.base_url)
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 0
    if args.lang == "all" and data.get("found") and data.get("entry"):
        langs = data["entry"].get("availableLanguages") or ["zh-Hans"]
        blocks = [
            render_wiki(data, lang=lg, sense=args.sense, show_sources=(args.sources and lg == langs[-1]))
            for lg in langs
        ]
        print("\n\n---\n\n".join(blocks))
    else:
        print(render_wiki(data, lang=args.lang, sense=args.sense, show_sources=args.sources))
    return 0


def cmd_sanskrit(args: argparse.Namespace) -> int:
    data = fetch_json("/api/sanskrit/lookup", {"q": args.query}, base_url=args.base_url)
    if args.json:
        if args.core_only and isinstance(data.get("items"), list):
            data = {**data, "items": [x for x in data["items"] if x.get("isCore")]}
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 0
    print(render_sanskrit(data, core_only=args.core_only, limit=args.limit))
    return 0


def cmd_tts(args: argparse.Namespace) -> int:
    text = args.text.strip()
    if not text:
        raise RuntimeError("梵文文本不能为空。")
    if len(text) > 120:
        raise RuntimeError(f"梵文文本长度 {len(text)} 超过接口 120 字符上限，请分段合成。")
    _, ct, body = _http_get(
        "/api/tts/sanskrit",
        {"text": text, "voice": args.voice},
        base_url=args.base_url,
        timeout=30,
    )
    if not body.startswith(b"RIFF"):
        raise RuntimeError(f"返回内容不是有效 WAV 音频（Content-Type={ct}, bytes={len(body)}）。")
    out_path = args.out
    parent = os.path.dirname(os.path.abspath(out_path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(out_path, "wb") as f:
        f.write(body)
    if args.json:
        print(json.dumps({"ok": True, "text": text, "voice": args.voice, "out": out_path, "bytes": len(body), "content_type": ct}, ensure_ascii=False))
    else:
        print(f"已保存 48kHz 梵音 WAV：{out_path}（{len(body):,} bytes，音色：{args.voice}，文本：{text}）")
    return 0


def cmd_char(args: argparse.Namespace) -> int:
    ch = args.char.strip()
    if len(ch) != 1:
        raise RuntimeError(f"`char` 子命令仅支持单个汉字（收到「{ch}」，长度 {len(ch)}）；多字词请使用 `lookup` 或 `dicts`。")
    all_items: List[Dict[str, Any]] = []
    offset = args.offset
    last_data: Dict[str, Any] = {}
    while True:
        data = fetch_json("/api/dictionaries/characters", {"q": ch, "offset": offset}, base_url=args.base_url)
        last_data = data
        items = data.get("items") or []
        all_items.extend(items)
        if not args.all or not data.get("has_more") or not items:
            break
        offset += len(items)
    merged = {**last_data, "items": all_items, "returned_item_count": len(all_items)}
    if args.json:
        print(json.dumps(merged, ensure_ascii=False, indent=2))
        return 0
    rendered = render_character_data(merged)
    print(rendered or f"未找到「{args.char}」的单字辅助资料（该接口仅适用于单个汉字）。")
    return 0


def _resolve_dicts(
    term: str,
    *,
    limit: int,
    prefix: bool,
    context: Optional[str],
    category: Optional[str] = None,
    base_url: str,
) -> Dict[str, Any]:
    params: Dict[str, Any] = {
        "q": term,
        "per_dictionary_limit": max(1, min(100, limit)),
    }
    if prefix:
        params["prefix"] = "true"
    if context:
        params["context"] = context
    if category:
        params["category"] = category
    return fetch_json("/api/dictionaries/resolve", params, base_url=base_url)


def cmd_dicts(args: argparse.Namespace) -> int:
    res = _resolve_dicts(
        args.term,
        limit=args.limit,
        prefix=args.prefix,
        context=args.context,
        category=args.category,
        base_url=args.base_url,
    )
    groups, shell_count = group_and_rank_items(
        res.get("items") or [],
        dict_filter=args.dict,
        lang_filter=args.filter_lang,
        include_stubs=args.include_stubs,
        base_url=args.base_url,
    )

    followed: List[Tuple[str, Dict[str, Any]]] = []
    if args.follow_links:
        targets: List[str] = []
        for g in groups:
            for it in g["items"]:
                t = it.get("redirect_target")
                if t and t != args.term and t not in targets:
                    targets.append(t)
        for target in targets[:3]:
            followed.append((target, _resolve_dicts(target, limit=min(args.limit, 3), prefix=False, context=None, base_url=args.base_url)))

    if args.json:
        payload = {
            "query": res.get("query"),
            "categories": res.get("categories") or [],
            "coverage": res.get("coverage"),
            "character_data": res.get("character_data"),
            "shell_only_omitted_count": 0 if args.include_stubs else shell_count,
            "groups": groups[:args.top] if args.top > 0 else groups,
        }
        if followed:
            payload["followed_redirects"] = [
                {"target": t, "groups": group_and_rank_items(r.get("items") or [], base_url=args.base_url)[0][:5]}
                for t, r in followed
            ]
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    parts = [f"## FoDict 多辞典检索：{args.term}", f"网页直达：{args.base_url}/?q={urllib.parse.quote(args.term)}"]
    char_block = render_character_data(res.get("character_data"))
    if char_block:
        parts.append(char_block)
    parts.append(
        render_dicts(
            res,
            dict_filter=args.dict,
            lang_filter=args.filter_lang,
            top=args.top,
            max_chars=args.max_chars,
            show_scans=args.scans,
            include_stubs=args.include_stubs,
            base_url=args.base_url,
        )
    )
    for target, target_res in followed:
        parts.append(f"\n---\n### 跳转目标：{target}")
        parts.append(render_dicts(target_res, top=5, max_chars=args.max_chars, base_url=args.base_url))
    print("\n\n".join(parts))
    return 0


def _one_lookup(
    term: str,
    *,
    base_url: str,
    limit: int,
    prefix: bool,
    context: Optional[str],
    category: Optional[str] = None,
    want_wiki: bool,
    want_sanskrit: bool,
    want_dicts: bool,
) -> Dict[str, Any]:
    out: Dict[str, Any] = {"query": term, "wiki": None, "sanskrit": None, "dicts": None, "errors": {}}
    tasks: Dict[str, Any] = {}
    with ThreadPoolExecutor(max_workers=3) as pool:
        if want_wiki:
            tasks["wiki"] = pool.submit(fetch_json, "/api/wiki/entry", {"q": term}, base_url)
        if want_sanskrit:
            tasks["sanskrit"] = pool.submit(fetch_json, "/api/sanskrit/lookup", {"q": term}, base_url)
        if want_dicts:
            tasks["dicts"] = pool.submit(_resolve_dicts, term, limit=limit, prefix=prefix, context=context, category=category, base_url=base_url)
        for k, fut in tasks.items():
            try:
                out[k] = fut.result()
            except Exception as e:
                out["errors"][k] = str(e)
    return out


def cmd_lookup(args: argparse.Namespace) -> int:
    res = _one_lookup(
        args.term,
        base_url=args.base_url,
        limit=args.limit,
        prefix=args.prefix,
        context=args.context,
        category=args.category,
        want_wiki=not args.no_wiki,
        want_sanskrit=not args.no_sanskrit,
        want_dicts=not args.no_dicts,
    )
    if args.json:
        payload: Dict[str, Any] = {
            "query": args.term,
            "web_url": f"{args.base_url}/?q={urllib.parse.quote(args.term)}",
            "wiki": res["wiki"],
            "sanskrit": res["sanskrit"],
        }
        if res["dicts"]:
            groups, shell_count = group_and_rank_items(
                res["dicts"].get("items") or [],
                dict_filter=args.dict,
                lang_filter=args.filter_lang,
                include_stubs=args.include_stubs,
                base_url=args.base_url,
            )
            payload["dicts"] = {
                "categories": res["dicts"].get("categories") or [],
                "coverage": res["dicts"].get("coverage"),
                "character_data": res["dicts"].get("character_data"),
                "shell_only_omitted_count": 0 if args.include_stubs else shell_count,
                "groups": groups[:args.top] if args.top > 0 else groups,
            }
        if res["errors"]:
            payload["errors"] = res["errors"]
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    parts = [f"## FoDict 综合查词：{args.term}", f"网页直达：{args.base_url}/?q={urllib.parse.quote(args.term)}"]
    if not args.no_wiki and res["wiki"] and res["wiki"].get("found"):
        parts.append(
            render_wiki(
                res["wiki"],
                lang=args.lang,
                sense=args.sense,
                show_sources=args.sources,
                compact=not args.full_wiki,
            )
        )
    if not args.no_sanskrit and res["sanskrit"] and res["sanskrit"].get("found"):
        parts.append(render_sanskrit(res["sanskrit"], limit=6))
    if not args.no_dicts and res["dicts"]:
        char_block = render_character_data(res["dicts"].get("character_data"))
        if char_block:
            parts.append(char_block)
        parts.append(
            render_dicts(
                res["dicts"],
                dict_filter=args.dict,
                lang_filter=args.filter_lang,
                top=args.top,
                max_chars=args.max_chars,
                show_scans=args.scans,
                include_stubs=args.include_stubs,
                base_url=args.base_url,
            )
        )
    if res["errors"]:
        parts.append("### 部分模块请求异常\n" + "\n".join(f"- {k}: {v}" for k, v in res["errors"].items()))
    print("\n\n".join(parts))
    return 0


def cmd_batch(args: argparse.Namespace) -> int:
    terms: List[str] = list(args.terms or [])
    if args.file:
        with open(args.file, "r", encoding="utf-8") as f:
            for line in f:
                t = line.strip()
                if t and not t.startswith("#"):
                    terms.append(t)
    # Dedup preserving order
    seen = set()
    uniq_terms = []
    for t in terms:
        if t not in seen:
            seen.add(t)
            uniq_terms.append(t)
    if not uniq_terms:
        raise RuntimeError("请提供至少一个待查词条，或通过 `--file` 指定词表文件。")

    def fetch_one(term: str) -> Dict[str, Any]:
        r = _one_lookup(
            term,
            base_url=args.base_url,
            limit=2,
            prefix=False,
            context=None,
            want_wiki=True,
            want_sanskrit=False,
            want_dicts=True,
        )
        wiki_entry = (r["wiki"] or {}).get("entry") if (r["wiki"] or {}).get("found") else None
        dict_res = r["dicts"] or {}
        groups, _ = group_and_rank_items(dict_res.get("items") or [], base_url=args.base_url)
        top_dicts = [g["source_dict"] for g in groups[:5]]
        summary = ""
        sanskrit_pali: List[str] = []
        if wiki_entry:
            view = resolve_wiki_view(wiki_entry, args.lang)
            summary = view.get("leadSummary") or ""
            sanskrit_pali = wiki_entry.get("sanskritPali") or []
        elif groups and groups[0]["items"]:
            summary = truncate(groups[0]["items"][0].get("text") or "", 180)
        return {
            "term": term,
            "wiki_found": bool(wiki_entry),
            "canonical_term": wiki_entry.get("canonicalTerm") if wiki_entry else term,
            "sanskrit_pali": sanskrit_pali,
            "hit_dictionaries": (dict_res.get("coverage") or {}).get("hit_dictionary_count", 0),
            "top_dictionaries": top_dicts,
            "summary": summary,
            "web_url": f"{args.base_url}/?q={urllib.parse.quote(term)}",
        }

    # Gentle concurrency (max 4) to respect public API
    workers = max(1, min(4, args.workers))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(fetch_one, uniq_terms))

    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
        return 0

    for idx, row in enumerate(results, 1):
        sp = f"（{' / '.join(row['sanskrit_pali'])}）" if row["sanskrit_pali"] else ""
        wiki_tag = "百科✓" if row["wiki_found"] else "百科-"
        print(f"{idx}. **{row['term']}**{sp} [{wiki_tag}｜命中 {row['hit_dictionaries']} 部]")
        if row["summary"]:
            print(f"   {row['summary']}")
        if row["top_dictionaries"]:
            print(f"   主要来源：{'、'.join(row['top_dictionaries'])}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="fodict.py",
        description="FoDict (https://dict.fo) 公开只读接口命令行工具：AI 四语佛学百科 + 292 部权威辞典 + 梵汉英词根 + 48kHz 梵音发音。",
    )
    p.add_argument("--base-url", default=DEFAULT_BASE_URL, help=f"API 根地址（默认：{DEFAULT_BASE_URL}）")
    sub = p.add_subparsers(dest="command", required=True)

    # lookup
    p_l = sub.add_parser("lookup", help="综合查词（并行获取百科精解 + 梵文词根 + 单字资料 + 多辞典释义）")
    p_l.add_argument("term", help="查询词条（支持简繁汉字、梵/巴/藏文、Wylie 转写、英文、日文）")
    p_l.add_argument("--lang", default="zh-Hans", choices=["zh-Hans", "zh-Hant", "en", "ja"], help="百科输出语言")
    p_l.add_argument("--sense", default="all", help="多义项编号（如 1、2）或 all")
    p_l.add_argument("--full-wiki", action="store_true", help="展开百科全部章节与学界分歧（默认显示导读摘要）")
    p_l.add_argument("--sources", action="store_true", help="展示百科 [n] 来源辞典摘录")
    p_l.add_argument("--limit", type=int, default=3, help="每部辞典最多返回条数（1-100，默认 3）")
    p_l.add_argument("--top", type=int, default=8, help="最多展示多少部辞典（0 表示全部，默认 8）")
    p_l.add_argument("--max-chars", type=int, default=600, help="单条释义最大字数（0 表示不截断，默认 600）")
    p_l.add_argument("--prefix", action="store_true", help="启用词头前缀浏览")
    p_l.add_argument("--context", help="附带上下文语境句子")
    p_l.add_argument("--category", help="按官网 5 大读者分类筛选（buddhist / hanzi / sanskrit_pali / tibetan / foreign，支持逗号多选）")
    p_l.add_argument("--dict", help="按辞典名称子串筛选（如 佛光 / 广韵 / 藏 / Monier）")
    p_l.add_argument("--filter-lang", help="按辞典语种筛选（zh / en / ja / sa / pi / bo / de / ko）")
    p_l.add_argument("--scans", action="store_true", help="显示权威扫描原图公网直链")
    p_l.add_argument("--include-stubs", action="store_true", help="包含仅含页码/无正文的索引条目")
    p_l.add_argument("--no-wiki", action="store_true", help="跳过 AI 百科模块")
    p_l.add_argument("--no-sanskrit", action="store_true", help="跳过梵文词根模块")
    p_l.add_argument("--no-dicts", action="store_true", help="跳过多辞典模块")
    p_l.add_argument("--json", action="store_true", help="输出脱敏 JSON")
    p_l.set_defaults(func=cmd_lookup)

    # wiki
    p_w = sub.add_parser("wiki", help="查询 AI 四语佛学百科精解（含多义项、学界分歧与原典溯源）")
    p_w.add_argument("term", help="佛教概念或别名（如 般若 / 观自在 / 涅槃）")
    p_w.add_argument("--lang", default="zh-Hans", choices=["zh-Hans", "zh-Hant", "en", "ja", "all"], help="输出语言（all 输出全部四语）")
    p_w.add_argument("--sense", default="all", help="多义项编号或 all")
    p_w.add_argument("--sources", action="store_true", help="附带完整 [n] 来源辞典摘录")
    p_w.add_argument("--json", action="store_true", help="输出原始 JSON")
    p_w.set_defaults(func=cmd_wiki)

    # dicts
    p_d = sub.add_parser("dicts", help="专注多辞典检索与逐辞典考据（292 部 / 976 万+ 词条）")
    p_d.add_argument("term", help="查询词条")
    p_d.add_argument("--limit", type=int, default=3, help="每部辞典最多返回条数（1-100，默认 3）")
    p_d.add_argument("--top", type=int, default=10, help="最多展示多少部辞典（0 表示全部，默认 10）")
    p_d.add_argument("--max-chars", type=int, default=1000, help="单条释义最大字数（0 表示不截断，默认 1000）")
    p_d.add_argument("--prefix", action="store_true", help="启用词头前缀浏览")
    p_d.add_argument("--context", help="附带上下文语境")
    p_d.add_argument("--category", help="按官网 5 大读者分类筛选（buddhist / hanzi / sanskrit_pali / tibetan / foreign，支持逗号多选）")
    p_d.add_argument("--dict", help="按辞典名称子串筛选")
    p_d.add_argument("--filter-lang", help="按辞典语种筛选（zh / en / ja / sa / pi / bo / de / ko）")
    p_d.add_argument("--scans", action="store_true", help="显示扫描原图公网链接")
    p_d.add_argument("--include-stubs", action="store_true", help="包含仅含页码/无正文的索引条目")
    p_d.add_argument("--follow-links", action="store_true", help="自动追踪 @@@LINK= 跳转词条")
    p_d.add_argument("--json", action="store_true", help="输出脱敏 JSON")
    p_d.set_defaults(func=cmd_dicts)

    # sanskrit
    p_s = sub.add_parser("sanskrit", help="查询 43,000+ 梵汉英词根/词形词典（支持 IAST、去变音与中文反查）")
    p_s.add_argument("query", help="梵文 IAST（如 prajñā）、无变音拼写（prajna）或中文词（般若）")
    p_s.add_argument("--core-only", action="store_true", help="仅显示核心词根/核心词条")
    p_s.add_argument("--limit", type=int, default=10, help="最多返回条数（默认 10，0 表示全部）")
    p_s.add_argument("--json", action="store_true", help="输出 JSON")
    p_s.set_defaults(func=cmd_sanskrit)

    # tts
    p_t = sub.add_parser("tts", help="合成 48kHz 梵音发音 WAV 音频（最长 120 字符）")
    p_t.add_argument("text", help="梵文文本（如 prajñā / gate gate pāragate）")
    p_t.add_argument("-o", "--out", required=True, help="输出 WAV 文件路径")
    p_t.add_argument("--voice", default="male", choices=["male", "female"], help="发音人声（male / female）")
    p_t.add_argument("--json", action="store_true", help="输出 JSON 元数据")
    p_t.set_defaults(func=cmd_tts)

    # char
    p_c = sub.add_parser("char", help="查询单字注音、部首、笔画、异体与古音辅助资料")
    p_c.add_argument("char", help="单个汉字（如 一 / 佛 / 禅）")
    p_c.add_argument("--offset", type=int, default=0, help="分页偏移（默认 0）")
    p_c.add_argument("--all", action="store_true", help="自动翻页拉取全部资料")
    p_c.add_argument("--json", action="store_true", help="输出 JSON")
    p_c.set_defaults(func=cmd_char)

    # suggest
    p_sg = sub.add_parser("suggest", help="实时词头联想补全（最多 8 条）")
    p_sg.add_argument("query", help="词头前缀（如 阿弥 / 般若）")
    p_sg.add_argument("--json", action="store_true", help="输出 JSON")
    p_sg.set_defaults(func=cmd_suggest)

    # batch
    p_b = sub.add_parser("batch", help="批量并发查词（适合学术术语表与译稿核校）")
    p_b.add_argument("terms", nargs="*", help="多个待查词条")
    p_b.add_argument("-f", "--file", help="每行一个词条的文本文件")
    p_b.add_argument("--lang", default="zh-Hans", choices=["zh-Hans", "zh-Hant", "en", "ja"], help="摘要语言")
    p_b.add_argument("--workers", type=int, default=3, help="并发数（1-4，默认 3）")
    p_b.add_argument("--json", action="store_true", help="输出 JSON")
    p_b.set_defaults(func=cmd_batch)

    # health
    p_h = sub.add_parser("health", help="检查 dict.fo 实时健康状态与词典规模")
    p_h.add_argument("--json", action="store_true", help="输出 JSON")
    p_h.set_defaults(func=cmd_health)

    return p


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except Exception as e:
        print(f"[fodict error] {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
