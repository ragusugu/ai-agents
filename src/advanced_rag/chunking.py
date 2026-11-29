"""Original-text Markdown sections and intact tables with context headers."""

from dataclasses import dataclass
import hashlib
import re

from model import DeskError
from naive_rag.rag_chunker import PolicyChunk, chunk_policy

PARSER_VERSION = "markdown-sections-v1"
POLICY_FAMILIES = {"returns-2025-01.md": "returns", "returns-2025-10.md": "returns"}


@dataclass(frozen=True)
class DocumentChunk(PolicyChunk):
    provenance: dict


def metadata(source):
    title = re.search(r"(?m)^#\s+(.+)$", source.text)
    date = re.search(r"(?m)^Effective date:\s*(\d{4}-\d{2}-\d{2})\s*$", source.text)
    version = re.search(r"(?m)^Version:\s*(.+)$", source.text)
    effective = date.group(1) if date else ""
    if effective:
        from datetime import date as calendar_date
        try:
            calendar_date.fromisoformat(effective)
        except ValueError as exc:
            raise DeskError(f"Invalid effective date in {source.name}.") from exc
    return dict(title=title.group(1).strip() if title else source.name, effective_date=effective,
                version=version.group(1).strip() if version else "", family=POLICY_FAMILIES.get(source.name, source.name))


def header(meta, section):
    return (f"Document: {meta['title']}\nSection: {section}\n"
            f"Effective date: {meta['effective_date'] or 'not supplied'}\n\n")


def policy_chunks(source, tokenizer, *, strategy="structure", target_tokens=240):
    meta = metadata(source)
    if strategy == "fixed":
        return [DocumentChunk(**vars(chunk), provenance=dict(meta, section="fixed window", start=source.text.find(chunk.text),
                    end=source.text.find(chunk.text) + len(chunk.text), body=chunk.text, header="", kind="policy"))
                for chunk in chunk_policy(source, tokenizer)]
    if strategy != "structure":
        raise DeskError("Advanced chunk strategy must be structure or fixed.")
    if type(target_tokens) is not int or not 65 <= target_tokens <= 512:
        raise DeskError("Structure target must be an integer from 65 to 512 tokens; smaller targets cannot advance past the header reserve.")
    headings = list(re.finditer(r"(?m)^(#{1,6})[ \t]+(.+?)[ \t]*\r?$", source.text))
    sections, stack, left = [], [], 0
    current = "Overview"
    for match in headings:
        if source.text[left:match.start()].strip():
            sections.append((current, left, match.start()))
        level = len(match.group(1))
        stack = [(n, name) for n, name in stack if n < level]
        stack.append((level, match.group(2).strip()))
        current = " / ".join(name for n, name in stack if n > 1) or "Overview"
        left = match.end()
    if source.text[left:].strip():
        sections.append((current, left, len(source.text)))
    chunks = []

    def emit(section, start, end):
        body = source.text[start:end]
        prefix = header(meta, section)
        text = prefix + body
        if len(tokenizer.encode(text).ids) > 512:
            raise DeskError(f"Whole structure block in {source.name} exceeds the embedding budget; nothing was truncated.")
        index = len(chunks) + 1
        chunks.append(DocumentChunk(f"{source.name}#{index}", source.name, index, source.sha256,
            len(tokenizer.encode(text, add_special_tokens=False).ids), text,
            dict(meta, section=section, start=start, end=end, body=body, header=prefix, kind="policy")))

    for section, first, last in sections:
        blocks = [(first + m.start(), first + m.end()) for m in
                  re.finditer(r"\S.*?(?=\n[ \t]*\r?\n|\Z)", source.text[first:last], re.S)]
        pending = None
        for start, end in blocks:
            block = source.text[start:end]
            is_table = bool(re.search(r"(?m)^\s*\|.+\|\s*$", block))
            size = len(tokenizer.encode(header(meta, section) + block).ids)
            if size > target_tokens:
                if pending:
                    emit(section, *pending)
                    pending = None
                if is_table:
                    emit(section, start, end)  # A table is never split, even above the target.
                else:
                    offsets = tokenizer.encode(block, add_special_tokens=False).offsets
                    position = 0
                    while position < len(offsets):
                        stop = min(position + target_tokens - 64, len(offsets))
                        a = start if position == 0 else start + offsets[position][0]
                        b = end if stop == len(offsets) else start + offsets[stop][0]
                        emit(section, a, b)
                        position = stop
            elif pending and len(tokenizer.encode(header(meta, section) + source.text[pending[0]:end]).ids) <= target_tokens:
                pending = (pending[0], end)
            else:
                if pending:
                    emit(section, *pending)
                pending = (start, end)
        if pending:
            emit(section, *pending)
    return chunks
