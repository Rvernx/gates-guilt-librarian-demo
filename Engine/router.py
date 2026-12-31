import json
import re
from threading import Lock
from collections import OrderedDict
from copy import deepcopy
from pathlib import PurePosixPath

from .index import DATABASE, connect
from .parser import norm, plain
from .retrieval import Store, title

UNKNOWN = "No eligible evidence found in the requested scope."
_cache = OrderedDict()
_lock = Lock()
RELATIONS = {"parent": ("child_of", "parent_of"), "mother": ("child_of", "parent_of"),
             "father": ("child_of", "parent_of"), "child": ("parent_of", "child_of"),
             "mentor": ("student_of", "mentor_of"), "rival": ("rival_of", "rival_of"),
             "belong": ("member_of", ""), "member": ("", "member_of")}


def answer(store, route, rows=(), status="ok", message=None):
    rows = list(rows)
    if not rows and not message:
        status, message = "unknown", UNKNOWN
    evidence = store.evidence([r[1] for r in rows])
    if route == "analysis":
        for card, sid in zip(evidence, dict.fromkeys(r[1] for r in rows)):
            card["statement"] = "; ".join(dict.fromkeys(str(r[0]) for r in rows if r[1] == sid))
    return {"status": status, "route": route, "answer": message or "; ".join(dict.fromkeys(str(x[0]) for x in rows)),
            "evidence": evidence, "used_model": False}


def ambiguous(store, entities):
    rows = [(title(e), s) for e in entities for _, s in store.fields(e, "entity_id")]
    return answer(store, "resolve", rows, "ambiguous", "Which did you mean? " + ", ".join(x[0] for x in rows))


def relations(store, entity, q, other=None, selector=None):
    pair = next((v for k,v in RELATIONS.items() if re.search(r"\b"+k+r"(?:s|ship)?\b", q)), None)
    if "faction" in q and "rival" in q:
        pair = ("rival_faction_of", "rival_faction_of")
    if "which characters belong" in q:
        pair = ("", "member_of")
    rows = []
    for edge in store.edges(entity):
        if selector and not selector(edge):
            continue
        if other:
            if edge["target_key"] not in {other["key"], norm(other["name"]),norm(title(other))}:
                continue
            value = " ".join(filter(None, (edge["predicate"], edge["status"], edge["detail"])))
        elif pair and edge["predicate"] == pair[0 if edge["direction"] != "incoming" else 1]:
            if re.search(r"\b(mother|father)\b",q) and not any(k in norm(edge["detail"]) and k in q for k in ("mother","father")):
                continue
            value = edge["target"]
        else:
            continue
        if not edge["target_id"]:
            candidates = store.names([edge["target_key"]])
            if len(candidates)>1:
                return ambiguous(store,candidates)
            return answer(store,"relationship",[(edge["target"],edge["source"])],"unresolved",
                          "Unresolved relationship target: "+edge["target"])
        if not store.names([norm(edge["target_id"])]):
            continue
        rows.append((value, edge["source"]))
    # Query inverse assertions using indexed target keys. Ambiguous links cannot
    # establish that a particular holder of a shared name participates.
    inverse = store.query("""SELECT DISTINCT r.*,e.path,e.name FROM relationships r JOIN scoped e ON e.note=r.note
        JOIN aliases a ON a.key=r.target_key WHERE a.note=? AND
        (SELECT count(DISTINCT a2.note) FROM aliases a2 JOIN scoped e2 ON e2.note=a2.note WHERE a2.key=a.key)=1""",
        (entity["note"],))
    for edge in inverse:
        if selector and not selector(edge):
            continue
        if other and edge["note"] == other["note"]:
            rows.append((" ".join(filter(None,(edge["predicate"],edge["status"],edge["detail"]))),edge["source"]))
        elif not other and pair and edge["predicate"] == pair[1 if edge["direction"] != "incoming" else 0]:
            if re.search(r"\b(mother|father)\b",q) and not any(k in norm(edge["detail"]) and k in q for k in ("mother","father")):
                continue
            rows.append((edge["name"],edge["source"]))
    return answer(store, "relationship", rows)


def route(store, question, default_volume=None):
    q = norm(question).replace("’", "'")
    volume_hit = re.search(r"\bvolume\s+(\d+)", q)
    volume = volume_hit[0] if volume_hit else None
    chapter_nums = [int(n) for n in re.findall(r"\bch(?:apter)?\.?\s*(\d+)",q)]
    marker = re.search(r"\b(?:as of|at|during)\s+((?:day|year)\s+\d+(?:,\s*[\w -]+)?)\s*[?.!]*$",q)
    if marker and not chapter_nums:
        found = store.query("""SELECT e.*,c.number FROM chapters c JOIN scoped e ON e.note=c.note
                WHERE c.marker=? COLLATE NOCASE""",(marker[1],))
        if len(found)>1:
            return ambiguous(store,found)
        if not found:
            return answer(store,"timeline_marker")
        chapter_nums = [found[0]["number"]]
    status_query = bool(re.search(r"\b(is|was)\b.+\bconfirmed canon (?:character|entity)\b", q))
    if status_query:
        store = Store(store.db, "all", store.continuity)
    groups = store.entities_in(question)
    for candidates in groups:
        if len(candidates)>1:
            return ambiguous(store, candidates)
    entities = [g[0] for g in groups]
    e = entities[0] if entities else None
    if "mention" in q or "backlink" in q:
        literal = re.search(r'["“]([^"”]+)["”]',question)
        if not e and not literal:
            return answer(store, "mentions")
        across = "across the vault" in q
        finder = Store(store.db, "all", store.continuity) if across else store
        names = [literal[1]] if literal else [e["name"],title(e)] + [row[0] for row in finder.fields(e,"aliases")]
        hits = [hit for name in dict.fromkeys(names) for hit in finder.mentions(
            name, all_text=across, chapters="chapter" in q, volume=volume or default_volume)]
        seen = {}
        for hit in hits:
            seen.setdefault(hit["path"],hit["id"])
        items = sorted(seen.items())
        result = answer(store, "mentions", [(PurePosixPath(p).stem,sid) for p,sid in items[:100]])
        result["truncated"] = len(items)>100
        return result
    if e and "chapters" in q and (e["kind"]=="arc" or "relevant" in q):
        keys = ("arc",) if e["kind"]=="arc" else ("characters_present","pov_characters","items_involved",
                "locations_visited","organizations_involved","abilities_used")
        rows = store.query("""SELECT DISTINCT c.path,p.source FROM scoped c JOIN chapters ch ON ch.note=c.note
            JOIN properties p ON p.note=c.note JOIN aliases a ON a.key=lower(p.value)
            WHERE a.note=? AND p.key IN ("""+",".join("?" for _ in keys)+""")
            AND (? IS NULL OR lower(ch.volume)=?) ORDER BY ch.reading""",(e["note"],*keys,volume or default_volume,volume or default_volume))
        return answer(store,"chapter_relevance",[(PurePosixPath(r[0]).stem,r[1]) for r in rows])
    if chapter_nums or volume or ("chapters" in q and default_volume):
        from .temporal import temporal
        return temporal(store,q,entities,chapter_nums,volume or default_volume)
    if not e:
        phrase = re.sub(r"^(?:who|what) (?:is|are) (?:the )?", "",q).rstrip("?.!")
        hits = store.query("""SELECT DISTINCT s.id FROM mentions m JOIN sources s ON s.id=m.source
            JOIN scoped e ON e.note=s.note WHERE m.key=? AND s.tier IN ('property','established','intro') LIMIT 12""",(phrase,))
        return answer(store, "resolve", [(phrase,r[0]) for r in hits], "unresolved",
                      "Unresolved reference: " + phrase if hits else None)
    if status_query:
        rows = list(store.fields(e,"canon_status"))
        for ch,_ in store.fields(e,"first_appearance"):
            matches = store.names([norm(ch)])
            if len(matches)==1:
                rows.extend(store.fields(matches[0],"season_volume"))
        return answer(store,"status",rows)
    if e["kind"] in ("organization","clan","item","vehicle","location") and re.search(
            r"\b(owns|possesses|owner|leads|governs|leader|rules)\b",q):
        custody = bool(re.search(r"\b(owns|possesses|owner)\b",q))
        field = ("owner_faction" if e["kind"]=="vehicle" else "current_owner") if custody else (
            "ruler_or_government" if e["kind"]=="location" else "current_leader")
        rows = list(store.fields(e,field))
        if e["kind"]=="location" and not rows:
            rows = list(store.fields(e,"controlling_faction"))
        pred = "held_by" if custody else "led_by"
        for edge in store.edges(e):
            if edge["predicate"]==pred and edge["start"] and not edge["end"] and edge["status"] not in ("former","disputed"):
                rows.append((edge["target"],edge["source"]))
        return answer(store,"current_role",rows,"conflict" if len({norm(r[0]) for r in rows})>1 else "ok")
    if "alias" in q:
        return answer(store,"aliases",store.fields(e,"aliases"))
    if "forged" in q or "created date" in q or "contradict" in q:
        rows = list(store.fields(e,"created_date"))
        rows += store.query("""SELECT DISTINCT r.value,r.source FROM records r JOIN scoped c ON c.note=r.note
             JOIN aliases a ON a.key=r.object_key WHERE a.note=? AND r.kind='created_date'""",(e["note"],))
        return answer(store,"creation_date",rows,"conflict" if len({r[0] for r in rows})>1 else "ok")
    if "transferred" in q:
        rows = store.query("""SELECT r.value,r.source,c.path FROM records r JOIN scoped c ON c.note=r.note
            JOIN aliases a ON a.key=r.object_key WHERE a.note=? AND r.kind='transfer'""",(e["note"],))
        dest = entities[1]["name"] if len(entities)>1 else None
        return answer(store,"transfer",[(plain(json.loads(r[0])["from"])+" ("+PurePosixPath(r[2]).stem+")",r[1])
                      for r in rows if not dest or norm(plain(json.loads(r[0])["to"]))==norm(dest)])
    if ("restrictions" in q or "limitations" in q or "limits" in q or "drawbacks" in q) and "defeat" not in q:
        return answer(store,"restrictions",store.passages(e,"established","restriction"))
    if "situation changed" in q or "rumor" in q or "defeat" in q or q.startswith(("explain","compare","summarize","why ")):
        from .synthesis import analysis_cards
        return analysis_cards(store,q,entities)
    if len(entities)>1 and "relationship" in q:
        return relations(store,e,q,entities[1])
    if "situated" in q or "continent contains" in q:
        rows = list(store.fields(e,"parent_location"))
        if "situated" in q and rows:
            parent = store.names([norm(rows[0][0])])
            if len(parent)==1:
                rows += store.fields(parent[0],"parent_location")
        return answer(store,"geography",rows)
    facts = store.field_for(e,q)
    if facts:
        return answer(store,"property",facts)
    if any(x in q for x in ("parent","mother","child","mentor","rival","belong","member","father")):
        return relations(store,e,q)
    if re.match(r"^(?:who|what) (?:is|are) ",q) and norm(re.sub(r"^(who|what) (is|are) ","",q).strip(" ?.!")) == e["key"]:
        return answer(store,"introduction",store.passages(e,"intro"))
    return answer(store,"unknown",store.fields(e,"entity_id"),"unknown",UNKNOWN)


def ask(question, *, database=DATABASE, canon="confirmed", continuity="standalone", volume=None, cache=True):
    from contextlib import closing
    from .ingest import STATUS
    if canon not in STATUS | {"all"} or not question.strip() or len(question)>1024:
        raise ValueError("invalid canon scope or query length")
    requested = re.search(r"\b(confirmed|planned|unreviewed|deprecated|non[-_]canon) chapters\b|\bchapters (?:are )?(planned)\b", norm(question))
    if requested:
        canon = (requested[1] or requested[2]).replace("-","_")
    with closing(connect(database,reader=True)) as db:
        db.execute("BEGIN")
        revision, instance = db.execute("SELECT revision,id FROM settings,index_instance").fetchone()
        key = (instance,revision,canon,continuity,volume,norm(question))
        result = None
        if cache:
            with _lock:
                if key in _cache:
                    result = deepcopy(_cache[key])
                    _cache.move_to_end(key)
        if result is None:
            result = route(Store(db,canon,continuity),question,norm(volume) if volume else None)
            if cache:
                with _lock:
                    _cache[key] = deepcopy(result)
                    if len(_cache)>128:
                        _cache.popitem(last=False)
    result["revision"] = revision
    return result

