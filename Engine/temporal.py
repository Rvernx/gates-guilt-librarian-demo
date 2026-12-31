"""Temporal queries use chapter chronology for validity and reading order for revelation."""
from .parser import norm, plain
from .retrieval import title
from .router import ambiguous, answer, relations


def anchor(store, name):
    rows = store.query("""SELECT DISTINCT c.* FROM chapters c JOIN scoped e ON e.note=c.note
        JOIN aliases a ON a.note=e.note WHERE a.key=?""", (norm(name),))
    return rows[0] if len(rows)==1 else None


def active(store, row, chapter, before=False):
    start = anchor(store,row["start"]) if row["start"] else None
    end = anchor(store,row["end"]) if row["end"] else None
    reveal = anchor(store,row["chapter"]) if row["chapter"] else None
    if row["chapter"] and (not reveal or reveal["reading"] is None or chapter["reading"] is None or reveal["reading"]>chapter["reading"]):
        return False
    if before and end and end["note"]==chapter["note"]:
        return True
    if not start or start["chrono"] is None or chapter["chrono"] is None:
        return False
    point = chapter["chrono"]
    if row["end"] and (not end or end["chrono"] is None):
        return False
    if before:
        return start["chrono"]<point and (not end or end["chrono"]>=point)
    return start["chrono"]<=point and (not end or point<end["chrono"])


def state_rows(store,e,ch,key):
    return [row for snapshot in store.chapter_state(e,ch) for row in store.fields(snapshot,key)]


def temporal(store,q,entities,numbers,volume):
    selected = []
    for number in numbers:
        candidates = store.chapter(number,volume)
        if len(candidates)>1:
            return ambiguous(store,candidates)
        if not candidates:
            return answer(store,"chapter")
        selected.append(candidates[0])
    if "chronological order" in q:
        if any(c["chrono"] is None for c in selected):
            return answer(store,"chronology")
        ordered = sorted(selected,key=lambda c:c["chrono"])
        rows = [(f"{title(c)} ({c['chrono']:g}, {c['marker']})",s)
                for c in ordered for _,s in store.fields(c,"chronology_order")]
        return answer(store,"chronology",rows)
    if volume and not selected:
        selected = store.query("""SELECT c.*,e.* FROM chapters c JOIN scoped e ON e.note=c.note
            WHERE lower(c.volume)=? ORDER BY c.reading,e.path""",(volume,))
        if "chapters" in q:
            return answer(store,"chapter_list",[(title(c),s) for c in selected for _,s in store.fields(c,"season_volume")])
    if not selected:
        return answer(store,"chapter")
    ch = selected[0]
    if "appear" in q or "present" in q:
        rows = store.db.execute("SELECT person,source FROM appearances WHERE note=?",(ch["note"],))
        return answer(store,"appearances",rows)
    if not entities:
        return answer(store,"chapter")
    e = entities[0]
    if e["kind"] == "character" and len(selected)==2 and ("changed" in q or "compare" in q):
        rows = []
        for chapter in selected:
            for key in ("current_location","injuries_at_point","possessions_at_point"):
                for value,src in state_rows(store,e,chapter,key):
                    rows.append((f"{title(chapter)} — {key.replace('_at_point','').replace('_',' ')}: {value}",src))
        high = selected[1]
        for edge in store.edges(e):
            if edge["start"] and edge["predicate"]=="rival_of" and active(store,edge,high) and not active(store,edge,ch):
                rows.append((f"New rival: {edge['target']}",edge["source"]))
        import json
        for rec in store.db.execute("SELECT value,source FROM records WHERE note=? AND kind='transfer'",(high["note"],)):
            item = json.loads(rec[0])
            if norm(plain(item["from"]))==norm(e["name"]):
                rows.append((f"Transferred {plain(item['item'])} to {plain(item['to'])}",rec[1]))
        return answer(store,"analysis",rows)
    key = next((k for word,k in (("location","current_location"),("where","current_location"),
               ("injur","injuries_at_point"),("possession","possessions_at_point"),("age","age_at_point")) if word in q),None)
    if key and e["kind"]=="character" and len(selected)==1:
        rows = state_rows(store,e,ch,key)
        conflict = key in ("current_location","age_at_point") and len({r[0] for r in rows})>1
        return answer(store,"snapshot",rows,"conflict" if conflict else "ok")
    predicate = next((p for word,p in (("led","led_by"),("lead","led_by"),("held","held_by"),("own","held_by"),
                      ("abilit","uses_power")) if word in q),None)
    if predicate:
        rows = []
        for chapter in selected:
            for edge in store.edges(e):
                if edge["predicate"]==predicate and active(store,edge,chapter,"before" in q):
                    value = edge["target"]
                    if len(selected)>1:
                        value = f"{title(chapter)}: {value}"
                    rows.append((value,edge["source"]))
        conflict = len(selected)==1 and predicate in ("led_by","held_by") and len({r[0] for r in rows})>1
        return answer(store,"temporal_relationship",rows,"conflict" if conflict else "ok")
    return relations(store,e,q,selector=lambda row:active(store,row,ch))

