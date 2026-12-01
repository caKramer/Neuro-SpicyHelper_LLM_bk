"""REST API for the Neuro-Spicy Support Assistant; serves the Angular build at / when present.

Run with:  uvicorn api:app --reload --port 8000
"""
import logging
import os
import sqlite3
from contextlib import asynccontextmanager
from typing import Annotated, Literal, Optional

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field, StringConstraints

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

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Short = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
Long = Annotated[str, StringConstraints(max_length=8000)]

# "true" or "false", or "auto" to go by how the request arrived. Behind an HTTPS proxy, "auto" needs
# FORWARDED_ALLOW_IPS to name the proxy.
COOKIE_SECURE = os.environ.get("COOKIE_SECURE", "").strip().lower() or "auto"
if COOKIE_SECURE not in ("auto", "true", "false"):
    raise ValueError("COOKIE_SECURE must be auto, true or false")


@app.exception_handler(RequestValidationError)
async def invalid_request(_request, error):
    """Like FastAPI's own, without repeating the input: it can be a password, or not valid text."""
    detail = [{k: v for k, v in e.items() if k in ("type", "loc", "msg")} for e in error.errors()]
    return JSONResponse({"detail": jsonable_encoder(detail)}, status_code=422)


@app.exception_handler(UnicodeEncodeError)
@app.exception_handler(OverflowError)
async def unstorable_value(_request, _error):
    return JSONResponse({"detail": "The request contains a value that can't be stored."}, status_code=422)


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
    with db.read() as conn:
        conn.execute("SELECT 1")
    return {"status": "ok"}


# ---------------------------------------------------------------- accounts
SESSION_COOKIE = "neuro_spicy_session"


class Login(BaseModel):
    username: str = Field(max_length=200)
    password: str = Field(max_length=1000)


class SignUp(Login):
    display_name: str = Field("", max_length=60)
    setup_code: str = Field("", max_length=200)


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


def _address(request):
    return request.client.host if request.client else ""


def _secure_cookie(request):
    return request.url.scheme == "https" if COOKIE_SECURE == "auto" else COOKIE_SECURE == "true"


def _log_in_response(request, response, user):
    accounts.end_session(request.cookies.get(SESSION_COOKIE))
    response.set_cookie(SESSION_COOKIE, accounts.start_session(user["id"]), max_age=accounts.SESSION_SECONDS,
                        httponly=True, samesite="strict", secure=_secure_cookie(request))
    return {"user": user}


@app.get("/api/auth/me")
def me(request: Request):
    return {"user": accounts.session_user(request.cookies.get(SESSION_COOKIE)),
            "first_account": accounts.has_unclaimed_data(),
            "signup_allowed": accounts.ALLOW_SIGNUP,
            "setup_code_required": accounts.setup_code_required()}


@app.post("/api/auth/signup", status_code=201)
def sign_up(body: SignUp, request: Request, response: Response):
    user = _account(accounts.sign_up, body.username, body.password, body.display_name, body.setup_code, _address(request))
    return _log_in_response(request, response, user)


@app.post("/api/auth/login")
def log_in(body: Login, request: Request, response: Response):
    user = _account(accounts.log_in, body.username, body.password, _address(request))
    return _log_in_response(request, response, user)


@app.post("/api/auth/logout", status_code=204)
def log_out(request: Request, response: Response):
    accounts.end_session(request.cookies.get(SESSION_COOKIE))
    response.delete_cookie(SESSION_COOKIE, httponly=True, samesite="strict", secure=_secure_cookie(request))


# ---------------------------------------------------------------- settings
class ColorPair(BaseModel):
    bg: Optional[str] = Field(None, pattern=dash.COLOR_PATTERN)
    text: Optional[str] = Field(None, pattern=dash.COLOR_PATTERN)


class LayoutItem(BaseModel):
    i: Literal["calendar", "activity", "meal", "foods"]
    x: int = Field(ge=0, le=11)
    y: int = Field(ge=0, le=1000)
    w: int = Field(ge=1, le=12)
    h: int = Field(ge=1, le=1000)


class SettingsUpdate(BaseModel):
    user_name: Optional[str] = Field(None, max_length=100)
    colors: Optional[dict[Literal["calendar", "activity", "meal", "foods"], ColorPair]] = None
    layout: Optional[list[LayoutItem]] = Field(None, max_length=10)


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
    name: Name
    duration: int = Field(15, ge=1, le=300)
    intensity: Short = "Gentle / Low Demand"
    sensory: Short = "Calm & Quiet"


@app.get("/api/activities/today")
def get_activities(user_id: UserId):
    return act.today_activities(user_id)


@app.post("/api/activities", status_code=201)
def post_activity(user_id: UserId, body: ActivityIn):
    return act.log_activity(user_id, body.name, body.duration, body.intensity, body.sensory)


# ---------------------------------------------------------------- meals
class MealIn(BaseModel):
    name: Name
    type: Short = "Meal"
    calories: int = Field(0, ge=0, le=3000)
    effort: Short = "None"


class SuggestionLog(BaseModel):
    name: Name


@app.get("/api/meals/today")
def get_meals(user_id: UserId):
    return meal.today_meals(user_id)


@app.post("/api/meals", status_code=201)
def post_meal(user_id: UserId, body: MealIn):
    return meal.log_meal_entry(user_id, body.name, body.type, body.calories, body.effort)


@app.post("/api/meals/water", status_code=201)
def post_water(user_id: UserId):
    return meal.log_meal_entry(user_id, "Glass of Water", meal_type="Drink")


@app.post("/api/meals/suggestion", status_code=201)
def post_suggestion(user_id: UserId, body: SuggestionLog):
    return meal.log_meal_entry(user_id, body.name, meal.guess_meal_type(user_id, body.name))


# ---------------------------------------------------------------- medications
class MedicationIn(BaseModel):
    name: Name
    dosage: Short = ""
    time: Short = ""


def _meds_response(user_id):
    return [{**m, "taken_today": med.is_taken_today(m)} for m in med.load_medications(user_id)]


@app.get("/api/medications")
def get_medications(user_id: UserId):
    return _meds_response(user_id)


@app.post("/api/medications", status_code=201)
def post_medication(user_id: UserId, body: MedicationIn):
    med.add_medication(user_id, body.name, body.dosage, body.time)
    return _meds_response(user_id)


@app.post("/api/medications/{med_id}/taken")
def take_medication(user_id: UserId, med_id: int):
    if not med.log_medication_taken(user_id, med_id):
        _not_found("Medication")
    return _meds_response(user_id)


@app.post("/api/medications/{med_id}/reset")
def reset_medication(user_id: UserId, med_id: int):
    if not med.reset_medication(user_id, med_id):
        _not_found("Medication")
    return _meds_response(user_id)


@app.delete("/api/medications/{med_id}")
def delete_medication(user_id: UserId, med_id: int):
    if not med.delete_medication(user_id, med_id):
        _not_found("Medication")
    return _meds_response(user_id)


# ---------------------------------------------------------------- shopping list
class ShoppingItemIn(BaseModel):
    item: Name
    category: Short = "Other"


class ShoppingItemUpdate(BaseModel):
    bought: bool


@app.get("/api/shopping")
def get_shopping(user_id: UserId):
    return sfl.load_shopping_list(user_id)


@app.post("/api/shopping", status_code=201)
def post_shopping_item(user_id: UserId, body: ShoppingItemIn):
    return sfl.add_shopping_item(user_id, body.item, body.category)


@app.post("/api/shopping/clear-bought")
def clear_bought(user_id: UserId):
    sfl.clear_bought_shopping_items(user_id)
    return sfl.load_shopping_list(user_id)


@app.patch("/api/shopping/{item_id}")
def patch_shopping_item(user_id: UserId, item_id: int, body: ShoppingItemUpdate):
    item = sfl.set_shopping_item_bought(user_id, item_id, body.bought)
    if item is None:
        _not_found("Item")
    return item


@app.delete("/api/shopping/{item_id}", status_code=204)
def delete_shopping_item(user_id: UserId, item_id: int):
    if not sfl.remove_shopping_item(user_id, item_id):
        _not_found("Item")


# ---------------------------------------------------------------- favorite (safe) foods
class FoodIn(BaseModel):
    name: Name
    category: Short = "Other"
    texture: Short = "Other"
    taste: Short = "Other"
    temp: Short = "Any"
    effort: Short = "Low"
    notes: str = Field("", max_length=2000)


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
    title: Name
    start: Short
    end: Short
    allDay: bool = False


class EventUpdate(BaseModel):
    title: Optional[Name] = None
    start: Optional[Short] = None
    end: Optional[Short] = None
    allDay: Optional[bool] = None


def _valid_event(action, *args):
    try:
        return action(*args)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


@app.get("/api/calendar/events")
def get_events(user_id: UserId):
    return cal.load_events(user_id)


@app.post("/api/calendar/events", status_code=201)
def post_event(user_id: UserId, body: EventIn):
    return _valid_event(cal.add_event, user_id, body.title, body.start, body.end, body.allDay)


@app.put("/api/calendar/events/{event_id}")
def put_event(user_id: UserId, event_id: str, body: EventUpdate):
    event = _valid_event(cal.update_event, user_id, event_id, body.model_dump(exclude_none=True))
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
    return cal.load_events(user_id)


# ---------------------------------------------------------------- decision assistant
class AssistantRequest(BaseModel):
    mode: Literal["food", "task", "overwhelm", "custom"]
    energy: Short = "Medium"
    texture: Short = "Any"
    task: Long = ""
    text: Long = ""
    system: Long = ""
    user: Long = ""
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


def frontend(path: str):
    if path.startswith("api/"):
        _not_found("Endpoint")
    if "\0" in path:
        _not_found("Page")
    candidate = os.path.realpath(os.path.join(FRONTEND_DIST, path))
    if path and candidate.startswith(os.path.realpath(FRONTEND_DIST) + os.sep) and os.path.isfile(candidate):
        return FileResponse(candidate)
    return FileResponse(os.path.join(FRONTEND_DIST, "index.html"))


if os.path.isdir(FRONTEND_DIST):
    app.get("/{path:path}", include_in_schema=False)(frontend)
