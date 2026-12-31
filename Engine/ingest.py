import json
import re
from pathlib import PurePosixPath

from .parser import LINK, norm, parse, plain, target

STATUS = {"confirmed", "planned", "unreviewed", "deprecated", "non_canon"}
EDGES = {"affiliations": "member_of", "abilities": "uses_power", "power_system": "belongs_to_system",
         "parent_location": "located_in", "current_owner": "held_by", "current_leader": "led_by",
         "headquarters": "headquarters_in", "controlling_faction": "controlled_by"}


def ref(value):
    match = LINK.fullmatch(str(value or ""))
    return target(match[1]) if match else str(value or "")


def values(value):
    return value if isinstance(value, list) else [value]


def ingest(db, note, path, raw):
    data, lines, rows = parse(raw)
    kind = data.get("entity_type")
    structured = data.get("schema_version") == 2
    if structured:
        eid = data.get("entity_id")
        required = ( "entity_type", "canon_status", "production_status", "continuity")
        if not isinstance(eid, str) or not eid.strip() or any(not isinstance(data.get(k), str) or not data[k].strip() for k in required):
            raise ValueError("missing or invalid identity/status")
        if data["canon_status"] not in STATUS or not isinstance(data.get("aliases", []), list):
            raise ValueError("invalid status or aliases")
        stem = PurePosixPath(path).stem
        name = data.get("name") or stem
        db.execute("INSERT INTO entities VALUES(?,?,?,?,?,?,?)",
                   (note, eid, name, kind, data["canon_status"], data["continuity"], data["production_status"]))
        names = [(name, "name"), (stem, "file"), (str(PurePosixPath(path).with_suffix("")), "path"),
                 (eid, "id")] + [(x, "alias") for x in data.get("aliases", [])]
        db.executemany("INSERT INTO aliases VALUES(?,?,?,?)", [(note, norm(n), n, role) for n, role in names if n])
    def source(line, heading, tier, body):
        sid = db.execute("INSERT INTO sources(note,line,heading,tier,excerpt) VALUES(?,?,?,?,?)",
                         (note, line, heading, tier, body)).lastrowid
        db.executemany("INSERT INTO mentions VALUES(?,?)", [(norm(target(m)), sid) for m in LINK.findall(body)])
        db.execute("INSERT INTO search(rowid,body) VALUES(?,?)", (sid, plain(body)))
        return sid

    for key, value in data.items():
        if not structured or value in (None, "", []):
            continue
        excerpt = f"{key}: {json.dumps(value, ensure_ascii=False)}"
        sid = source(lines[key], key, "property", excerpt)
        for v in values(value):
            db.execute("INSERT INTO properties VALUES(?,?,?,?)", (note, key, ref(v), sid))
            if key in EDGES:
                edge(db, note, EDGES[key], v, {}, sid)
            if kind == "chapter_summary" and key == "characters_present":
                db.execute("INSERT INTO appearances VALUES(?,?,?,?)", (note, ref(v), norm(ref(v)), sid))
    if structured:
        if kind == "chapter_summary":
            db.execute("INSERT INTO chapters VALUES(?,?,?,?,?,?,?)", (note, *(data.get(k) for k in
                       ("series", "season_volume", "chapter_number", "reading_order", "chronology_order", "timeline_marker"))))
        elif kind == "character_state":
            db.execute("INSERT INTO states VALUES(?,?,?,?)", (note, norm(ref(data.get("character"))),
                       norm(ref(data.get("as_of_chapter"))), data.get("chronology_order")))
        elif kind == "historical_event":
            db.execute("INSERT INTO events VALUES(?,?,?,?)", (note, data.get("timeline_start"), data.get("timeline_end"), data.get("chronology_order")))
    for line, heading, tier, body, cells in rows:
        sid = source(line, heading, tier if structured else "legacy", body)
        db.execute("INSERT INTO sections VALUES(?,?,?)", (sid, heading, body))
        if not structured or tier != "established":
            continue
        if "relationship type" in cells and cells.get("target"):
            edge(db, note, cells["relationship type"], cells["target"], cells, sid)
        for column, predicate in (("leader", "led_by"), ("owner / holder", "held_by"), ("organization / group", "member_of")):
            if cells.get(column):
                edge(db, note, predicate, cells[column], cells, sid)
        if cells.get("action") and cells.get("item"):
            db.execute("INSERT INTO records VALUES(?,?,?,?,?)", (note, "transfer", norm(ref(cells["item"])), json.dumps(cells), sid))
        # Deliberately narrow affirmative construction. Exclude attributed speech,
        # quoted snippets and hypothetical clauses; return passages for other forms.
        if kind == "chapter_summary" and data["production_status"] in {"published","finalized"}:
            for m in re.finditer(r"(?:^|[.!?]\s+|This chapter states )\[\[([^\]]+)\]\] was forged in \**(Year \d+)\b", body):
                db.execute("INSERT INTO records VALUES(?,?,?,?,?)", (note, "created_date", norm(target(m[1])), m[2], sid))



def edge(db, note, predicate, value, cells, sid):
    dest = ref(value)
    db.execute("INSERT INTO relationships VALUES(?,?,?,?,?,?,?,?,?,?,?)",
               (note, norm(predicate), dest, norm(dest), cells.get("direction", "outgoing"), cells.get("status", ""),
                ref(cells.get("valid from")), ref(cells.get("valid to")), ref(cells.get("source chapter")),
                cells.get("notes", ""), sid))

