"""Decision Assistant: builds prompts for each mode and runs them on the local Ollama model."""
import json
import logging
import os
import re
from datetime import datetime

import requests

import db
import safe_food_library as sfl

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
MODEL_NAME = os.environ.get("OLLAMA_MODEL", "llama3.2-3b-ft")

KEEP_ALIVE = os.environ.get("OLLAMA_KEEP_ALIVE", "5m")  # how long the model stays in memory between answers
NUM_CTX = int(os.environ.get("OLLAMA_NUM_CTX", "4096"))

logger = logging.getLogger("uvicorn.error")

DEFAULT_CUSTOM_SYSTEM = "You are an empathetic, low-demand assistant. Help the user gently."


class AssistantError(Exception):
    pass


def build_prompts(user_id, mode, energy="Medium", texture="Any", task="", text="", system="", user="", temperature=0.2):
    """Returns (system_prompt, user_prompt, temperature) for an assistant mode."""
    if mode == "food":
        foods_json = json.dumps([{k: v for k, v in food.items() if k != "id" and v} for food in sfl.load_safe_foods(user_id)])
        sys_p = (
            "You are a helpful peer assistant. Suggest 2 safe foods from this registry "
            f"matching energy '{energy}' and texture '{texture}': {foods_json}"
        )
        usr_p = f"Suggest 2 quick safe food ideas for Energy Level: {energy} and Texture Preference: {texture}."
        return sys_p, usr_p, 0.2
    if mode == "task":
        sys_p = "You are a low-demand executive dysfunction coach. Break tasks into 3 tiny, friction-free micro-steps."
        usr_p = f"Task to break down: {task}" if task.strip() else "Task: Clean my desk space"
        return sys_p, usr_p, 0.2
    if mode == "overwhelm":
        sys_p = "You are a warm, low-demand support assistant. Provide short de-escalation guidance."
        return sys_p, text, 0.3
    if mode == "custom":
        return system or DEFAULT_CUSTOM_SYSTEM, user, float(temperature)
    raise AssistantError(f"Unknown assistant mode: {mode}")


def _plain_text(prompt):
    """Removes Llama's control tokens, which would otherwise let text pose as another speaker."""
    return re.sub(r"<\|[^<>|]*\|>", " ", str(prompt)).strip()


def generate(sys_prompt, usr_prompt, temperature=0.2):
    clean_sys = _plain_text(sys_prompt)
    clean_usr = _plain_text(usr_prompt)
    if len(clean_usr) < 2:
        raise AssistantError("Please enter a valid prompt before generating.")

    # Explicit Llama 3 header tokens; raw mode bypasses Ollama's template processing
    raw_prompt = (
        f"<|begin_of_text|><|start_header_id|>system<|end_header_id|>\n\n"
        f"{clean_sys}<|eot_id|>"
        f"<|start_header_id|>user<|end_header_id|>\n\n"
        f"{clean_usr}<|eot_id|>"
        f"<|start_header_id|>assistant<|end_header_id|>\n\n"
    )
    payload = {
        "model": MODEL_NAME,
        "prompt": raw_prompt,
        "raw": True,
        "stream": False,
        "keep_alive": KEEP_ALIVE,
        "options": {
            "temperature": float(temperature),
            "repeat_penalty": 1.18,
            "top_p": 0.9,
            "stop": ["<|eot_id|>", "<|eom_id|>", "<|start_header_id|>", "<|end_header_id|>"],
            "num_predict": 200,
            "num_ctx": NUM_CTX,
        },
    }
    try:
        res = requests.post(f"{OLLAMA_URL}/api/generate", json=payload, timeout=60)
    except requests.RequestException as e:
        logger.warning("Could not reach Ollama at %s: %s", OLLAMA_URL, e)
        raise AssistantError("Could not reach Ollama. Is it running?") from e
    if res.status_code != 200:
        logger.warning("Ollama returned HTTP %s: %s", res.status_code, res.text)
        if res.status_code == 404:
            raise AssistantError("Ollama doesn't have the assistant's model. Import it with setup_model.sh.")
        raise AssistantError(f"Ollama could not answer (HTTP {res.status_code}).")
    try:
        reply = res.json()
        response, done_reason = reply.get("response", ""), reply.get("done_reason")
    except (ValueError, AttributeError) as e:
        logger.warning("Ollama returned an unreadable response: %s", res.text)
        raise AssistantError("Ollama returned an unreadable response.") from e
    response = str(response).strip()
    if response and done_reason == "length":
        return f"{response}…\n\n(This answer was cut short.)"
    return response or "No output returned."


def extract_food_suggestions(response):
    """Pulls bolded item names (preferably from a numbered list) out of a food suggestion."""
    matches = re.findall(r"\d+\.\s*\*\*([^*]+)\*\*", response) or re.findall(r"\*\*([^*]+)\*\*", response)
    return [m.strip() for m in matches[:2] if m.strip()]


def record_interaction(user_id, mode, energy, texture, sys_prompt, usr_prompt, temperature, response=None, suggestions=(),
                       error=None):
    now = datetime.now()
    with db.transaction() as conn:
        conn.execute(
            "INSERT INTO assistant_interactions (user_id, timestamp, date, mode, energy, texture, model, temperature, "
            "system_prompt, user_prompt, response, suggestions, error) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (user_id, now.isoformat(), now.strftime("%Y-%m-%d"), mode, energy, texture, MODEL_NAME, temperature, sys_prompt,
             usr_prompt, response, json.dumps(list(suggestions)), error))
