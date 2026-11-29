"""Version-family filtering with current, historical and comparison intent."""

from datetime import date, datetime
import re


def _date_in_text(text):
    iso = re.search(r"\b\d{4}-\d{2}-\d{2}\b", text)
    named = re.search(r"\b(January|February|March|April|May|June|July|August|September|October|November|December)\s+(?:(\d{1,2})(?:st|nd|rd|th)?,?\s+)?(20\d{2})\b", text, re.I)
    # First mentioned date wins regardless of its notation; a later ISO
    # delivery date must not override an earlier named order-placement date.
    if iso and (named is None or iso.start() < named.start()):
        try:
            return date.fromisoformat(iso.group())
        except ValueError:
            from model import DeskError
            raise DeskError("The question contains an invalid calendar date; please clarify it.")
    if named:
        try:
            return datetime.strptime(f"{named[1]} {named[2] or '1'} {named[3]}", "%B %d %Y").date()
        except ValueError:
            from model import DeskError
            raise DeskError("The question contains an invalid calendar date; please clarify it.")
    return None


def question_date(question):
    # An explicit order date selects applicability even when the user asks
    # what applies "now". Delivery/current dates cannot replace that fact.
    order = re.search(r"\b(?:order\s+)?placed\s+(?:on\s+)?(.{0,40})", question, re.I)
    if order:
        placed = _date_in_text(order.group(1))
        if placed is not None:
            return placed
    if re.search(r"\b(current|latest|newest|now)\b", question, re.I):
        return None
    return _date_in_text(question)


def applicable_ids(question, provenance):
    comparison = (r"\b(compare|comparison|differ|difference|versus|vs)\b"
                  r"|\bboth\s+(?:(?:policy|returns?)\s+)?versions?\b"
                  r"|\bboth\s+(?:returns?\s+)?policies\b")
    # "Both boxes" is not a request to compare policy versions.
    if re.search(comparison, question, re.I):
        return set(provenance)
    at = question_date(question) or date.today()
    families = {}
    for info in provenance.values():
        effective = info["effective_date"]
        if effective and (at is None or effective <= at.isoformat()):
            families[info["family"]] = max(families.get(info["family"], ""), effective)
    return {cid for cid, info in provenance.items() if not info["effective_date"]
            or info["effective_date"] == families.get(info["family"])}
