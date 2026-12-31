CREATE TABLE IF NOT EXISTS settings(revision INTEGER NOT NULL, version INTEGER NOT NULL);
INSERT INTO settings SELECT 0,1 WHERE NOT EXISTS(SELECT 1 FROM settings);
CREATE TABLE IF NOT EXISTS notes(id INTEGER PRIMARY KEY,path TEXT UNIQUE,mtime INTEGER,size INTEGER,digest TEXT,error TEXT);
CREATE TABLE IF NOT EXISTS entities(note INTEGER PRIMARY KEY REFERENCES notes ON DELETE CASCADE,eid TEXT,name TEXT,kind TEXT,canon TEXT,continuity TEXT,production TEXT);
CREATE INDEX IF NOT EXISTS identity ON entities(eid);
CREATE VIEW IF NOT EXISTS eligible AS SELECT e.* FROM entities e WHERE (SELECT count(*) FROM entities d WHERE d.eid=e.eid)=1;
CREATE TABLE IF NOT EXISTS aliases(note INTEGER REFERENCES notes ON DELETE CASCADE,key TEXT,display TEXT,role TEXT);
CREATE INDEX IF NOT EXISTS names ON aliases(key,note);
CREATE TABLE IF NOT EXISTS sources(id INTEGER PRIMARY KEY,note INTEGER REFERENCES notes ON DELETE CASCADE,line INTEGER,heading TEXT,tier TEXT,excerpt TEXT);
CREATE INDEX IF NOT EXISTS note_sources ON sources(note,tier);
CREATE TABLE IF NOT EXISTS sections(source INTEGER PRIMARY KEY REFERENCES sources ON DELETE CASCADE,heading TEXT,body TEXT);
CREATE VIRTUAL TABLE IF NOT EXISTS search USING fts5(body);
CREATE TRIGGER IF NOT EXISTS remove_search AFTER DELETE ON sources BEGIN DELETE FROM search WHERE rowid=old.id; END;
CREATE TABLE IF NOT EXISTS properties(note INTEGER REFERENCES notes ON DELETE CASCADE,key TEXT,value TEXT,source INTEGER REFERENCES sources ON DELETE CASCADE);
CREATE INDEX IF NOT EXISTS fields ON properties(note,key);
CREATE TABLE IF NOT EXISTS mentions(key TEXT,source INTEGER REFERENCES sources ON DELETE CASCADE);
CREATE INDEX IF NOT EXISTS backlinks ON mentions(key,source);
CREATE TABLE IF NOT EXISTS relationships(note INTEGER REFERENCES notes ON DELETE CASCADE,predicate TEXT,target TEXT,target_key TEXT,direction TEXT,status TEXT,start TEXT,end TEXT,chapter TEXT,detail TEXT,source INTEGER REFERENCES sources ON DELETE CASCADE);
CREATE INDEX IF NOT EXISTS outgoing ON relationships(note,predicate);
CREATE INDEX IF NOT EXISTS incoming ON relationships(target_key,predicate);
CREATE TABLE IF NOT EXISTS chapters(note INTEGER PRIMARY KEY REFERENCES notes ON DELETE CASCADE,series TEXT,volume TEXT,number INTEGER,reading REAL,chrono REAL,marker TEXT);
CREATE INDEX IF NOT EXISTS chapter_scope ON chapters(number,volume,series);
CREATE TABLE IF NOT EXISTS appearances(note INTEGER REFERENCES notes ON DELETE CASCADE,person TEXT,key TEXT,source INTEGER REFERENCES sources ON DELETE CASCADE);
CREATE INDEX IF NOT EXISTS cast ON appearances(note,key);
CREATE TABLE IF NOT EXISTS states(note INTEGER PRIMARY KEY REFERENCES notes ON DELETE CASCADE,person TEXT,chapter TEXT,chrono REAL);
CREATE INDEX IF NOT EXISTS snapshots ON states(person,chapter);
CREATE TABLE IF NOT EXISTS events(note INTEGER PRIMARY KEY REFERENCES notes ON DELETE CASCADE,start TEXT,end TEXT,chrono REAL);
CREATE TABLE IF NOT EXISTS records(note INTEGER REFERENCES notes ON DELETE CASCADE,kind TEXT,object_key TEXT,value TEXT,source INTEGER REFERENCES sources ON DELETE CASCADE);
CREATE INDEX IF NOT EXISTS record_lookup ON records(kind,object_key);
CREATE TABLE IF NOT EXISTS index_instance(id TEXT PRIMARY KEY);
INSERT INTO index_instance SELECT lower(hex(randomblob(16))) WHERE NOT EXISTS(SELECT 1 FROM index_instance);
CREATE INDEX IF NOT EXISTS mention_source ON mentions(source);
CREATE INDEX IF NOT EXISTS property_source ON properties(source);
CREATE INDEX IF NOT EXISTS relationship_source ON relationships(source);
CREATE INDEX IF NOT EXISTS appearance_source ON appearances(source);
CREATE INDEX IF NOT EXISTS record_source ON records(source);
CREATE INDEX IF NOT EXISTS alias_note ON aliases(note);
CREATE INDEX IF NOT EXISTS chapter_marker ON chapters(marker COLLATE NOCASE);
CREATE VIEW IF NOT EXISTS resolved_relationships AS
SELECT r.*, (SELECT CASE WHEN count(DISTINCT e.note)=1 THEN min(e.eid) END
 FROM aliases a JOIN eligible e ON e.note=a.note
 WHERE a.key=r.target_key AND e.continuity=owner.continuity) AS target_id
FROM relationships r JOIN eligible owner ON owner.note=r.note;

