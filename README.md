# Neuro-SpicyHelper_LLM

Application containing an LLM to help neurodivergent individuals with interoception and executive dysfunction issues

Model:
Ollama llama3.2-3b-ft, imported from Hugging Face [ck-star/llama-3.2-3b-instruct-ft](https://huggingface.co/ck-star/llama-3.2-3b-instruct-ft)

Full fine-tuning of llama3.2-3b-Instruct using Google Colab. Requires A100 GPU to complete full fine tuning.
Tuned model pushed to [HuggingFace/ck-star](https://huggingface.co/ck-star/llama-3.2-3b-instruct-ft/settings)

Application:
Angular web frontend (`neuro-spicy-app/frontend`) backed by a FastAPI REST API (`neuro-spicy-app/api.py`).
App data is stored in the JSON files in `neuro-spicy-app/`; the Decision Assistant calls the model through Ollama.

## Setup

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

Set `NEURO_SPICY_DATA_DIR` to keep the JSON data files somewhere other than `neuro-spicy-app/`, and
`OLLAMA_URL` / `OLLAMA_MODEL` to point the assistant at a different Ollama server or model.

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
  - build the frontend and run the app as described in [Setup](#setup)
- Run in Jupyter lab
  - pull near-spicyHelper Jupyter notebook & run

