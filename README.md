# Neuro-SpicyHelper_LLM

Application containing an LLM to help neurodivergent individuals with interoception and executive dysfunction issues

Model:
Ollama llama3.2-3b-ft, imported from Hugging Face [ck-star/llama-3.2-3b-instruct-ft](https://huggingface.co/ck-star/llama-3.2-3b-instruct-ft)

Full fine-tuning of llama3.2-3b-Instruct using Google Colab. Requires A100 GPU to complete full fine tuning.
Tuned model pushed to [HuggingFace/ck-star](https://huggingface.co/ck-star/llama-3.2-3b-instruct-ft)

Application:
Angular web frontend (`neuro-spicy-app/frontend`) backed by a FastAPI REST API (`neuro-spicy-app/api.py`).
App data is stored in a SQLite database; the Decision Assistant calls the model through Ollama.

## Run with Docker

Requires Docker, and [Ollama](https://ollama.com) on the host with the model imported (`neuro-spicy-app/setup_model.sh`).
Ollama stays outside the container because Docker on macOS can't use the GPU.

```bash
docker compose up --build -d   # open http://localhost:8000
docker compose down            # stop; data is kept. Adding -v deletes the database permanently
```

Settings, via the environment or a `.env` file next to `docker-compose.yml`: `TZ` (default `America/Chicago`; decides
when a new day starts), `PORT`, `OLLAMA_URL`, `OLLAMA_MODEL`, `OLLAMA_KEEP_ALIVE` (default `5m`; how long the
model stays in memory), `OLLAMA_NUM_CTX`, `LEGACY_DATA_DIR`, and those under [Accounts](#accounts). On Linux, Ollama must listen on more than
127.0.0.1 (`OLLAMA_HOST=0.0.0.0`) for the container to reach it.

## Setup without Docker

Requires Python 3.13, Node.js 22+ and [Ollama](https://ollama.com).

```bash
cd neuro-spicy-app
python3.13 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt huggingface_hub
./setup_model.sh        # downloads the model weights into model/ and imports them into Ollama (see model/README.md)

cd frontend && npm install && npm run build && cd ..
uvicorn api:app --port 8000   # open http://localhost:8000
```

### Developing the frontend

Run the API and the Angular dev server side by side; `ng serve` proxies `/api` to port 8000 and live-reloads:

```bash
uvicorn api:app --reload --port 8000      # terminal 1, in neuro-spicy-app/
cd frontend && npm start                  # terminal 2, then open http://localhost:4200
```

### Tests

```bash
pip install -r requirements-dev.txt       # once, in neuro-spicy-app/
python -m pytest tests                    # backend, in neuro-spicy-app/
cd frontend && npx ng test --watch=false  # frontend
```

Set `NEURO_SPICY_DATA_DIR` to keep the database somewhere other than `neuro-spicy-app/`, and
`OLLAMA_URL` / `OLLAMA_MODEL` to point the assistant at a different Ollama server or model.

## Accounts

Everyone signs up with a username and password, and only sees their own data. The first account to sign up takes over
whatever was saved before accounts existed; later accounts start empty. Anyone who can open the app can sign up, and it
has no HTTPS of its own. Before making it reachable from other machines, put it behind an HTTPS proxy and set:

- `SETUP_CODE`: needed to create the first account. Without it, whoever signs up first gets any data already saved.
- `ALLOW_SIGNUP=false`: turns off new accounts, once everyone has one.
- `COOKIE_SECURE=true`: the login cookie is only ever sent over HTTPS.
- `FORWARDED_ALLOW_IPS`: the address the proxy connects from, so login limits apply to each visitor instead of the proxy.
  Only use `*` if nothing but the proxy can reach the port.

There is no email reset. Whoever runs the app can set a new password, which also logs that account out everywhere:

```bash
docker compose exec app python accounts.py reset-password USERNAME
python accounts.py reset-password USERNAME     # without Docker, in neuro-spicy-app/
```

Data is separated between accounts but not encrypted, so whoever runs the app can read the database file.

## Data

Everything is in `neuro_spicy.db`: in the `data` volume under Docker, otherwise in `neuro-spicy-app/`. These are two
separate databases. Every dose, spoons/water change, meal, activity and assistant exchange (including its text) is
kept with a timestamp; removed medications, foods, events and shopping items are marked as removed, not erased.
The tables are defined in `neuro-spicy-app/db.py`.

When a database is first created, the older JSON data files are imported into it. They are only read, never changed,
and are ignored from then on. Docker looks in `legacy-data/` (or `LEGACY_DATA_DIR`), so put them there before the first
start; otherwise `NEURO_SPICY_IMPORT_DIR` sets where to look (default: the data directory).

Back up the Docker database to `backup.db`:

```bash
docker compose exec app python -c "import sqlite3; sqlite3.connect('/data/neuro_spicy.db').execute(\"VACUUM INTO '/tmp/backup.db'\")"
docker compose cp app:/tmp/backup.db backup.db && docker compose exec app rm /tmp/backup.db
```
