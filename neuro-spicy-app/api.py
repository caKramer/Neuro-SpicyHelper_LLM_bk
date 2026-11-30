"""REST API for the Neuro-Spicy Support Assistant; serves the Angular build at / when present.

Run with:  uvicorn api:app --reload --port 8000
"""
import logging
import os
import sqlite3
from contextlib import asynccontextmanager
from typing import Annotated, Literal, Optional

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

import accounts
import activity_tracker as act
import assistant
import calendar_component as cal
import dashboard_state as dash
import db
import meal_tracker as meal
import medication_tracker as med
import safe_food_library as sfl

logger = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(_app):
    db.initialize()  # fail at startup, not on the first request, if the import or database is broken
    yield


app = FastAPI(title="Neuro-Spicy Support Assistant API", lifespan=lifespan)

# The Angular dev server (ng serve) runs on :4200 and proxies /api, but allow direct calls too.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:4200", "http://127.0.0.1:4200"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def never_cache_personal_data(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


def _not_found(what):
    raise HTTPException(status_code=404, detail=f"{what} not found")


@app.get("/api/health")
def health():
    with db.transaction() as conn:
        conn.execute("SELECT 1")
    return {"status": "ok"}


# ---------------------------------------------------------------- accounts
SESSION_COOKIE = "neuro_spicy_session"


class Login(BaseModel):
    username: str = Field(max_length=200)
    password: str = Field(max_length=1000)


class SignUp(Login):
    display_name: str = Field("", max_length=60)


def require_user(request: Request) -> int:
    """
    The logged-in user's id. Requests must also name the account they're for, so a browser tab left
    open on one account can't write to another, and other sites can't send requests (a custom header
    is refused cross-site).
    """
    user = accounts.session_user(request.cookies.get(SESSION_COOKIE))
    if user is None or request.headers.get("x-account") != str(user["id"]):
        raise HTTPException(status_code=401, detail="Please log in to continue.")
    return user["id"]


UserId = Annotated[int, Depends(require_user)]


def _account(action, *args):
    try:
        return action(*args)
    except accounts.AccountError as e:
        raise HTTPException(status_code=e.status, detail=str(e))


def _log_in_response(request, response, user):
    accounts.end_session(request.cookies.get(SESSION_COOKIE))
    response.set_cookie(SESSION_COOKIE, accounts.start_session(user["id"]), max_age=accounts.SESSION_SECONDS,
                        httponly=True, samesite="strict", secure=request.url.scheme == "https")
    return {"user": user}


@app.get("/api/auth/me")
def me(request: Request):
    return {"user": accounts.session_user(request.cookies.get(SESSION_COOKIE)),
            "first_account": accounts.has_unclaimed_data()}


@app.post("/api/auth/signup", status_code=201)
def sign_up(body: SignUp, request: Request, response: Response):
    user = _account(accounts.sign_up, body.username, body.password, body.display_name)
    return _log_in_response(request, response, user)


@app.post("/api/auth/login")
def log_in(body: Login, request: Request, response: Response):
    return _log_in_response(request, response, _account(accounts.log_in, body.username, body.password))


@app.post("/api/auth/logout", status_code=204)
def log_out(request: Request, response: Response):
    accounts.end_session(request.cookies.get(SESSION_COOKIE))
    response.delete_cookie(SESSION_COOKIE, httponly=True, samesite="strict")


# ---------------------------------------------------------------- settings
class ColorPair(BaseModel):
    bg: Optional[str] = None
    text: Optional[str] = None


class SettingsUpdate(BaseModel):
    user_name: Optional[str] = None
    colors: Optional[dict[str, ColorPair]] = None
    layout: Optional[list[dict]] = None


@app.get("/api/settings")
def get_settings(user_id: UserId):
    return dash.load_settings(user_id)


@app.put("/api/settings")
def put_settings(user_id: UserId, body: SettingsUpdate):
    changes = body.model_dump(exclude_none=True)
    if "colors" in changes:
        changes["colors"] = {k: {kk: vv for kk, vv in v.items() if vv} for k, v in changes["colors"].items()}
    try:
        return dash.update_settings(user_id, changes)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


@app.post("/api/settings/reset-layout")
def reset_layout(user_id: UserId):
    return dash.reset_layout(user_id)


# ---------------------------------------------------------------- capacity
class CapacityUpdate(BaseModel):
    spoons_count: Optional[int] = Field(None, ge=0, le=dash.MAX_SPOONS)
    water_count: Optional[int] = Field(None, ge=0, le=dash.MAX_WATER)


def _capacity_response(state):
    return {**state, "energy": dash.energy_from_spoons(state["spoons_count"]),
            "max_spoons": dash.MAX_SPOONS, "max_water": dash.MAX_WATER}


@app.get("/api/capacity")
def get_capacity(user_id: UserId):
    return _capacity_response(dash.load_capacity(user_id))


@app.put("/api/capacity")
def put_capacity(user_id: UserId, body: CapacityUpdate):
    return _capacity_response(dash.update_capacity(user_id, body.spoons_count, body.water_count))


# ---------------------------------------------------------------- wake / sleep
class WakeSleep(BaseModel):
    event: Literal["awake", "sleep"]


@app.post("/api/wake-sleep")
def wake_sleep(user_id: UserId, body: WakeSleep):
    return act.log_wake_sleep_event(user_id, "Woke Up" if body.event == "awake" else "Went to Sleep")


# ---------------------------------------------------------------- activities
class ActivityIn(BaseModel):
    name: str = Field(min_length=1)
    duration: int = Field(15, ge=1, le=300)
    intensity: str = "Gentle / Low Demand"
    sensory: str = "Calm & Quiet"


@app.get("/api/activities/today")
def get_activities(user_id: UserId):
    return act.today_activities(user_id)


@app.post("/api/activities", status_code=201)
def post_activity(user_id: UserId, body: ActivityIn):
    return act.log_activity(user_id, body.name.strip(), body.duration, body.intensity, body.sensory)


# ---------------------------------------------------------------- meals
class MealIn(BaseModel):
    name: str = Field(min_length=1)
    type: str = "Meal"
    calories: int = Field(0, ge=0, le=3000)
    effort: str = "None"


class SuggestionLog(BaseModel):
    name: str = Field(min_length=1)


@app.get("/api/meals/today")
def get_meals(user_id: UserId):
    return meal.today_meals(user_id)


@app.post("/api/meals", status_code=201)
def post_meal(user_id: UserId, body: MealIn):
    return meal.log_meal_entry(user_id, body.name.strip(), body.type, body.calories, body.effort)


@app.post("/api/meals/water", status_code=201)
def post_water(user_id: UserId):
    return meal.log_meal_entry(user_id, "Glass of Water", meal_type="Drink")


@app.post("/api/meals/suggestion", status_code=201)
def post_suggestion(user_id: UserId, body: SuggestionLog):
    name = body.name.strip()
    return meal.log_meal_entry(user_id, name, meal.guess_meal_type(name))


# ---------------------------------------------------------------- medications
class MedicationIn(BaseModel):
    name: str = Field(min_length=1)
    dosage: str = ""
    time: str = ""


def _meds_response(user_id):
    return [{**m, "index": i, "taken_today": med.is_taken_today(m)} for i, m in enumerate(med.load_medications(user_id))]


@app.get("/api/medications")
def get_medications(user_id: UserId):
    return _meds_response(user_id)


@app.post("/api/medications", status_code=201)
def post_medication(user_id: UserId, body: MedicationIn):
    med.add_medication(user_id, body.name.strip(), body.dosage.strip(), body.time.strip())
    return _meds_response(user_id)


@app.post("/api/medications/{index}/taken")
def take_medication(user_id: UserId, index: int):
    if not med.log_medication_taken(user_id, index):
        _not_found("Medication")
    return _meds_response(user_id)


@app.post("/api/medications/{index}/reset")
def reset_medication(user_id: UserId, index: int):
    if not med.reset_medication(user_id, index):
        _not_found("Medication")
    return _meds_response(user_id)


@app.delete("/api/medications/{index}")
def delete_medication(user_id: UserId, index: int):
    if not med.delete_medication(user_id, index):
        _not_found("Medication")
    return _meds_response(user_id)


# ---------------------------------------------------------------- shopping list
class ShoppingItem(BaseModel):
    item: str = Field(min_length=1)
    category: str = "Other"
    bought: bool = False


@app.get("/api/shopping")
def get_shopping(user_id: UserId):
    return sfl.load_shopping_list(user_id)


@app.put("/api/shopping")
def put_shopping(user_id: UserId, items: list[ShoppingItem]):
    data = [i.model_dump() for i in items]
    sfl.save_shopping_list(user_id, data)
    return data


# ---------------------------------------------------------------- favorite (safe) foods
class FoodIn(BaseModel):
    name: str = Field(min_length=1)
    category: str = "Other"
    texture: str = "Other"
    taste: str = "Other"
    temp: str = "Any"
    effort: str = "Low"
    notes: str = ""


@app.get("/api/safe-foods")
def get_safe_foods(user_id: UserId):
    return sfl.load_safe_foods(user_id)


@app.post("/api/safe-foods", status_code=201)
def post_safe_food(user_id: UserId, body: FoodIn):
    return sfl.add_safe_food(user_id, body.model_dump())


@app.put("/api/safe-foods/{food_id}")
def put_safe_food(user_id: UserId, food_id: str, body: FoodIn):
    food = sfl.update_safe_food(user_id, food_id, body.model_dump())
    if food is None:
        _not_found("Food")
    return food


@app.delete("/api/safe-foods/{food_id}", status_code=204)
def delete_safe_food(user_id: UserId, food_id: str):
    if not sfl.delete_safe_food(user_id, food_id):
        _not_found("Food")


# ---------------------------------------------------------------- calendar
class EventIn(BaseModel):
    title: str = Field(min_length=1)
    start: str
    end: str
    allDay: bool = False


class EventUpdate(BaseModel):
    title: Optional[str] = None
    start: Optional[str] = None
    end: Optional[str] = None
    allDay: Optional[bool] = None


@app.get("/api/calendar/events")
def get_events(user_id: UserId):
    cal.sync_daily_logs_to_calendar(user_id)
    return cal.load_events(user_id)


@app.post("/api/calendar/events", status_code=201)
def post_event(user_id: UserId, body: EventIn):
    return cal.add_event(user_id, body.title.strip(), body.start, body.end, body.allDay)


@app.put("/api/calendar/events/{event_id}")
def put_event(user_id: UserId, event_id: str, body: EventUpdate):
    event = cal.update_event(user_id, event_id, body.model_dump(exclude_none=True))
    if event is None:
        _not_found("Event")
    return event


@app.delete("/api/calendar/events/{event_id}", status_code=204)
def delete_event(user_id: UserId, event_id: str):
    if not cal.delete_event(user_id, event_id):
        _not_found("Event")


@app.post("/api/calendar/clean-stale")
def clean_stale(user_id: UserId):
    cal.clear_stale_synced_events(user_id)
    cal.sync_daily_logs_to_calendar(user_id)
    return cal.load_events(user_id)


@app.post("/api/calendar/purge-duplicates")
def purge_duplicates(user_id: UserId):
    return {"removed": cal.purge_duplicate_events()}


# ---------------------------------------------------------------- decision assistant
class AssistantRequest(BaseModel):
    mode: Literal["food", "task", "overwhelm", "custom"]
    energy: str = "Medium"
    texture: str = "Any"
    task: str = ""
    text: str = ""
    system: str = ""
    user: str = ""
    temperature: float = Field(0.2, ge=0.0, le=1.0)


def _record_interaction(*args, **kwargs):
    """Saving history must not cost the user their answer."""
    try:
        assistant.record_interaction(*args, **kwargs)
    except sqlite3.Error:
        logger.exception("Could not save the assistant interaction")


@app.post("/api/assistant")
def run_assistant(user_id: UserId, body: AssistantRequest):
    sys_p, usr_p, temp = assistant.build_prompts(user_id, **body.model_dump())
    details = (user_id, body.mode, body.energy, body.texture, sys_p, usr_p, temp)
    try:
        response = assistant.generate(sys_p, usr_p, temp)
    except assistant.AssistantError as e:
        _record_interaction(*details, error=str(e))
        raise HTTPException(status_code=502, detail=str(e))
    suggestions = assistant.extract_food_suggestions(response) if body.mode == "food" else []
    _record_interaction(*details, response=response, suggestions=suggestions)
    return {"response": response, "suggestions": suggestions}


# ---------------------------------------------------------------- Angular build
FRONTEND_DIST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "frontend", "dist", "frontend", "browser")

if os.path.isdir(FRONTEND_DIST):
    @app.get("/{path:path}", include_in_schema=False)
    def frontend(path: str):
        if path.startswith("api/"):
            _not_found("Endpoint")
        candidate = os.path.realpath(os.path.join(FRONTEND_DIST, path))
        if path and candidate.startswith(os.path.realpath(FRONTEND_DIST) + os.sep) and os.path.isfile(candidate):
            return FileResponse(candidate)
        return FileResponse(os.path.join(FRONTEND_DIST, "index.html"))
