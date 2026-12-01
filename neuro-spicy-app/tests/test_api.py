def test_settings_defaults_and_update(client):
    s = client.get("/api/settings").json()
    assert s["user_name"] == ""
    assert {t["i"] for t in s["layout"]} == {"calendar", "activity", "meal", "foods"}

    s = client.put("/api/settings", json={"user_name": "Sam", "colors": {"meal": {"bg": "#000000"}}}).json()
    assert s["user_name"] == "Sam"
    assert s["colors"]["meal"] == {"bg": "#000000", "text": "#511ca5"}


def test_settings_rejects_incomplete_layout(client):
    r = client.put("/api/settings", json={"layout": [{"i": "calendar", "x": 0, "y": 0, "w": 6, "h": 4}]})
    assert r.status_code == 422


def test_layout_reset(client):
    layout = client.get("/api/settings").json()["layout"]
    layout[0]["w"] = 12
    assert client.put("/api/settings", json={"layout": layout}).json()["layout"][0]["w"] == 12
    assert client.post("/api/settings/reset-layout").json()["layout"][0]["w"] == 6


def test_logging_a_drink_bumps_hydration(client):
    assert client.get("/api/capacity").json()["water_count"] == 0
    client.post("/api/meals/water")
    client.post("/api/meals", json={"name": "Toast", "type": "Breakfast"})
    cap = client.get("/api/capacity").json()
    assert cap["water_count"] == 1
    # Re-reading doesn't double count
    assert client.get("/api/capacity").json()["water_count"] == 1


def test_capacity_update_and_energy(client):
    cap = client.put("/api/capacity", json={"spoons_count": 4}).json()
    assert cap["spoons_count"] == 4
    assert cap["energy"] == "Low"
    assert client.put("/api/capacity", json={"spoons_count": 99}).status_code == 422


def test_medication_flow(client):
    meds = client.post("/api/medications", json={"name": "Vitamin D", "dosage": "1 tab", "time": "8:00 AM"}).json()
    assert meds[0]["taken_today"] is False
    med_id = meds[0]["id"]
    meds = client.post(f"/api/medications/{med_id}/taken").json()
    assert meds[0]["taken_today"] is True
    # Taking a med syncs it onto today's calendar
    events = client.get("/api/calendar/events").json()
    assert any(e["id"].startswith("med_") for e in events)
    assert client.post(f"/api/medications/{med_id}/reset").json()[0]["taken_today"] is False
    assert client.post("/api/medications/999/taken").status_code == 404


def test_deleted_synced_event_stays_deleted(client):
    client.post("/api/activities", json={"name": "Walk", "duration": 20})
    events = client.get("/api/calendar/events").json()
    synced = next(e for e in events if e["id"].startswith("act_"))
    assert client.delete(f"/api/calendar/events/{synced['id']}").status_code == 204
    assert all(e["id"] != synced["id"] for e in client.get("/api/calendar/events").json())


def test_manual_event_crud(client):
    ev = client.post("/api/calendar/events", json={
        "title": "Doctor", "start": "2026-11-10T09:00:00", "end": "2026-11-10T10:00:00"}).json()
    assert ev["date"] == "2026-11-10"
    ev = client.put(f"/api/calendar/events/{ev['id']}", json={"start": "2026-11-11T09:00:00", "end": "2026-11-11T10:00:00"}).json()
    assert ev["date"] == "2026-11-11"
    assert client.delete(f"/api/calendar/events/{ev['id']}").status_code == 204
    assert client.delete(f"/api/calendar/events/{ev['id']}").status_code == 404


def test_safe_foods_crud(client):
    foods = client.get("/api/safe-foods").json()
    assert len(foods) == 3  # seeded defaults
    food = client.post("/api/safe-foods", json={"name": "Rice", "category": "Dinner"}).json()
    assert food["id"].startswith("food_")
    updated = client.put(f"/api/safe-foods/{food['id']}", json={**food, "notes": "Rice cooker"}).json()
    assert updated["notes"] == "Rice cooker"
    assert client.delete(f"/api/safe-foods/{food['id']}").status_code == 204
    assert len(client.get("/api/safe-foods").json()) == 3


def test_shopping_items_change_one_at_a_time(client):
    bananas = client.post("/api/shopping", json={"item": "Bananas", "category": "Produce"}).json()
    milk = client.post("/api/shopping", json={"item": "Milk"}).json()
    assert bananas == {"id": bananas["id"], "item": "Bananas", "category": "Produce", "bought": False}
    assert client.patch(f"/api/shopping/{milk['id']}", json={"bought": True}).json()["bought"] is True
    assert [(i["item"], i["bought"]) for i in client.get("/api/shopping").json()] == [("Bananas", False), ("Milk", True)]
    assert [i["item"] for i in client.post("/api/shopping/clear-bought").json()] == ["Bananas"]
    assert client.delete(f"/api/shopping/{bananas['id']}").status_code == 204
    assert client.get("/api/shopping").json() == []
    assert client.delete(f"/api/shopping/{bananas['id']}").status_code == 404
    assert client.patch(f"/api/shopping/{bananas['id']}", json={"bought": True}).status_code == 404


def test_assistant_food_mode_extracts_suggestions(client, monkeypatch):
    import assistant

    captured = {}

    def fake_generate(sys_p, usr_p, temp):
        captured["sys"] = sys_p
        return "1. **Greek Yogurt** - smooth\n2. **Mac & Cheese** - soft"

    monkeypatch.setattr(assistant, "generate", fake_generate)
    r = client.post("/api/assistant", json={"mode": "food", "energy": "Low", "texture": "Soft"}).json()
    assert r["suggestions"] == ["Greek Yogurt", "Mac & Cheese"]
    assert "Greek Yogurt" in captured["sys"]  # registry is included in the prompt


def test_assistant_reports_ollama_errors(client, monkeypatch):
    import assistant

    def boom(*_):
        raise assistant.AssistantError("Could not reach Ollama")

    monkeypatch.setattr(assistant, "generate", boom)
    r = client.post("/api/assistant", json={"mode": "overwhelm", "text": "too loud"})
    assert r.status_code == 502
    assert "Ollama" in r.json()["detail"]


def test_suggestion_logging_guesses_drinks(client):
    assert client.post("/api/meals/suggestion", json={"name": "Iced Tea"}).json()["type"] == "Drink"
    assert client.post("/api/meals/suggestion", json={"name": "Toast"}).json()["type"] == "Meal"
