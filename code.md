# Code review: Neuro-SpicyHelper_LLM

Reviewed 2026-11-30 at commit `ede7aab` (whole repository: FastAPI backend, Angular frontend, Docker, docs).
This file lists the changes that should be made.

**Status 2026-11-30:** items 1-33 are fixed, except that the `.pages` file in
item 30 was left in git. Line numbers below refer to the code before the fixes. The product decisions are still open.

Baseline: 51 backend tests and 6 frontend tests pass, the frontend builds, and `npm audit --omit=dev` is clean.

How each item was checked:

- **Reproduced**: run against a throwaway database, or the function was executed directly.
- **By reading**: follows from the code, but was not run.

Paths are relative to `neuro-spicy-app/` unless they start with `/`, which means the repository root.

---

## Fix first: data loss and wrong health records

### 1. Adding a shopping item can wipe the list
`frontend/src/app/dialogs/shopping-dialog.ts:62-80`, `safe_food_library.py:99` (by reading)

`items` starts as `[]`, and every change PUTs the whole list. If the initial GET is slow or fails, the dialog looks
empty. Adding one item then saves a one-item list, and the server marks everything else removed. Two open tabs also
overwrite each other, a failed save leaves the screen showing unsaved state, and quick clicks can arrive out of order.

**Change:** replace the whole-list PUT with per-item endpoints that use the existing row `id`:
`POST /api/shopping`, `PATCH /api/shopping/{id}`, `DELETE /api/shopping/{id}`, `POST /api/shopping/clear-bought`.
Until then, disable the form until the GET succeeds, and reload the list when a save fails.

### 2. The wrong medication can be marked taken or removed
`medication_tracker.py:11`, `api.py:267-285` (reproduced)

Medications are addressed by list position. With A and B, deleting A in one tab and pressing "Mark Taken" for A in a
stale tab records a dose of **B**.

**Change:** return `id` from `load_medications`, and look rows up with
`WHERE id = ? AND user_id = ? AND removed_at IS NULL`. Update the routes, `Medication.index`, `api.service.ts`, the
`@for` track expression, and the tests that use `/0/`. An id that no longer exists should return 404.

### 3. "Mark Taken" twice records two doses
`medication_tracker.py:54`, `medications-dialog.ts:86` (reproduced)

A double click, or the same click in two tabs, leaves two active doses for today.

**Change:** in the same transaction, return early if today already has a dose with `undone_at IS NULL`. Disable the
button while the request is running. If several doses a day should be supported, model that explicitly (doses per
day) rather than allowing accidental duplicates.

### 4. An undone dose stays on the calendar
`calendar_component.py:147`, `medication_tracker.py:69`, `medications-dialog.ts:94` (reproduced)

Sync only ever adds events. After Reset, the calendar still says the medication was taken.

**Change:** when a dose is undone, mark its calendar event deleted in the same transaction. Build the event id in one
shared helper so both modules agree on it. Also call `this.store.refreshEvents()` in the dialog's `reset()`.

### 5. "Clean Stale Syncs" permanently removes past calendar history
`calendar_component.py:169`, `api.py:382` (reproduced)

It hard-deletes synced events for **every** day, but sync rebuilds only **today**. A past event disappeared and no
row was left. Edits to synced events are lost too, there is no confirmation, and the toast says "re-indexed". The
README says events are marked removed, not erased. The underlying meal/dose/activity logs do survive.

**Change:** delete only synced events whose source record is gone, or rebuild from logs of all dates in the same
transaction. Add a confirmation.

### 6. Logs can miss the calendar altogether
`calendar_component.py:152` (by reading)

Sync runs only when events are fetched, and only for today. Something logged just before midnight with no later fetch
that day never appears.

**Change:** insert the event in the transaction that writes the log, or sync every date since the last sync. This also
removes the need for a GET that writes.

### 7. A duplicate food id in legacy JSON stops the app from starting
`legacy_import.py:107`, `safe_food_library.py:52` (reproduced: `IntegrityError`)

The import rolls back and fails again on every start, without the helpful `ImportFailed` message.

**Change:** when an imported id has been seen already, give that food a `new_food_id()`. Add a test.

---

## Incorrect behavior

### 8. Editing a multi-day or past-midnight event breaks it
`frontend/src/app/tiles/calendar-tile.ts:122-160` (by reading)

The draft has one date, so:

- An event from 11:50 PM to 12:20 AM cannot be renamed ("End time must be after the start time").
- A multi-day event is silently collapsed to one day by any edit.
- Selecting several all-day cells creates a one-day event.

**Change:** add `endDate` to `EventDraft`. FullCalendar all-day ends are exclusive, so convert when showing and saving.

### 9. Late-night entries are hidden
`calendar-tile.ts:111-112` (by reading)

`slotMinTime: 06:00` and `slotMaxTime: 23:00` hide timed events outside those hours in day and week views, including
a midnight dose or a 5 AM wake-up.

**Change:** use `00:00:00` to `24:00:00`; `scrollTime` already opens the view at 07:00.

### 10. Wake and sleep events show as 30-minute activities
`calendar_component.py:132` (reproduced: `🧘 Woke Up (30m)`)

`int(a.get("duration") or 30)` treats a real duration of 0 as missing.

**Change:**

```python
duration = int(a["duration"])
title = f"🧘 {act_name} ({duration}m)" if duration else f"🧘 {act_name}"
start_iso, end_iso = _create_iso_range(e_date, e_time, duration_minutes=duration or 15)  # still visible
```

### 11. Clearing a medication's time saves "12:undefined AM"
`medications-dialog.ts:8` (reproduced)

`Number('')` is 0, so the `isNaN` guard does not catch an empty optional time.

**Change:** start `to12h` with `if (!hhmm) return '';`.

### 12. A non-JSON Ollama reply causes an unrecorded 500
`assistant.py:80` (reproduced: `JSONDecodeError`, nothing saved to history)

**Change:**

```python
try:
    text = res.json().get("response", "")
except (ValueError, AttributeError) as e:
    raise AssistantError("Ollama returned an unreadable response.") from e
```

### 13. An assistant answer can appear under the wrong mode
`assistant-tile.ts:162-194` (by reading)

Changing mode while a request is running clears the result, then the old answer arrives and is shown in the new mode.

**Change:** keep the subscription, unsubscribe in `setMode` and before each new request, set `loading` to false, and
use `takeUntilDestroyed`. Also use `track $index` for suggestions, as two can have the same text.

### 14. Blank names and invalid events are accepted
`api.py:195-350` (reproduced: all returned 201)

`min_length=1` runs before `.strip()`, so `"  "` is saved as `""` for meals, activities, medications, foods and
events. Events accept `start: "garbage-date"` and an end before the start; `EventUpdate.title` accepts `""`.

**Change:** strip during validation, and validate dates:

```python
from pydantic import StringConstraints
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
```

Use `Name` for all names, titles and shopping items, and `Name | None` in `EventUpdate`. Parse `start` and `end` as
ISO dates/datetimes and require the end not to precede the start. For updates, check the **merged** event, since a
partial change can make a valid event invalid.

### 15. A failed settings request leaves "Loading your dashboard…" forever
`store.service.ts:24`, `pages/home.ts:35`, `pages/home.html:27` (by reading)

The 30-second refresh does not include settings, and the only message is a 7-second toast.

**Change:** show an error with a retry button, as `App` does for the session check.

### 16. Hydration says "/ 12 cups" but the maximum is 16
`pages/dashboard.ts:43` (by reading)

**Change:** use `{{ cap.max_water }}`. If 12 is meant as a goal, return it from the API and label it as one.

### 17. A delayed layout save can race with a layout reset
`pages/dashboard.ts:153` (by reading, low likelihood)

A save queued by dragging runs 400 ms later. It is not cancelled on destroy, so "Reset Dashboard Layout" clicked
straight afterwards can race with it.

**Change:** flush or cancel the pending save in `DestroyRef.onDestroy`.

### 32. Steak and watermelon count as drinks
`meal_tracker.py:37` (reproduced: logging both added 2 cups of water)

`guess_meal_type` matches substrings, so "tea" matches "steak" and "water" matches "watermelon".

**Change:** match whole words, and prefer the food's registry category when it has one. A plain word match still
miscounts names like "Water Crackers", so the registry should win.

```python
return "Drink" if re.search(rf"\b(?:{'|'.join(DRINK_WORDS)})s?\b", name.lower()) else "Meal"
```

### 33. Synced events with "/" in the name cannot be edited or deleted
`calendar_component.py:96,116,136`, `api.py:368-379` (reproduced: deleting "Half/half toast" fails)

The name is part of the event id, and the encoded `%2F` is decoded before routing, so the route does not match.

**Change:** build new ids from the source row id (`meal_{id}`). Existing ids must be migrated, or today's events would
be duplicated and deleted ones restored. A smaller fix is `{event_id:path}` in both routes.

---

## Security and robustness

### 18. The cookie is probably not `Secure` behind the recommended HTTPS proxy
`api.py:103`, `Dockerfile` CMD (by reading)

Uvicorn trusts `X-Forwarded-Proto` only from 127.0.0.1 by default. Under Docker, proxy traffic comes from the bridge
address, so `request.url.scheme` stays `http`.

**Change:** add a setting such as `COOKIE_SECURE=auto|true|false`, or document `FORWARDED_ALLOW_IPS` with the proxy's
exact address. Do not use `*` if the port is reachable any other way. Also pass `secure=` to `delete_cookie`.

### 19. Login throttling locks out the owner, and grows without limit
`accounts.py:94-118` (growth reproduced; lockout is covered by an existing test)

Anyone who knows a username can keep it locked with 10 bad attempts every 5 minutes. Each unknown username adds an
entry that is removed only if that name is tried again.

**Change:** throttle by (username, client address) with a higher per-username ceiling, and periodically prune expired
keys. This needs correct proxy addresses (item 18).

### 20. Unlimited sign-ups and password hashing
`accounts.py:69`, `api.py:113` (by reading)

Sign-up is open and unthrottled. Each hash uses about 32 MB, and the threadpool runs up to 40 at once (about 1.3 GB).

**Change:** put a small semaphore (2 to 4) around `_scrypt`, throttle sign-up, and add an `ALLOW_SIGNUP` setting.
Important: until the first account exists, whoever signs up first gets **all the existing health data**. Before
exposing an instance to a network, require a one-time setup token for that first sign-up.

### 21. Unbounded input
`api.py` models (by reading)

Most strings and lists have no limit: assistant text, notes, colors, `user_name`, shopping lists, layout.

**Change:** add `max_length` throughout, bound layout values, and limit colors to `^#[0-9a-fA-F]{6}$`.

### 22. Malformed requests return 500
(reproduced)

- `GET /%00`: null byte reaches `os.path.realpath` (`api.py:436`). Return 404 when the path contains `"\0"`.
- A password containing a lone surrogate (`"\ud800"`): `password.encode()` fails (`accounts.py:39`). Raise
  `AccountError` from sign-up/reset and treat it as a wrong password at login.

### 23. Rollback can hide the original error
`db.py:233` and `db.py:256` (reproduced)

SQLite rolls back by itself on some errors (a full disk, for example). The explicit `ROLLBACK` then raises
"no transaction is active", which replaces the real exception.

**Change:** in both places, `if conn.in_transaction: conn.execute("ROLLBACK")`.

### 24. Prompts are built with raw control tokens
`assistant.py:53` (by reading)

User text containing `<|eot_id|>` or `<|start_header_id|>` can forge a turn. The impact is limited to the user's own
local session.

**Change:** strip `<\|[a-z_]+\|>` from inputs, or use `/api/chat`, if the fine-tuned model's template gives equally
good results. Check that before switching.

### 25. Internal details in assistant errors
`assistant.py:77-79` (by reading)

The Ollama URL and full response body are sent to the browser. Log those and return a short message instead.

---

## Performance

### 26. Every read takes the database write lock
`db.py:246` (by reading)

`transaction()` always uses `BEGIN IMMEDIATE`, including for session lookups and the health check. Each API request
opens at least two connections, and one slow write blocks all reads, which loses the benefit of WAL.

**Change:** add `db.read()` using plain `BEGIN`, and use it for pure reads. Keep `BEGIN IMMEDIATE` for
`_read_capacity` and calendar sync, which write.

### 27. The assistant is slower than necessary
`assistant.py:65` (by reading)

- `keep_alive: 0` unloads the model after each answer, so each request reloads it within a 60-second timeout.
  Make it configurable, for example `5m`.
- `num_predict: 200` can cut answers off. Check `done_reason == "length"` and tell the user.
- The prompt includes the whole food registry, including internal ids. Send only useful fields and set `num_ctx`.

### 28. Loading medications runs one query per medication
`medication_tracker.py:21` (by reading). Use one joined query. Low priority at the current size.

---

## Cleanup

### 29. Remove unused code
- `purge_duplicate_events()` always returns 0: remove it, its route, its API method and the Settings button.
- `parse_selection()` and `_to_local()` are used only by `tests/test_calendar_selection.py`: remove all three.
- `assistant.MODES` is unused.
- The CORS middleware cannot support the "direct calls" in its comment: without `allow_credentials` the cookie is not
  sent, and `ApiService` uses relative URLs through the dev proxy. Remove it.

### 30. Repository and dependencies
- `docker-compose.yml:6` says "the app has no login"; it now does. Keep the localhost binding and fix the comment.
- `requirements.txt` installs pytest and httpx in the production image. Move them to `requirements-dev.txt`.
- Untrack `neuro-spicy-app/.idea/`, and consider removing the `.pages` file from git.
- Compose mounts all of `neuro-spicy-app/` at `/import`, exposing a local database and model weights to the container.
  Mount a dedicated folder of legacy JSON instead.
- Add CI that runs the backend tests, frontend tests and build.

### 31. README
- The "2 Options to run" section conflicts with Setup. Its model steps skip the patched `model/config.json`, the
  quoted `~` in the Modelfile is not expanded, `pip install requirements.txt` needs `-r`, and the Jupyter notebook is
  not in the repository. Remove the section and link to `setup_model.sh`.
- The Hugging Face link points to the model's `/settings` page.

---

## Product decisions for you

These are not defects, but need a choice:

- **Erasing data.** Removed health records are kept indefinitely, and there is no account deletion, export, or
  change-password screen. Consider adding these before anyone else uses it.
- **Time zones.** "Today" follows the server's clock, so a user in another zone gets the wrong day boundary. Storing a
  time zone per user would fix it.
- **Overwhelm mode.** It sends distress text to a small model with no crisis guidance. Consider a fixed, non-generated
  line pointing to emergency or crisis support.

---

## Suggested order

1. Items 2, 3, 4: medication correctness, in one change.
2. Items 1, 5, 6, 7: data loss.
3. Items 10, 11, 12, 13, 16, 22, 23, 32, 33: small, independent fixes.
4. Items 14, 21: validation, together.
5. Items 8, 9, 15, 17: calendar and dashboard.
6. Items 18, 19, 20: **before making the app reachable from other machines**.
7. Everything else.

## Tests to add with the fixes

- A stale medication id returns 404 and changes nothing; marking taken twice records one dose.
- Resetting a dose removes its calendar event.
- Cleaning the calendar keeps past events whose logs still exist.
- A shopping item added while the list has not loaded leaves the other items alone.
- Whitespace-only names, bad dates and reversed event times return 422.
- "Steak" is not a drink; an event named with a slash can be deleted.
- A non-JSON Ollama reply returns 502 and is recorded.
- Importing duplicate food ids succeeds.
- Frontend: multi-day event editing, changing assistant mode mid-request, an empty medication time.
