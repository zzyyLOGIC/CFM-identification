"""Source-only wording for descriptive fields of a new, unaudited claim.

An exact excerpt proves attribution only. The independent source audit must
still check what the excerpt means and whether the scope is complete.
"""
from dataclasses import dataclass
import re


@dataclass(frozen=True)
class Excerpt:
    name: str
    multiple: bool = False


class UncitedExcerpt(ValueError):
    def __init__(self, paths):
        self.paths = tuple(paths)
        super().__init__('SOURCE_EXCERPT_NOT_CITED: ' + ', '.join(self.paths))


def _present(phrase, quotes):
    # A short column name must not match the middle of another identifier.
    # For scripts without word separators preserve verbatim substring checks.
    token = r'[a-zA-Z0-9_]'
    left = f'(?<!{token})' if re.match(token, phrase[0]) else ''
    right = f'(?!{token})' if re.match(token, phrase[-1]) else ''
    pattern = re.compile(left + re.escape(phrase) + right)
    return any(pattern.search(quote) for quote in quotes)


def check(reading, rules, *, audited_prior=None):
    """Check only fields for which the reader requested literal wording.

    Resolve citations first. Never search unrelated documents, the draft,
    repair feedback or another claim. A genuinely absent value stays empty
    for the planner and the independent audit.
    """
    missing = []
    for key, fields in rules.items():
        claim = reading[key]
        quotes = [row['quote'] for row in claim['evidence']]
        prior = (audited_prior or {}).get(key)
        if prior and prior['evidence'] != claim['evidence'][:len(prior['evidence'])]:
            prior = None
        for field in fields:
            value = claim['value'][field.name]
            # Only the coding continuation supplies a revalidated prior.
            # It may carry unchanged, previously audited legacy wording.
            if prior and prior['value'][field.name] == value:
                continue
            if not value.strip():
                continue
            parts = value.splitlines() if field.multiple else [value]
            if any(not _present(part.strip(), quotes) for part in parts if part.strip()):
                missing.append(f'{key}.value.{field.name}')
    if missing:
        raise UncitedExcerpt(missing)
