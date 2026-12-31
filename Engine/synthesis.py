from .parser import norm, plain
from .router import answer



def analysis_cards(store,q,entities):
    entity = entities[0]
    rows = []
    if "rumor" in q or "belief" in q:
        rows.extend(("In-world account: "+v,s) for v,s in store.passages(entity,"claim"))
        for power,src in store.fields(entity,"abilities"):
            matches = store.names([norm(power)])
            if len(matches)==1:
                rows.extend(store.passages(matches[0],"intro"))
                rows.extend(store.passages(matches[0],"established","restriction"))
    elif "limit" in q or "defeat" in q:
        rows.extend(store.passages(entity,"established","restriction"))
    elif len(entities)==2:
        from .router import relations
        result = relations(store,entity,q,entities[1])
        if result["status"]=="ok":
            result["route"]="analysis"
        return result
    return answer(store,"analysis",rows)

