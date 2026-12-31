"""Read the flat scalar/list property dialect documented in METADATA-SCHEMA."""
import json
import re
import unicodedata

LINK = re.compile(r"\[\[([^\]\n]+)\]\]")
TIERS = {"established lore": "established", "myths": "claim", "disputed dates": "claim",
         "planned developments": "planned", "brainstorming": "brainstorming",
         "unresolved questions": "unresolved"}


def norm(text):
    return " ".join(unicodedata.normalize("NFKC", str(text)).casefold().split())


def target(text):
    return text.split("|", 1)[0].split("#", 1)[0].removesuffix(".md").strip()


def plain(text):
    text = LINK.sub(lambda m: m[1].split("|", 1)[-1], str(text))
    return text.replace("**", "").strip()


def scalar(value):
    value = value.strip()
    if not value or value.startswith("#"):
        return None
    if value.startswith('"'):
        obj, end = json.JSONDecoder().raw_decode(value)
        if value[end:].strip() and not value[end:].strip().startswith("#"):
            raise ValueError("invalid quoted scalar")
        return obj
    if value.startswith("'"):
        match = re.fullmatch(r"'((?:''|[^'])*)'(?:\s+#.*)?", value)
        if not match:
            raise ValueError("invalid quoted scalar")
        return match[1].replace("''", "'")
    value = re.split(r"\s+#", value, maxsplit=1)[0]
    if value.startswith("["):
        values = json.loads(value)
        if not isinstance(values, list) or any(not isinstance(x, (str, int, float)) for x in values):
            raise ValueError("expected flat list")
        return values
    if value[0] in "!&*{|>@\x60" or ": " in value:
        raise ValueError("unsupported YAML syntax")
    if re.fullmatch(r"-?\d+(?:\.\d+)?", value):
        return float(value) if "." in value else int(value)
    return value


def frontmatter(lines):
    if not lines or lines[0].strip() != "---":
        return {}, {}, 0
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
    if end is None:
        raise ValueError("unclosed YAML frontmatter")
    data, positions, key = {}, {}, None
    for i, line in enumerate(lines[1:end], 2):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if re.match(r"^\s*-\s+", line):
            if key is None or (data[key] is not None and not isinstance(data[key], list)):
                raise ValueError(f"unexpected list at line {i}")
            if data[key] is None:
                data[key] = []
            item = scalar(line.lstrip()[2:])
            if isinstance(item, list):
                raise ValueError("nested YAML list")
            data[key].append(item)
            continue
        match = re.fullmatch(r"([a-z][a-z0-9_]*):(?:\s+(.*))?", line)
        if not match or match[1] in data:
            raise ValueError(f"invalid or duplicate property at line {i}")
        key = match[1]
        positions[key] = i
        data[key] = scalar(match[2] or "")
    return data, positions, end + 1


def parse(raw):
    text = raw.decode("utf-8-sig")
    text = re.sub(r"<!--.*?(?:-->|\Z)", lambda m: "\n" * m[0].count("\n"), text, flags=re.S)
    lines = text.splitlines()
    data, positions, start = frontmatter(lines)
    tier, heading, header, fence = "intro" if start else "unclassified", "", [], None
    rows = []
    for i, line in enumerate(lines[start:], start + 1):
        line = line.strip()
        if line.startswith(("\x60\x60\x60", "~~~")):
            marker = line[:3]
            if fence in (None, marker):
                fence = None if fence else marker
            continue
        if fence:
            continue
        if line.startswith("#"):
            heading = line.lstrip("# ").strip()
            if line.startswith(("## ", "# ")):
                tier = next((v for k, v in TIERS.items() if k in norm(heading)), "unclassified")
            header = []
            continue
        if line.startswith("> [!"):
            if not heading and start:
                heading, tier = line, "intro"
            header = []
            continue
        line = line.removeprefix(">").strip()
        if not line or line in ("---", "- None.", "![[]]") or re.fullmatch(r"-\s*(?:\*\*[^*]+:\*\*)?", line):
            header = []
            continue
        cells = {}
        if line.startswith("|"):
            # Protect display pipes inside wikilinks while splitting table cells.
            safe = LINK.sub(lambda m: m[0].replace("|", "\x00"), line)
            parts = [x.strip().replace("\x00", "|") for x in safe.strip("|").split("|")]
            if all(re.fullmatch(r"[:\s-]*", x) for x in parts):
                continue
            if not header:
                header = [norm(x) for x in parts]
                continue
            if len(parts) == len(header):
                cells = dict(zip(header, parts))
        else:
            header = []
        rows.append((i, heading, tier, line, cells))
    return data, positions, rows

