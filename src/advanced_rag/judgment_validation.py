"""Versioned quotation validation; formatting equivalence is not semantic proof.

V2 collapses whitespace and recognizes a deliberately narrow subset of paired
Markdown prose bold. It never changes words, punctuation, case or operators.
All evidence must occur inside one original retrieved chunk. Raw strings are
retained, with original decoded-character offsets for every accepted match.
"""

import json
import re

LEGACY_VERSION = "exact-substring-v1"
VALIDATOR_VERSION = "format-aware-v2"
RULES = (
    "Case-sensitive exact matching first, then Unicode whitespace collapse; "
    "finally remove only unescaped paired **prose bold** delimiters with strict "
    "outer boundaries, at least two alphabetic words, no nested asterisks, "
    "backticks or mathematical operators. Code spans remain protected. "
    "No fuzzy matching, word deletion, punctuation rewriting or cross-chunk matching."
)


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def _bold_delimiters(text):
    # A conservative prose-only subset avoids interpreting exponentiation,
    # escaped markers, code or unmatched emphasis as disposable formatting.
    protected = [m.span() for m in re.finditer(r"(?<!`)(`+)(?!`)[\s\S]*?(?<!`)\1(?!`)", text)]
    pattern = r"(?<![\\\w*])\*\*(?=\S)([^*`\r\n]+?)(?<![\\\s])\*\*(?![\w*])"
    removed = set()
    for match in re.finditer(pattern, text):
        body = match.group(1)
        words = re.findall(r"[^\W\d_]+", body, flags=re.UNICODE)
        if len(words) < 2 or re.search(r"[+*/=<>|^~]", body):
            continue
        if any(match.start() < end and match.end() > start for start, end in protected):
            continue
        removed.update((match.start(), match.start()+1, match.end()-2, match.end()-1))
    return removed


def normalized_text(text, *, bold=False):
    """Return normalized text and a character map back to original source."""
    removed = _bold_delimiters(text) if bold else set()
    characters, spans = [], []
    for position, character in enumerate(text):
        if position in removed:
            continue
        if character.isspace():
            if characters and characters[-1] == " ":
                spans[-1] = (spans[-1][0], position+1)
            elif characters:
                characters.append(" ")
                spans.append((position, position+1))
        else:
            characters.append(character)
            spans.append((position, position+1))
    if characters and characters[-1] == " ":
        characters.pop()
        spans.pop()
    return "".join(characters), spans


def _sources(chunks):
    sources = []
    for index, item in enumerate(chunks):
        if isinstance(item, str):
            sources.append(dict(text=item, retrieved_chunk_position=index, chunk_index=None, chunk_id=None, source_file=None))
        elif isinstance(item, dict) and isinstance(item.get("text"), str):
            sources.append(dict(text=item["text"], retrieved_chunk_position=index,chunk_index=item.get("chunk_index"),
                chunk_id=item.get("chunk_id"), source_file=item.get("source_file")))
        else:
            raise ValueError("context must contain original chunk strings or text records")
    return sources


def match_evidence(evidence, sources):
    if not evidence.strip():
        return None
    for mode in ("exact", "whitespace", "whitespace_and_paired_prose_bold"):
        for source in sources:
            original = source["text"]
            if mode == "exact":
                start = original.find(evidence)
                end = start + len(evidence)
            else:
                bold = mode == "whitespace_and_paired_prose_bold"
                normalized, offsets = normalized_text(original, bold=bold)
                needle, _ = normalized_text(evidence, bold=bold)
                position = normalized.find(needle) if needle else -1
                if position < 0:
                    continue
                start, end = offsets[position][0], offsets[position+len(needle)-1][1]
            if start >= 0:
                return dict(retrieved_chunk_position=source["retrieved_chunk_position"],chunk_index=source["chunk_index"],chunk_id=source["chunk_id"],
                    source_file=source["source_file"],start=start,end=end,
                    offset_basis="original retrieved chunk decoded characters, end exclusive",
                    matching=mode,raw_evidence=evidence,source_span=original[start:end])
    return None


def assess_judgment(response, chunks, *, version=VALIDATOR_VERSION):
    """Inspect every claim; a single invalid claim rejects the whole judgment."""
    if version not in (LEGACY_VERSION, VALIDATOR_VERSION):
        raise ValueError("unknown judgment validator version")
    audit = dict(validator_version=version,decision="rejected",judgment=None,
                 evidence_matches=[],evidence_failures=[],error=None)
    try:
        value = json.loads(response, object_pairs_hook=_object)
        if not isinstance(value, dict) or set(value) != {"claims"} or not isinstance(value["claims"], list):
            raise ValueError("judge must return only a claims list")
        sources = _sources(chunks)
        for claim in value["claims"]:
            if (not isinstance(claim,dict) or set(claim) != {"text","verdict","evidence"}
                    or not isinstance(claim["text"],str) or not claim["text"].strip()
                    or not isinstance(claim["verdict"],str)
                    or claim["verdict"] not in {"supported","unsupported","contradicted"}
                    or not isinstance(claim["evidence"],str)):
                raise ValueError("invalid claim judgment")
        for index, claim in enumerate(value["claims"]):
            if claim["verdict"] != "supported":
                continue
            if version == LEGACY_VERSION:
                # Kept only to reproduce the original recorded decision rule.
                found = bool(claim["evidence"]) and claim["evidence"] in "\n".join(s["text"] for s in sources)
                match = dict(matching="legacy_exact_joined_context",raw_evidence=claim["evidence"]) if found else None
            else:
                match = match_evidence(claim["evidence"], sources)
            if match is None:
                audit["evidence_failures"].append(dict(claim_index=index,text=claim["text"],raw_evidence=claim["evidence"]))
            else:
                audit["evidence_matches"].append(dict(claim_index=index,**match))
        if audit["evidence_failures"]:
            raise ValueError("supported claim lacks a valid source quotation")
        value["faithfulness"] = (sum(c["verdict"] == "supported" for c in value["claims"])/len(value["claims"])) if value["claims"] else None
        audit.update(decision="accepted",judgment=value)
    except (ValueError,TypeError) as exc:
        audit["error"] = str(exc)
    return audit


def validate_judgment(response, chunks, *, version=VALIDATOR_VERSION):
    audit = assess_judgment(response,chunks,version=version)
    if audit["decision"] != "accepted":
        raise ValueError(audit["error"])
    return audit["judgment"]
