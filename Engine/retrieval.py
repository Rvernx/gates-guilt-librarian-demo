"""Scoped relational access shared by the category handlers and CLI."""
import re
from pathlib import PurePosixPath

from .parser import norm, plain

WORDS = re.compile(r"[\w-]+(?:\s+\([^)]{1,60}\))?", re.UNICODE)

# Template-specific vocabulary. Other named YAML properties remain directly queryable.
FIELDS = {
    "character": {"birthplace": "birthplace", "abilities": "abilities", "species": "species"},
    "chapter_summary": {"point of view": "pov_characters", "items involved": "items_involved"},
    "arc": {"cast": "main_cast", "themes": "themes"},
    "location": {"capital": "capital", "governs": "ruler_or_government", "climate": "climate"},
    "organization": {"leads": "current_leader", "headquarters": "headquarters"},
    "clan": {"leader": "current_leader", "leads": "current_leader"}, "power": {"power system": "power_system"},
    "power_system": {"energy source": "energy_source"}, "element": {"classification": "classification"},
    "item": {"owns": "current_owner"}, "vehicle": {"owner": "owner_faction"},
    "species": {"habitat": "primary_regions"}, "creature": {"habitat": "primary_habitats"},
    "religion": {"deities": "deities"}, "language": {"speakers": "primary_speakers"},
    "historical_event": {"when": "timeline_start"},
}


class Store:
    def __init__(self, db, canon="confirmed", continuity="standalone"):
        self.db, self.canon, self.continuity = db, canon, continuity

    def query(self, sql, args=()):
        return self.db.execute("""WITH scoped AS (
            SELECT e.*,n.path FROM eligible e JOIN notes n ON n.id=e.note
            WHERE e.continuity=? AND (e.canon=? OR ?='all')) """ + sql,
            (self.continuity, self.canon, self.canon, *args)).fetchall()

    def names(self, keys):
        if not keys:
            return []
        placeholders = ",".join("?" for _ in keys)
        return self.query(f"""SELECT DISTINCT a.key,e.* FROM aliases a JOIN scoped e ON e.note=a.note
                              WHERE a.key IN ({placeholders}) ORDER BY e.path""", tuple(keys))

    def entities_in(self, question):
        words = WORDS.findall(norm(question).replace("'s", "").replace("’s", ""))
        if len(words) > 64:
            raise ValueError("question exceeds 64 words")
        spans = [(" ".join(words[i:j]), i, j) for i in range(len(words)) for j in range(i+1, len(words)+1)]
        hits = {}
        for row in self.names({s[0] for s in spans}):
            hits.setdefault(row["key"], []).append(row)
        used, resolved = set(), []
        for key, i, j in sorted(spans, key=lambda s: s[1]-s[2]):
            if key in hits and not used.intersection(range(i,j)):
                resolved.append((i, hits[key]))
                used.update(range(i,j))
        return [rows for _, rows in sorted(resolved)]

    def fields(self, entity, key):
        return self.db.execute("SELECT value,source FROM properties WHERE note=? AND key=? ORDER BY rowid",
                               (entity["note"], key)).fetchall()

    def field_for(self, entity, q):
        mapping = FIELDS.get(entity["kind"], {})
        for phrase, key in mapping.items():
            if re.search(r"\b" + re.escape(phrase) + r"\b", q):
                return self.fields(entity, key)
        keys = self.db.execute("SELECT DISTINCT key FROM properties WHERE note=?", (entity["note"],))
        for key, in sorted(keys, key=lambda row: -len(row[0])):
            if re.search(r"\b" + re.escape(key.replace("_", " ")) + r"\b", q):
                return self.fields(entity, key)
        return []

    def passages(self, entity, tier, heading=""):
        return [(plain(r["excerpt"]).lstrip("- "), r["id"]) for r in self.db.execute(
            "SELECT * FROM sources WHERE note=? AND tier=? AND instr(lower(heading),?)>0 ORDER BY line LIMIT 24",
            (entity["note"], tier, heading))]

    def chapter(self, number, volume=None):
        return self.query("""SELECT e.*,c.* FROM chapters c JOIN scoped e ON e.note=c.note
            WHERE c.number=? AND (? IS NULL OR lower(c.volume)=?) ORDER BY e.path""", (number,volume,volume))

    def mentions(self, phrase, *, all_text=False, chapters=False, volume=None):
        literal = '"' + phrase.replace('"','""') + '"'
        sql = """SELECT min(s.id) AS id,n.path FROM (
            SELECT rowid AS sid FROM search WHERE search MATCH ?
            UNION SELECT source FROM mentions WHERE key=?) hit
            JOIN sources s ON s.id=hit.sid JOIN notes n ON n.id=s.note
            LEFT JOIN scoped e ON e.note=n.id LEFT JOIN chapters c ON c.note=n.id
            WHERE (e.note IS NOT NULL OR (? AND s.tier='legacy'))
            AND (? OR s.tier IN ('intro','property','established'))
            AND (?=0 OR e.kind='chapter_summary') AND (? IS NULL OR lower(c.volume)=?)
            GROUP BY n.id ORDER BY n.path LIMIT 101"""
        return self.query(sql, (literal,norm(phrase),all_text,all_text,chapters,volume,volume))

    def evidence(self, ids):
        result = []
        for sid in dict.fromkeys(ids):
            row = self.db.execute("""SELECT n.path,n.digest,e.eid,s.line,s.heading,s.tier,s.excerpt
                FROM sources s JOIN notes n ON n.id=s.note LEFT JOIN entities e ON e.note=n.id WHERE s.id=?""",
                (sid,)).fetchone()
            if row:
                result.append(dict(row))
        return result

    def edges(self, entity):
        return self.db.execute("SELECT * FROM resolved_relationships WHERE note=? ORDER BY source", (entity["note"],)).fetchall()

    def chapter_state(self, entity, chapter):
        return self.query("""SELECT DISTINCT e.* FROM states s JOIN scoped e ON e.note=s.note
            JOIN aliases a ON a.key=s.person JOIN aliases c ON c.key=s.chapter
            WHERE a.note=? AND c.note=? AND
            (SELECT count(DISTINCT x.note) FROM aliases x JOIN scoped z ON z.note=x.note WHERE x.key=s.person)=1""",
            (entity["note"],chapter["note"]))


def title(entity):
    return PurePosixPath(entity["path"]).stem

