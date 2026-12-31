"""Connect Studio to the bundled offline engine."""
from Engine.index import index
from Engine.router import ask
from Engine.synthesis import explain


def research(question, ai=False):
    index()
    result = ask(question)
    if ai and result["evidence"]:
        result = explain(question, result)
    return present(result)


def present(result):
    hits = [dict(id=i,path=e["path"],first=e["line"],last=e["line"],section=e["heading"],
                 state=e["tier"],raw=e["excerpt"]) for i,e in enumerate(result["evidence"],1)]
    text = result["answer"]
    if result["status"]=="conflict":
        text = "Sources differ. "+text
    if result.get("model_status") and not result["used_model"]:
        text += "\nAI Explanation fell back to Quick Answer. "+result["model_status"]
    return text, hits
