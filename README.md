# Neuro-SpicyHelper_LLM

Application containing an LLM to help neurodivergent individuals with interoception and executive dysfunction issues

Model:
Ollama llama3.2-3b-ft, imported from Hugging Face [ck-star/llama-3.2-3b-instruct-ft](https://huggingface.co/ck-star/llama-3.2-3b-instruct-ft)

Full fine-tuning of llama3.2-3b-Instruct using Google Colab. Requires A100 GPU to complete full fine tuning.
Tuned model pushed to [HuggingFace/ck-star](https://huggingface.co/ck-star/llama-3.2-3b-instruct-ft/settings)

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
when a new day starts), `PORT`, `OLLAMA_URL` and `OLLAMA_MODEL`. On Linux, Ollama must listen on more than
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
python -m pytest tests                    # backend, in neuro-spicy-app/
cd frontend && npx ng test --watch=false  # frontend
```

Set `NEURO_SPICY_DATA_DIR` to keep the database somewhere other than `neuro-spicy-app/`, and
`OLLAMA_URL` / `OLLAMA_MODEL` to point the assistant at a different Ollama server or model.

## Accounts

Everyone signs up with a username and password, and only sees their own data. The first account to sign up takes over
whatever was saved before accounts existed; later accounts start empty. Anyone who can open the app can sign up, and it
has no HTTPS of its own, so put it behind an HTTPS proxy before making it reachable from other machines.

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
and are ignored from then on. `NEURO_SPICY_IMPORT_DIR` sets where to look (default: the data directory).

Back up the Docker database to `backup.db`:

```bash
docker compose exec app python -c "import sqlite3; sqlite3.connect('/data/neuro_spicy.db').execute(\"VACUUM INTO '/tmp/backup.db'\")"
docker compose cp app:/tmp/backup.db backup.db && docker compose exec app rm /tmp/backup.db
```

## 2 Options to run:

- Pull repository and open neuro-spicy-app in PyCharm/VSCode/etc
  - Pull hugging face model locally
```
# in bash - download model
python3 -c '
from huggingface_hub import snapshot_download

snapshot_download(
    repo_id="ck-star/llama-3.2-3b-instruct-ft",
    token="yourTokenHere",
    local_dir="llama-3.2-3b-instruct-ft"
)
'

# create the Modelfile pointing directly to your downloaded model directory
echo "FROM ~/wherever_you_have_it/llama-3.2-3b-instruct-ft" > Modelfile

# register model with ollama
ollama create llama3.2-3b-ft -f Modelfile

# verify you see the model
ollama list

# test the model
ollama run llama3.2-3b-ft
```
  - pip install requirements.txt
  - build the frontend and run the app as described in [Setup without Docker](#setup-without-docker)
- Run in Jupyter lab
  - pull near-spicyHelper Jupyter notebook & run

