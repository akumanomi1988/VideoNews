"""Apply explicit editorial pronunciations before saving a spoken script."""
import re


def prepare_spoken_text(text, pronunciations):
    if not pronunciations:
        return text
    if not isinstance(pronunciations, dict) or any(
        not isinstance(surface, str) or not surface.strip() or not isinstance(spoken, str)
        or not spoken.strip() or re.search(r'[\d%€]', spoken)
        for surface, spoken in pronunciations.items()
    ):
        raise ValueError('Pronunciations require exact source text and fully spoken replacements')
    forms = sorted(pronunciations, key=len, reverse=True)
    pattern = re.compile(r'(?<!\w)(?:' + '|'.join(re.escape(form) for form in forms) + r')(?!\w)')
    return pattern.sub(lambda match: pronunciations[match.group()], text)
