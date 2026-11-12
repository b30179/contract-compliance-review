"""Literal law-name recognition from the current corpus, never from evaluation labels."""
from __future__ import annotations

from collections import defaultdict
import re
import unicodedata

from src.rag.citation import ARTICLE, BOOK, family_key

LAW_PRIORITY_PARAMETERS = {
    "version": "literal-law-tier-v1",
    "max_distinct_families": 1,
    "exact_text_threshold": 0.999,
    "exact_text_tier": 2,
    "same_law_tier": 1,
    "other_tier": 0,
    "within_tier": "unchanged B score, then record_id",
    "article_number_bonus": 0,
    "score_shard_rows": 20000,
    "ambiguous_or_multiple": "fall back to unchanged B",
}


class LiteralLawNames:
    """Resolve explicit book titles and name+article adjacency against corpus titles.

    The only short form is mechanically derived from the standard court title
    '最高人民法院关于适用…若干问题的解释'. No legal succession, label aliases,
    topic inference, article-number matching or training examples are consulted.
    """

    def __init__(self, titles):
        self.names = defaultdict(set)
        for title in titles:
            key = family_key(title)
            self.names[key].add(key)
            match = re.fullmatch(r"最高人民法院关于适用(.+?)若干问题的解释(\([一二三四五六七八九十0-9]+\))?", key)
            if match:
                short = family_key(match[1]) + "解释" + (match[2] or "")
                self.names[short].add(key)
        self.adjacent = re.compile(
            "(?:" + "|".join(re.escape(name) for name in sorted(self.names, key=lambda x: (-len(x), x)))
            + ")(?=" + ARTICLE.pattern + ")"
        ) if self.names else None

    def extract(self, query):
        normalized = re.sub(r"\s", "", unicodedata.normalize("NFKC", query))
        matches, families, ambiguous, spans = [], set(), False, []
        for match in re.finditer(BOOK, normalized):
            surface = match["title"]
            resolved = self.names.get(family_key(surface), set())
            spans.append(match.span())
            if len(resolved) > 1:
                ambiguous = True
            if resolved:
                families.update(resolved)
                matches.append({"surface": surface, "pattern": "book_title", "families": sorted(resolved)})
        if self.adjacent:
            for match in self.adjacent.finditer(normalized):
                # An inner law name in an outer judicial title is not a second citation.
                if any(start <= match.start() < end for start, end in spans):
                    continue
                resolved = self.names[match[0]]
                ambiguous |= len(resolved) > 1
                families.update(resolved)
                matches.append({"surface": match[0], "pattern": "name_adjacent_article", "families": sorted(resolved)})
        selected = next(iter(families)) if len(families) == 1 and not ambiguous else None
        return {"selected_family": selected, "families": sorted(families), "matches": matches,
                "fallback": "ambiguous" if ambiguous else "multiple" if len(families) > 1 else "no_known_literal" if not families else None}
