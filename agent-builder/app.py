import os
import json
from functools import lru_cache

import pandas as pd
import requests
from dotenv import load_dotenv
from flask import Flask, render_template, request, jsonify


load_dotenv()

app = Flask(__name__)


# -----------------------------------------------------
# ENV CONFIG
# -----------------------------------------------------

OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
OPENROUTER_MODEL = os.getenv("OPENROUTER_MODEL", "openai/gpt-4o-mini")
OPENROUTER_SITE_URL = os.getenv("OPENROUTER_SITE_URL", "http://localhost:5000")
OPENROUTER_APP_NAME = os.getenv("OPENROUTER_APP_NAME", "Agent Builder")

API_EXCEL_FILE = os.getenv("API_EXCEL_FILE", "zoho_crm_v8_api_rows_from_oas.xlsx")


if not OPENROUTER_API_KEY:
    raise RuntimeError("Missing OPENROUTER_API_KEY in .env")


# -----------------------------------------------------
# EXCEL CATALOG HELPERS
# -----------------------------------------------------

def get_column(row, possible_names):
    for name in possible_names:
        if name in row and pd.notna(row[name]):
            value = str(row[name]).strip()
            if value:
                return value
    return ""


@lru_cache(maxsize=1)
def load_api_catalog():
    """
    Reads the API Excel catalog.
    Excel file must be in the same folder as app.py.
    """

    if not os.path.exists(API_EXCEL_FILE):
        raise FileNotFoundError(
            f"Excel file not found: {API_EXCEL_FILE}. "
            f"Put this Excel file in the same folder as app.py."
        )

    df = pd.read_excel(API_EXCEL_FILE)
    df = df.fillna("")

    df.columns = [
        str(col).strip().lower().replace(" ", "_")
        for col in df.columns
    ]

    records = []

    for index, row in df.iterrows():
        row_dict = row.to_dict()

        api_name = get_column(row_dict, [
            "api_name",
            "name",
            "tool_name",
            "api",
            "operation",
            "operation_id",
            "action",
            "summary"
        ])

        description = get_column(row_dict, [
            "description",
            "desc",
            "api_description",
            "summary",
            "details"
        ])

        endpoint = get_column(row_dict, [
            "endpoint",
            "url",
            "api_endpoint",
            "path",
            "route"
        ])

        method = get_column(row_dict, [
            "method",
            "http_method",
            "request_method"
        ])

        module = get_column(row_dict, [
            "module",
            "category",
            "service",
            "product",
            "app",
            "tag",
            "tags"
        ])

        all_text = " | ".join([
            str(value).strip()
            for value in row_dict.values()
            if str(value).strip()
        ])

        if not api_name and not description and not endpoint and not all_text:
            continue

        records.append({
            "row_id": index + 1,
            "api_name": api_name,
            "description": description,
            "endpoint": endpoint,
            "method": method,
            "module": module,
            "all_text": all_text[:800]
        })

    return records


# -----------------------------------------------------
# PROMPT BUILDING
# -----------------------------------------------------

def build_prompt(user_prompt, api_catalog):
    """
    Sends compact catalog rows to OpenRouter.
    Output required: {"api_names": [...]}
    """

    compact_catalog = []

    for item in api_catalog:
        compact_catalog.append({
            "api_name": item.get("api_name", ""),
            "description": item.get("description", ""),
            "module": item.get("module", ""),
            "method": item.get("method", ""),
            "endpoint": item.get("endpoint", "")
        })

    catalog_json = json.dumps(compact_catalog, ensure_ascii=False)

    return f"""
You are an API Name Recommendation Agent.

The user will describe an agent, automation, workflow, or task they want to build.

Your job:
Understand the complete user request.
Break it into all required workflow capabilities.
Search the provided API catalog.
Return the best matching API names.

Important rules:
- Search the entire API catalog.
- Return only API names that exist exactly in the catalog.
- Do not invent API names.
- Do not rename API names.
- Do not rewrite API names.
- Include multiple APIs when the workflow requires multiple steps.
- Prefer exact and specific API matches over generic matches.
- Return maximum 10 API names.
- If no matching API exists, return an empty api_names array.
- Return only valid JSON.
- Do not return markdown.
- Do not return explanations.
- Do not return descriptions.
- Do not return endpoints.
- Do not return methods.
- Do not return modules.
- Do not return signals.
- Do not return confidence.
- Do not return notes.

Capability matching guidance:
- For read, fetch, get, list, retrieve, view, or search needs, select relevant read/search API names.
- For create, add, insert, schedule, generate, or log needs, select relevant creation API names.
- For update, edit, modify, assign, convert, link, associate, or change needs, select relevant update API names.
- For delete, remove, cancel, revoke, merge, or cleanup needs, select relevant delete/cancel/merge API names.
- For metadata, fields, layouts, modules, picklists, users, roles, profiles, permissions, or settings, select relevant metadata/settings API names.
- For files, attachments, images, documents, uploads, or downloads, select relevant file/attachment API names.
- For communication, reminders, notifications, emails, calls, meetings, appointments, events, tasks, or follow-ups, select relevant activity/task/event/reminder API names.
- For duplicate detection, comparison, deduplication, validation, merge, or cleanup, select APIs needed to retrieve data and merge/cleanup if available.

User request:
{user_prompt}

API catalog:
{catalog_json}

Return only this JSON shape:
{{
  "api_names": [
    "Exact API name from catalog",
    "Exact API name from catalog"
  ]
}}
"""


def extract_json_from_text(text):
    text = str(text or "").strip()

    text = text.replace("```json", "")
    text = text.replace("```", "")

    start = text.find("{")
    end = text.rfind("}")

    if start != -1 and end != -1 and end > start:
        text = text[start:end + 1]

    return json.loads(text)


# -----------------------------------------------------
# OPENROUTER CALL
# -----------------------------------------------------

def call_openrouter(prompt):
    url = "https://openrouter.ai/api/v1/chat/completions"

    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
        "HTTP-Referer": OPENROUTER_SITE_URL,
        "X-OpenRouter-Title": OPENROUTER_APP_NAME
    }

    payload = {
        "model": OPENROUTER_MODEL,
        "messages": [
            {
                "role": "system",
                "content": (
                    "Return only valid JSON. "
                    "No markdown. "
                    "No reasoning. "
                    "No explanation."
                )
            },
            {
                "role": "user",
                "content": prompt
            }
        ],
        "temperature": 0,
        "max_tokens": 1200,
        "response_format": {
            "type": "json_object"
        }
    }

    response = requests.post(
        url,
        headers=headers,
        json=payload,
        timeout=90
    )

    if not response.ok:
        raise RuntimeError(
            f"OpenRouter error {response.status_code}: {response.text}"
        )

    data = response.json()

    if "choices" not in data or not data["choices"]:
        raise RuntimeError(f"OpenRouter returned no choices: {data}")

    choice = data["choices"][0]
    message = choice.get("message", {})
    content = message.get("content")

    if not content:
        raise RuntimeError(
            "OpenRouter returned empty content. "
            "Use OPENROUTER_MODEL=openai/gpt-4o-mini in your .env."
        )

    if isinstance(content, list):
        content = "".join(
            part.get("text", "")
            for part in content
            if isinstance(part, dict)
        )

    try:
        return extract_json_from_text(content)
    except Exception:
        print("RAW OPENROUTER CONTENT:")
        print(content)
        raise RuntimeError(f"OpenRouter returned invalid JSON: {content}")


# -----------------------------------------------------
# PAGE ROUTES
# -----------------------------------------------------

@app.route("/", methods=["GET"])
def home():
    """
    Old flow:
    Directly open the builder page.
    """
    return render_template("agent-builder.html")


# -----------------------------------------------------
# CATALOG ROUTES
# -----------------------------------------------------

@app.route("/api/catalog", methods=["GET"])
def catalog():
    try:
        api_catalog = load_api_catalog()

        return jsonify({
            "count": len(api_catalog),
            "sample": api_catalog[:5]
        })

    except Exception as e:
        return jsonify({
            "error": str(e)
        }), 500


@app.route("/api/reload-catalog", methods=["POST"])
def reload_catalog():
    try:
        load_api_catalog.cache_clear()
        api_catalog = load_api_catalog()

        return jsonify({
            "message": "Catalog reloaded",
            "count": len(api_catalog)
        })

    except Exception as e:
        return jsonify({
            "error": str(e)
        }), 500


# -----------------------------------------------------
# API SUGGESTION ROUTE
# -----------------------------------------------------

@app.route("/api/suggest", methods=["POST"])
def suggest():
    try:
        data = request.get_json(force=True)
        user_prompt = str(data.get("prompt", "")).strip()

        if not user_prompt:
            return jsonify({
                "api_names": []
            })

        api_catalog = load_api_catalog()

        if not api_catalog:
            return jsonify({
                "error": "No APIs found in catalog",
                "api_names": []
            }), 400

        prompt = build_prompt(user_prompt, api_catalog)
        result = call_openrouter(prompt)

        api_names = result.get("api_names", [])

        cleaned_api_names = []

        for name in api_names:
            name = str(name).strip()
            if name:
                cleaned_api_names.append(name)

        return jsonify({
            "api_names": cleaned_api_names[:10]
        })

    except Exception as e:
        print("SERVER ERROR:")
        print(str(e))

        return jsonify({
            "error": str(e),
            "api_names": []
        }), 500


# -----------------------------------------------------
# ERROR HANDLERS
# -----------------------------------------------------

@app.errorhandler(404)
def not_found(error):
    return jsonify({
        "error": "Route not found"
    }), 404


# -----------------------------------------------------
# START APP
# -----------------------------------------------------

if __name__ == "__main__":
    print("Registered routes:")
    print(app.url_map)

    # Use 5050 if Chrome blocks/hijacks 5000 on your machine.
    app.run(debug=True, port=5000)