import importlib.util
import tempfile
from pathlib import Path
spec = importlib.util.spec_from_file_location("qpeo", Path("qpeo-universal.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
with tempfile.TemporaryDirectory() as temp:
    root = Path(temp)/"workspace"
    root.mkdir()
    a, b = root/"a.py", root/"b.py"
    a.write_text("a = 1\n")
    b.write_text("b = 2\n")
    engine = m.Engine(root, Path(temp)/"state")
    r = engine.read_batch([{"path":"a.py"}, {"path":"b.py"}])
    assert [i["text"] for i in r["results"]] == ["a = 1", "b = 2"], r
    changes = [{"path":"a.py","changes":[{"old":"a = 1","new":"a = 3"}]},
               {"path":"b.py","changes":[{"old":"b = 99","new":"b = 4"}]}]
    r = engine.edit_batch(changes)
    assert r["phase"] == "preflight" and not r["applied"]
    assert a.read_text() == "a = 1\n" and b.read_text() == "b = 2\n"
    changes[1]["changes"][0] = {"old":"b = 2","new":"b = "}
    r = engine.edit_batch(changes)
    assert r["phase"] == "preflight" and not r["applied"]
    assert a.read_text() == "a = 1\n"
    changes[1]["changes"][0]["new"] = "b = 4"
    r = engine.edit_batch(changes)
    assert r["phase"] == "complete" and len(r["applied"]) == 2
    assert a.read_text() == "a = 3\n" and b.read_text() == "b = 4\n"
    a.write_text("x = 'abc'\n"*150)
    b.write_text("y = 'def'\n"*150)
    r = engine.read_batch([{"path":"a.py","lines":150},{"path":"b.py","lines":150}],1800)
    assert len(m.compact(r).encode()) <= 1800 and r["limited"]
print("PASS batch exact reads, budget, preflight conflict, syntax rejection, successful edits")
