# Neuro-Spicy frontend

Angular 22 web UI for the Neuro-Spicy Support Assistant. It talks to the FastAPI backend in `../api.py`.

- `npm start`: dev server on http://localhost:4200 (proxies `/api` to http://127.0.0.1:8000, see `proxy.conf.json`)
- `npm run build`: production build into `dist/frontend/browser`, which `uvicorn api:app` serves at `/`
- `npx ng test --watch=false`: unit tests (Vitest)

Layout:

- `src/app/core/`: API client, shared signal store, toasts, modal
- `src/app/pages/`: Dashboard (capacity cards + draggable/resizable tile grid) and Settings
- `src/app/tiles/`: Calendar, Activity, Meal and Decision Assistant tiles
- `src/app/dialogs/`: Medications, Shopping List and Favorite Foods dialogs
