import re
from html import unescape


MARKDOWN_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
HORIZONTAL_SPACE = re.compile(r"[ \t]+")
PAGE_FOOTER = re.compile(r"(?:\A|\n\n)[ \t]*(\d+)[ \t]*\Z")
CONTENTS_HEADINGS = {"оглавление", "содержание", "contents", "table of contents"}
CONTENTS_PAGE_REFERENCE = re.compile(
    r"[ \t]*(?:(?:\.[ \t]*){5,}|(?:…[ \t]*){2,})\d{1,4}(?=\*\*(?:[ \t]|$)|[ \t]*$)"
)
SPACED_PAGE_REFERENCE = re.compile(r"[ \t]*\.(?:[ \t]+\.)+[ \t]*\d{1,4}(?=(?:\*{1,2})?[ \t]*$)")
EMPTY_BOLD = re.compile(r"(?<!\*)\*\*\s*\*\*(?!\*)")
MISREAD_BULLET = re.compile(r"(?m)^```\n[ \t]+[oо○]\n```\n\n(?=[^\W\d]|[*_])")
TABLE_DIVIDER = re.compile(r"\|[ :|-]+\|")
BOLD = re.compile(r"\*\*(?=\S)(.+?)(?<=\S)\*\*")
NUMBERED_HEADING = re.compile(r"^\d+(?:\.\d+)+\.?[ \t]+|^\d+\.[ \t]+")
HEADING = re.compile(r"^ {0,3}#{1,6}[ \t]+")
INLINE_CODE = re.compile(r"(?<!`)(`+)(?!`).+?(?<!`)\1(?!`)")
UNDERSCORE_EMPHASIS = re.compile(
    r"(?<![\w\\])(?P<marker>__?)(?=[^_\s])(?P<text>.+?)(?<![_\s\\])(?P=marker)(?!\w)"
)
MARKDOWN_LINK = re.compile(
    r"!?\[((?:[^\[\]\\]|\\.|\[[^\[\]]*\])*)\]\([ \t]*"
    r"""(?:<[^<>]*>|(?:[^\s()\\]|\\.|\([^()]*\))*)(?:[ \t]+(?:"[^"]*"|'[^']*'))?[ \t]*\)"""
)
WEB_ADDRESS = re.compile(r"""(?<![a-z0-9])(?:https?://|www\.|mailto:)[^\s<>|"«»\[\]`]+""", re.IGNORECASE)
HTML_TAG = re.compile(
    r"""<!--.*?-->|<(?P<closing>/)?(?P<tag>[a-z][\w-]*)(?=[\s/>])(?:[^<>"']|"[^"]*"|'[^']*')*>""",
    re.IGNORECASE,
)
HTML_BLOCK_TAGS = frozenset(
    "br hr p div h1 h2 h3 h4 h5 h6 ul ol li dl dt dd table thead tbody tfoot tr th td blockquote".split()
)
HTML_INLINE_TAGS = frozenset("a b strong i em u s del ins span font small big mark code kbd samp img".split())
HTML_ENTITY = re.compile(r"&(?:#[0-9]+|#x[0-9a-f]+|[a-z][a-z0-9]+);", re.IGNORECASE)
LINK_WRAPPERS = {"(": ")", "[": "]", "<": ">", "«": "»"}


def _replace_html_tag(match: re.Match[str]) -> str:
    if match["tag"] is None:
        return ""
    tag = match["tag"].lower()
    if tag in HTML_BLOCK_TAGS:
        return " "
    if tag in HTML_INLINE_TAGS:
        return ""
    if tag in {"sup", "sub"}:
        return "" if match["closing"] else ("^" if tag == "sup" else "_")
    return match[0]


def _strip_web_addresses(text: str) -> str:
    parts = []
    offset = 0
    for match in WEB_ADDRESS.finditer(text):
        address = match[0].rstrip(".,;:!?*_'")
        while address.endswith(")") and address.count(")") > address.count("("):
            address = address[:-1]

        prefix = text[offset:match.start()]
        offset = match.start() + len(address)
        if LINK_WRAPPERS.get(prefix[-1:]) == text[offset:offset + 1]:
            prefix = prefix[:-1]
            offset += 1
        parts.append(prefix)
    parts.append(text[offset:])
    return "".join(parts)


def _clean_links_and_html(text: str) -> str:
    cleaned = MARKDOWN_LINK.sub(r"\1", text)
    cleaned = HTML_TAG.sub(_replace_html_tag, cleaned)
    cleaned = HTML_ENTITY.sub(lambda match: unescape(match[0]), cleaned).replace("\xa0", " ")
    cleaned = _strip_web_addresses(cleaned)
    if cleaned != text:
        cleaned = re.sub(r"(?<=\S)[ \t]+(?=[.,;:!?])", "", cleaned)
        cleaned = HORIZONTAL_SPACE.sub(" ", cleaned)
    return cleaned


def _clean_inline_markup(line: str) -> str:
    if not any(marker in line for marker in ("<", "&", "](", ":", ".", "\xa0")):
        return line

    parts = []
    offset = 0
    for code in INLINE_CODE.finditer(line):
        parts.append(_clean_links_and_html(line[offset:code.start()]))
        parts.append(code[0])
        offset = code.end()
    parts.append(_clean_links_and_html(line[offset:]))
    cleaned = "".join(parts)
    if cleaned == line:
        return line
    if not cleaned.strip() or not cleaned.strip(" \t.,;:!?…*_()[]<>«»"):
        return ""

    indent = line[:len(line) - len(line.lstrip(" \t"))]
    trailing = line[len(line.rstrip(" \t")):]
    return indent + cleaned.strip() + trailing


def _fence_after(line: str, fence: str) -> str:
    if match := MARKDOWN_FENCE.match(line):
        marker, rest = match.groups()
        if not fence and (marker.startswith("~") or "`" not in rest):
            return marker
        if fence and marker.startswith(fence) and not rest.strip():
            return ""
    return fence


def clean_page_text(text: str, *, from_ocr: bool) -> str:
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    cleaned_lines = []
    fence = ""
    pending_blank = False
    for line in lines:
        next_fence = "" if from_ocr else _fence_after(line, fence)
        if not fence and not next_fence:
            line = _clean_inline_markup(line)
        if not fence and not line.strip():
            pending_blank = bool(cleaned_lines)
            continue

        if pending_blank:
            cleaned_lines.append("")
            pending_blank = False

        if from_ocr:
            line = HORIZONTAL_SPACE.sub(" ", line.strip())
        fence = next_fence
        cleaned_lines.append(line)

    return "\n".join(cleaned_lines)


def _clean_extracted_line(line: str, *, contents: bool = False) -> str:
    if line.startswith(("\t", "    ")) and not line.lstrip().startswith(("- ", "+ ", "* ")):
        return line

    def clean_fragment(fragment: str) -> str:
        fragment = UNDERSCORE_EMPHASIS.sub(r"\g<text>", fragment)
        without_reference = CONTENTS_PAGE_REFERENCE.sub("", fragment)
        if contents:
            without_reference = SPACED_PAGE_REFERENCE.sub("", without_reference)
        if without_reference != fragment:
            return EMPTY_BOLD.sub("", without_reference).rstrip()
        return fragment

    if not any(marker in line for marker in ("_", "..", ". ", ".\t", "…")):
        return line
    parts = []
    offset = 0
    for code in INLINE_CODE.finditer(line):
        parts.append(clean_fragment(line[offset:code.start()]))
        parts.append(code[0])
        offset = code.end()
    parts.append(clean_fragment(line[offset:]))
    cleaned = "".join(parts)
    if HEADING.match(cleaned) and not HEADING.match(line):
        # A literal # inside italic text must not become an ATX heading.
        start = cleaned.index("#")
        return cleaned[:start] + "\\" + cleaned[start:]
    return cleaned


def _continues_prose(previous: str, line: str, *, across_blank: bool = True) -> bool:
    if (
        not previous or not line
        or previous.lstrip().startswith(("|", "#", ">"))
        or previous.startswith(("\t", "    "))
        or previous.endswith(("  ", "\\"))
    ):
        return False

    plain_line = BOLD.sub(r"\1", line)
    plain_previous = BOLD.sub(r"\1", previous).strip()
    bold_previous = not BOLD.sub("", previous).strip()
    bold_line = not BOLD.sub("", line).strip()
    numbered_heading = bool(NUMBERED_HEADING.match(plain_previous))
    wrapped_heading = numbered_heading and bold_previous and bold_line and (
        plain_previous.count("(") > plain_previous.count(")")
    )
    return (
        (not bold_previous or bold_line)
        and (not across_blank or numbered_heading or len(plain_previous) >= 65)
        and (plain_line[:1].islower() or (wrapped_heading and plain_line[:1].isalpha()))
        and not plain_previous.rstrip(' \t"»’”)]*_').endswith((".", "?", "!", "…", ":", ";", "-", "|"))
    )


def _reflow_page(text: str, *, contents: bool = False) -> str:
    bullet_count = len(MISREAD_BULLET.findall(text))
    if bullet_count >= 2:
        fence_lines = sum(bool(MARKDOWN_FENCE.match(line)) for line in text.split("\n"))
        if fence_lines == bullet_count * 2:
            text = MISREAD_BULLET.sub("- ", text)

    lines = []
    previous = ""
    previous_italic = False
    fence = ""
    for line in text.split("\n"):
        next_fence = _fence_after(line, fence)
        if fence or next_fence:
            lines.append(line)
            previous = ""
            previous_italic = False
        else:
            cleaned = _clean_extracted_line(line, contents=contents)
            if line and not cleaned:
                continue
            italic = cleaned != line and bool(UNDERSCORE_EMPHASIS.match(line.lstrip()))
            if previous and _continues_prose(
                previous, cleaned, across_blank=not lines[-1] and not (previous_italic and italic)
            ):
                if not lines[-1]:
                    lines.pop()
                lines[-1] = f"{lines[-1].rstrip()} {cleaned}"
            elif cleaned:
                lines.append(cleaned)
            elif lines and lines[-1]:
                lines.append("")
            if cleaned:
                previous = lines[-1]
                previous_italic = italic
        fence = next_fence
    if not fence and lines and not lines[-1]:
        lines.pop()
    return "\n".join(lines)


def _contents_pages(pages: dict[int, str]) -> set[int]:
    contents = set()
    for number, text in sorted(pages.items()):
        lines = [UNDERSCORE_EMPHASIS.sub(r"\g<text>", line) for line in text.split("\n")]
        heading = any(line.strip(" #*:").casefold() in CONTENTS_HEADINGS for line in lines[:8])
        references = sum(
            bool(CONTENTS_PAGE_REFERENCE.search(line) or SPACED_PAGE_REFERENCE.search(line))
            for line in lines
        )
        if references >= 2 and (heading or number - 1 in contents):
            contents.add(number)
    return contents


def normalize_pages(
    pages: dict[int, str], *, ocr_pages: set[int], include_contents: bool = True
) -> dict[int, str]:
    """Normalize extracted Markdown while retaining the original page boundaries."""
    cleaned = {
        number: clean_page_text(text, from_ocr=number in ocr_pages)
        for number, text in sorted(pages.items())
    }
    footers = {}
    for number, text in cleaned.items():
        if (footer := PAGE_FOOTER.search(text)) and footer[1] == str(number):
            footers[number] = footer.start()
    if len(footers) >= 2 and len(footers) * 2 >= len(cleaned):
        for number, offset in footers.items():
            cleaned[number] = cleaned[number][:offset]

    contents = _contents_pages(cleaned)
    for number, text in cleaned.items():
        is_contents = number in contents
        cleaned[number] = "" if is_contents and not include_contents else _reflow_page(text, contents=is_contents)
    return cleaned


def normalize_extracted_markdown(markdown: str) -> str:
    """Apply the page cleanup to Markdown already extracted from a PDF."""
    return _reflow_page(clean_page_text(markdown, from_ocr=False))


def join_pages(pages: dict[int, str]) -> str:
    """Join normalized pages without emitting pagination markers."""
    parts = []
    previous = ""
    for number, text in sorted(pages.items()):
        if not text:
            previous = ""
            continue
        if parts:
            continues = number - 1 in pages and _continues_prose(previous, text.split("\n", 1)[0])
            parts.append(" " if continues else "\n\n")
        parts.append(text)
        previous = text.rsplit("\n", 1)[-1]
    return "".join(parts)


def to_embedding_text(markdown: str) -> str:
    """Render normalized Markdown with lightweight formatting for an embedding input."""
    lines = []
    fence = ""
    for line in markdown.split("\n"):
        next_fence = _fence_after(line, fence)
        if fence != next_fence:
            fence = next_fence
            continue
        if fence:
            lines.append(line)
            continue

        line = _clean_extracted_line(_clean_inline_markup(line))
        stripped = line.strip()
        if stripped.startswith("|") and stripped.endswith("|"):
            if not TABLE_DIVIDER.fullmatch(stripped):
                lines.append(BOLD.sub(r"\1", stripped))
        else:
            lines.append(BOLD.sub(r"\1", HEADING.sub("", line)))
    return "\n".join(lines)
