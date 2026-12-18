"""Day planner: step-by-step "how to do it" for a task (Gemma, checked by code, saved) + the Finished button."""
import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client():
    from backend.app.main import app
    with TestClient(app) as c:
        c.post("/demo/reset")
        c.post("/profile", json={"district": "Thanjavur", "village": "Orathanadu"})
        yield c


def _task(c, task_id, days_ago=35, acres=2):
    fid = c.post("/farm/crops", json={"crop_id": "paddy", "acres": acres, "planted": True, "days_ago": days_ago}).json()["id"]
    tasks = c.get(f"/farm/crops/{fid}/schedule").json()["tasks"]
    return next(t for t in tasks if t["task_id"] == task_id)


def fake_gemma(monkeypatch, steps, calls=None):
    from backend.app.ai import llm

    def chat_json(messages, temperature=0.1, schema=None):
        if calls is not None:
            calls.append(messages)
        if isinstance(steps, Exception):
            raise steps
        return {"steps": steps}
    monkeypatch.setattr(llm, "chat_json", chat_json)


def test_steps_from_gemma_are_checked_and_saved(client, monkeypatch):
    calls = []
    t = _task(client, "weed1")
    fake_gemma(monkeypatch, ["1. Keep a little water in the field so the soil is soft.",
                             "Pull weeds by hand between the rows and bury them in the mud.",
                             "Use 999 kg of something on the field.",                 # invented number → dropped
                             "Spray Monocrotophos on the weeds.",                     # pesticide not in the task → dropped
                             "Measure it with the bottle cap.",                       # never 'cap' → dropped
                             "Walk the whole field again and remove any weeds you missed."], calls)
    r = client.get(f"/farm/tasks/{t['id']}/steps", params={"lang": "en"}).json()
    assert r["ai"] and not r["cached"]
    assert r["steps"] == ["Keep a little water in the field so the soil is soft.",
                          "Pull weeds by hand between the rows and bury them in the mud.",
                          "Walk the whole field again and remove any weeds you missed."]
    r2 = client.get(f"/farm/tasks/{t['id']}/steps", params={"lang": "en"}).json()
    assert r2["cached"] and r2["steps"] == r["steps"] and len(calls) == 1             # second tap: saved copy, Gemma not called again


def test_facts_carry_amounts_for_the_farmers_acres(client, monkeypatch):
    calls = []
    t = _task(client, "top_at_urea", days_ago=40)
    kg = t["inputs"][0]["qty"]
    fake_gemma(monkeypatch, [f"Spread {kg} kg urea evenly over the field.", "Keep a thin layer of water before spreading."], calls)
    r = client.get(f"/farm/tasks/{t['id']}/steps", params={"lang": "en"}).json()
    assert r["ai"] and str(kg) in r["steps"][0]                                       # a number from the data is allowed
    assert '"acres": 2' in calls[0][1]["content"]


def test_gemma_failure_gives_steps_from_the_data(client, monkeypatch):
    t = _task(client, "check_stemborer", days_ago=45)
    fake_gemma(monkeypatch, RuntimeError("ollama down"))
    r = client.get(f"/farm/tasks/{t['id']}/steps", params={"lang": "ta"}).json()
    assert not r["ai"] and len(r["steps"]) >= 2
    assert r["steps"][0].rstrip(".") == t["text_ta"].rstrip(".")                     # code-written, from the calendar
    fake_gemma(monkeypatch, ["Only one step."])                                       # too few steps left → data steps again
    assert not client.get(f"/farm/tasks/{t['id']}/steps", params={"lang": "ta"}).json()["ai"]


def test_finished_button_statuses(client):
    t = _task(client, "weed1")
    assert client.post(f"/farm/tasks/{t['id']}/status", json={"status": "done"}).json()["ok"]
    fid = client.get("/profile").json()["crops"][0]["id"]
    got = next(x for x in client.get(f"/farm/crops/{fid}/schedule").json()["tasks"] if x["id"] == t["id"])
    assert got["status"] == "done"
    client.post(f"/farm/tasks/{t['id']}/status", json={"status": "pending"})          # tap again = undo
    got = next(x for x in client.get(f"/farm/crops/{fid}/schedule").json()["tasks"] if x["id"] == t["id"])
    assert got["status"] != "done"


def test_wrong_method_steps_are_dropped(client, monkeypatch):
    """Real Gemma once wrote 'mix urea with water' and spraying steps for a weeding task."""
    t = _task(client, "top_at_urea", days_ago=40)
    fake_gemma(monkeypatch, ["Mix the urea with water thoroughly.", "Spread the urea evenly by hand over the field.",
                             "Spray the field after spreading.", "Keep a thin layer of water in the field before spreading."])
    r = client.get(f"/farm/tasks/{t['id']}/steps", params={"lang": "en"}).json()
    assert r["steps"] == ["Spread the urea evenly by hand over the field.", "Keep a thin layer of water in the field before spreading."]


def test_only_this_tasks_pages_go_to_gemma(client):
    from backend.app.ai import task_steps
    from backend.app import refdata
    weed = _task(client, "weed1")
    crop = refdata.one("crops", crop_id="paddy")
    assert all(not k["title"].lower().startswith(("brown planthopper", "stem borer", "leaf folder", "blast"))
               for k in task_steps.facts_for(weed, crop, 2, "transplanted")["knowledge"])
    sb = _task(client, "check_stemborer", days_ago=45)
    assert any("stem borer" in k["title"].lower() for k in task_steps.facts_for(sb, crop, 2, "transplanted")["knowledge"])


def test_unknown_task_is_404(client):
    assert client.get("/farm/tasks/999999/steps").status_code == 404
