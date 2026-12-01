#!/usr/bin/env python3

from __future__ import annotations

import copy
import gzip
import hashlib
import html as html_lib
import json
import re
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


ROOT = Path(__file__).resolve().parent.parent
DATA_PATH = ROOT / "data" / "llm_pricing.json"
MODELS_URL = "https://artificialanalysis.ai/models"
PROVIDERS_URL = "https://artificialanalysis.ai/leaderboards/providers"
TOGETHER_GLM_URL = "https://www.together.ai/models/glm-5-3"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; home-page tracker refresh)"}
FRONTIER_START_DATE = "2021-01-01"
FRONTIER_END_DATE = "2026-12-31"
FRONTIER_SEED_ROWS = {
    "model_size": [
        {
            "date": "2021-06-09",
            "vendor": "EleutherAI",
            "model": "GPT-J-6B",
            "short_label": "GPT-J-6B",
            "value": 6.0,
            "source_url": "https://huggingface.co/EleutherAI/gpt-j-6b",
            "source_label": "EleutherAI GPT-J model card",
            "detail_label": "Source",
            "note": "Open-source Apache-2.0 weights; 6B parameters.",
        },
        {
            "date": "2022-07-12",
            "vendor": "BigScience",
            "model": "BLOOM",
            "short_label": "BLOOM",
            "value": 176.0,
            "source_url": "https://arxiv.org/abs/2211.05100",
            "source_label": "BLOOM paper",
            "detail_label": "Source",
            "note": "Open-access multilingual model; 176B parameters.",
        },
        {
            "date": "2023-09-06",
            "vendor": "Technology Innovation Institute",
            "model": "Falcon-180B",
            "short_label": "Falcon-180B",
            "value": 180.0,
            "source_url": "https://arxiv.org/abs/2311.16867",
            "source_label": "Falcon paper",
            "detail_label": "Source",
            "note": "Open model under Falcon license; 180B parameters.",
        },
        {
            "date": "2024-12-26",
            "vendor": "DeepSeek",
            "model": "DeepSeek-V3",
            "short_label": "DeepSeek-V3",
            "value": 671.0,
            "source_url": "https://arxiv.org/abs/2412.19437",
            "source_label": "DeepSeek-V3 technical report",
            "detail_label": "Source",
            "note": "Open-weight MoE; 671B total parameters and 37B active parameters.",
        },
        {
            "date": "2025-07-11",
            "vendor": "Moonshot AI",
            "model": "Kimi K2",
            "short_label": "Kimi K2",
            "value": 1000.0,
            "source_url": "https://arxiv.org/abs/2507.20534",
            "source_label": "Kimi K2 paper",
            "detail_label": "Source",
            "note": "Open-weight MoE; 1T total parameters and 32B active parameters.",
        },
        {
            "date": "2026-04-24",
            "vendor": "DeepSeek",
            "model": "DeepSeek V4 Pro",
            "short_label": "DeepSeek V4 Pro",
            "value": 1600.0,
            "source_url": "https://huggingface.co/deepseek-ai/DeepSeek-V4-Pro/blob/main/DeepSeek_V4.pdf",
            "source_label": "DeepSeek V4 technical report",
            "detail_label": "Source",
            "note": "Open-weight MoE; 1.6T total parameters and 49B active parameters.",
        },
        {
            "date": "2026-07-27",
            "vendor": "Moonshot AI",
            "model": "Kimi K3",
            "short_label": "Kimi K3",
            "value": 2800.0,
            "source_url": "https://github.com/MoonshotAI/Kimi-K3",
            "source_label": "Moonshot AI Kimi K3 model card",
            "detail_label": "Source",
            "note": "Open-weight native multimodal MoE; 2.8T total parameters and 104B active parameters.",
        },
    ],
    "output_price": [
        {
            "date": "2021-01-01",
            "vendor": "OpenAI",
            "model": "davinci",
            "short_label": "davinci",
            "value": 60.0,
            "source_url": "https://fewald.net/machine-learning/2022/08/22/openai-api-price-reduction.html",
            "source_label": "OpenAI API price-reduction note",
            "detail_label": "Source",
            "note": "Legacy GPT-3 era price converted from $0.06 per 1K tokens.",
        },
        {
            "date": "2023-03-14",
            "vendor": "OpenAI",
            "model": "gpt-4-32k",
            "short_label": "GPT-4 32K",
            "value": 120.0,
            "source_url": "https://help.openai.com/en/articles/7127956-how-much-does-gpt-4-cost",
            "source_label": "OpenAI GPT-4 pricing help",
            "detail_label": "Source",
            "note": "Output price for the 32K GPT-4 API tier.",
        },
        {
            "date": "2025-02-27",
            "vendor": "OpenAI",
            "model": "gpt-4.5-preview",
            "short_label": "GPT-4.5 Preview",
            "value": 150.0,
            "source_url": "https://platform.openai.com/docs/models/gpt-4.5-preview",
            "source_label": "OpenAI GPT-4.5 model page",
            "detail_label": "Source",
            "note": "Deprecated research preview; output price at launch.",
        },
        {
            "date": "2025-03-19",
            "vendor": "OpenAI",
            "model": "o1-pro",
            "short_label": "o1-pro",
            "value": 600.0,
            "source_url": "https://platform.openai.com/docs/models/o1-pro",
            "source_label": "OpenAI o1-pro model page",
            "detail_label": "Source",
            "note": "Highest public text-output token price found in the reviewed sources.",
        },
    ],
}


def fetch_text(url: str) -> str:
    response = requests.get(url, headers=HEADERS, timeout=30)
    response.raise_for_status()
    return response.text


def decode_embedded_array(html: str, marker: str) -> list[dict[str, Any]]:
    marker_index = html.find(marker)
    if marker_index == -1:
        raise ValueError(f"Could not find marker {marker!r}")
    start = html.find("[", marker_index)
    if start == -1:
        raise ValueError(f"Could not find '[' after marker {marker!r}")
    decoded = html[start:].replace('\\"', '"')
    payload, _ = json.JSONDecoder().raw_decode(decoded)
    if not isinstance(payload, list):
        raise ValueError(f"Embedded payload for {marker!r} is not a list")
    return payload


def parse_together_model_prices(url: str) -> tuple[float, float | None, float]:
    text = fetch_text(url)

    def extract(label: str) -> float:
        pattern = re.compile(
            rf"{re.escape(label)}</div></div>.*?<span>\$(.*?)</span>.*?1M tokens",
            re.DOTALL,
        )
        match = pattern.search(text)
        if not match:
            raise ValueError(f"Could not parse {label!r} from {url}")
        return float(match.group(1))

    input_price = extract("Input price")
    output_price = extract("Output price")
    cached_match = re.search(
        r"Input price</div></div>.*?<span>\$.*?</span>.*?"
        r"<span>\$(.*?)</span><span[^>]*>.*?\(cached\)",
        text,
        re.DOTALL,
    )
    cached_price = float(cached_match.group(1)) if cached_match else None
    return input_price, cached_price, output_price


def round_or_none(value: Any, digits: int = 2) -> float | None:
    if value is None:
        return None
    return round(float(value), digits)


def format_usd(value: float | None) -> str:
    if value is None:
        return "-"
    return f"${value:.2f}"


def pretty_date(stamp: datetime) -> str:
    return stamp.strftime("%B %d, %Y").replace(" 0", " ")


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def artificial_analysis_vendor(label: str) -> tuple[str, str]:
    rules = (
        ("claude", "Anthropic", "#d97757"),
        ("gpt", "OpenAI", "#10a37f"),
        ("grok", "xAI", "#111827"),
        ("gemini", "Google", "#4285f4"),
        ("glm", "Z AI", "#2563eb"),
        ("muse", "Muse", "#7c3aed"),
        ("deepseek", "DeepSeek", "#4d6bfe"),
        ("minimax", "MiniMax", "#e11d48"),
        ("kimi", "Moonshot AI", "#111827"),
        ("qwen", "Alibaba", "#615ced"),
        ("mimo", "Xiaomi", "#ff6900"),
        ("nemotron", "NVIDIA", "#76b900"),
    )
    normalized = label.lower()
    for needle, vendor, color in rules:
        if needle in normalized:
            return vendor, color
    return "Other", "#1d4ed8"


def fetch_models_from_json_ld(html: str) -> list[dict[str, Any]]:
    datasets: dict[str, list[dict[str, Any]]] = {}
    for raw in re.findall(
        r'<script[^>]+type="application/ld\+json"[^>]*>(.*?)</script>',
        html,
        re.DOTALL,
    ):
        try:
            payload = json.loads(html_lib.unescape(raw))
        except (json.JSONDecodeError, TypeError):
            continue
        if payload.get("@type") == "Dataset" and isinstance(payload.get("data"), list):
            datasets[payload.get("name", "")] = payload["data"]

    intelligence = datasets.get("Artificial Analysis Intelligence Index", [])
    if not intelligence:
        raise ValueError("Could not find Artificial Analysis JSON-LD model data")

    merged: dict[str, dict[str, Any]] = {}
    for item in intelligence:
        if item.get("detailsUrl"):
            merged[item["detailsUrl"]] = {
                "name": item.get("label"),
                "short_name": item.get("label"),
                "model_url": item["detailsUrl"],
                "intelligence_index": item.get("intelligenceIndex"),
            }

    dataset_fields = {
        "Speed": ("medianOutputSpeed", "median_output_speed"),
        "Output Speed": ("outputSpeed", "median_output_speed"),
        "Context Window": ("contextWindowTokens", "context_window_tokens"),
    }
    for dataset_name, (source_key, target_key) in dataset_fields.items():
        for item in datasets.get(dataset_name, []):
            row = merged.get(item.get("detailsUrl"))
            if row is not None:
                row[target_key] = item.get(source_key)

    for item in datasets.get("Pricing: Cache Hit, Input, and Output", []):
        row = merged.get(item.get("detailsUrl"))
        if row is None:
            continue
        pricing = {
            value.get("name"): value.get("value")
            for value in item.get("pricing", [])
            if isinstance(value, dict)
        }
        input_price = pricing.get("inputPrice")
        output_price = pricing.get("outputPrice")
        row["price_1m_input_tokens"] = input_price
        row["price_1m_output_tokens"] = output_price
        if input_price is not None and output_price is not None:
            row["price_1m_blended_3_to_1"] = (
                3 * float(input_price) + float(output_price)
            ) / 4

    for item in datasets.get("Model Size: Total and Active Parameters", []):
        row = merged.get(item.get("detailsUrl"))
        if row is None:
            continue
        passive = item.get("passiveParams") or 0
        active = item.get("activeParams") or 0
        row["parameters"] = float(passive) + float(active)

    for row in merged.values():
        vendor, color = artificial_analysis_vendor(row.get("name") or "")
        row["model_creators"] = {"name": vendor, "color": color}
        row["timescaleData"] = {
            "median_output_speed": row.pop("median_output_speed", None)
        }
        row["deleted"] = False
        row["deprecated"] = False
        row["_snapshot_only"] = True
    return list(merged.values())


def manifest_payloads(html: str) -> Iterator[Any]:
    decoder = json.JSONDecoder()
    flight_parts = []
    for match in re.finditer(r"self\.__next_f\.push\(", html):
        payload, _ = decoder.raw_decode(html[match.end():])
        if len(payload) == 2 and payload[0] == 1 and isinstance(payload[1], str):
            flight_parts.append(payload[1])
    flight = "".join(flight_parts)
    for match in re.finditer(r'"manifest"\s*:\s*', flight):
        manifest, _ = decoder.raw_decode(flight[match.end():])
        path = manifest["path"]
        if not path.startswith("/data/") or ".." in path:
            raise ValueError("Unexpected Artificial Analysis data path")
        response = requests.get(
            f"https://artificialanalysis.ai{path}", headers=HEADERS, timeout=30
        )
        response.raise_for_status()
        if manifest.get("key"):
            # Match the public page's browser loader: AES-GCM, then gzip, then JSON.
            key = bytes.fromhex(manifest["key"])
            nonce = hashlib.sha256(key).digest()[:12]
            decoded = AESGCM(key).decrypt(nonce, response.content, None)
            payload = json.loads(gzip.decompress(decoded))
        else:
            payload = response.json()
        yield payload


def fetch_models_from_manifest(html: str) -> list[dict[str, Any]] | None:
    for payload in manifest_payloads(html):
        if not isinstance(payload, dict) or "models" not in payload:
            continue
        if not isinstance(payload["models"], list) or not payload["models"]:
            raise ValueError("Artificial Analysis model dataset is empty or invalid")
        rows = []
        for model in payload["models"]:
            input_price = model.get("price1mInputTokens")
            output_price = model.get("price1mOutputTokens")
            rows.append({
                "name": model["name"],
                "short_name": model.get("shortName") or model["name"],
                "model_url": f"/models/{model['slug']}",
                "model_creators": model["creator"],
                "intelligence_index": model.get("intelligenceIndex"),
                "timescaleData": {
                    "median_output_speed": (model.get("headline") or {}).get(
                        "outputSpeed", (model.get("timescaleData") or {}).get("medianOutputSpeed")
                    )
                },
                "price_1m_input_tokens": input_price,
                "price_1m_output_tokens": output_price,
                "price_1m_blended_3_to_1": (
                    (3 * input_price + output_price) / 4
                    if input_price is not None and output_price is not None else None
                ),
                "release_date": model.get("releaseDate"),
                "release_name": (model.get("release") or {}).get("name"),
                "parameters": model.get("parameters"),
                "is_open_weights": model.get("isOpenWeights", False),
                "deleted": model.get("deleted", False),
                "deprecated": model.get("deprecated", False),
            })
        return rows
    return None


def fetch_models() -> tuple[list[dict[str, Any]], bool]:
    html = fetch_text(MODELS_URL)
    manifest_models = fetch_models_from_manifest(html)
    if manifest_models is not None:
        return manifest_models, True
    for marker in (
        '\\"models\\":[{\\"additional_text\\"',
        '\\"defaultData\\":[{\\"additional_text\\"',
    ):
        try:
            return decode_embedded_array(html, marker), True
        except ValueError:
            continue
    return fetch_models_from_json_ld(html), False


def upsert_api_rows(data: dict[str, Any]) -> None:
    glm_input, glm_cached, glm_output = parse_together_model_prices(TOGETHER_GLM_URL)

    rows = [
        row
        for row in data.get("api_pricing", [])
        if row.get("vendor") != "Meta / Llama via Together AI"
    ]

    glm_row = {
        "vendor": "Together AI / Z AI",
        "product": "GLM-5.3",
        "unit": "USD per 1M tokens",
        "input_display": format_usd(glm_input),
        "input_value": glm_input,
        "cached_input_display": format_usd(glm_cached),
        "cached_input_value": glm_cached,
        "output_display": format_usd(glm_output),
        "output_value": glm_output,
        "notes": "Together AI's public serverless price for Z AI's GLM-5.3, released August 13, 2026 with a 1M-token context window. These are Together's rates, not Z AI's direct API rates.",
        "official_link": TOGETHER_GLM_URL,
        "source_label": "Together AI GLM-5.3 pricing",
    }
    def replace_or_insert(after_key: tuple[str, str], new_row: dict[str, Any]) -> None:
        key = (new_row["vendor"], new_row["product"])
        rows[:] = [
            row for row in rows if (row.get("vendor"), row.get("product")) != key
        ]
        try:
            index = next(
                i
                for i, row in enumerate(rows)
                if (row.get("vendor"), row.get("product")) == after_key
            )
            rows.insert(index + 1, new_row)
        except StopIteration:
            rows.append(new_row)

    rows[:] = [
        row
        for row in rows
        if not (row.get("vendor") == "Together AI / Z AI"
                and row.get("product") in ("GLM-5", "GLM-5.2"))
    ]

    qwen_anchor = next(((row["vendor"], row["product"]) for row in reversed(rows)
                        if row.get("vendor") == "Qwen / Alibaba Cloud"), ("", ""))
    replace_or_insert(qwen_anchor, glm_row)
    data["api_pricing"] = rows

    history = data.setdefault("history_series", {})
    history.pop("meta_llama_together", None)

    def maybe_append_point(
        key: str,
        label: str,
        source: str,
        note: str,
        model: str,
        input_miss: float | None,
        input_hit: float | None,
        output: float | None,
    ) -> None:
        series = history.setdefault(
            key,
            {
                "label": label,
                "currency": "USD per 1M tokens",
                "note": note,
                "points": [],
            },
        )
        series["label"] = label
        series["currency"] = "USD per 1M tokens"
        series["note"] = note
        points = list(series.get("points", []))
        latest = points[-1] if points else None
        snapshot = {
            "date": now_utc().date().isoformat(),
            "model": model,
            "input_miss": input_miss,
            "input_hit": input_hit,
            "output": output,
            "source": source,
        }
        if latest and all(latest.get(field) == snapshot[field] for field in ("model", "input_miss", "input_hit", "output", "source")):
            return
        points.append(snapshot)
        series["points"] = points

    maybe_append_point(
        key="together_glm",
        label="Together AI / GLM-5.3",
        source=TOGETHER_GLM_URL,
        note="Together AI's public GLM model prices. This history line grows when the tracked model or price changes.",
        model="GLM-5.3",
        input_miss=glm_input,
        input_hit=glm_cached,
        output=glm_output,
    )


def build_benchmark_snapshot(models: list[dict[str, Any]]) -> dict[str, Any]:
    ranked_models = sorted(
        [
            model
            for model in models
            if model.get("intelligence_index") is not None
            and not model.get("deleted")
            and not model.get("deprecated")
        ],
        key=lambda item: float(item["intelligence_index"]),
        reverse=True,
    )[:10]

    vendor_labels = {
        "Alibaba": "Qwen / Alibaba",
    }

    return {
        "note": "Top 10 non-deprecated model/reasoning configurations by Artificial Analysis Intelligence Index. Scores, speeds and prices are from the same dated snapshot; benchmark versions can change, so scores are not necessarily comparable with older snapshots. Missing values remain unavailable. Blended prices use uncached input/output tokens in a 3:1 ratio, not AA's cache-weighted mix.",
        "source_url": MODELS_URL,
        "source_label": "Artificial Analysis models leaderboard",
        "generated_at_pretty": pretty_date(now_utc()),
        "models": [
            {
                "vendor": vendor_labels.get(
                    model["model_creators"]["name"], model["model_creators"]["name"]
                ),
                "model": model["name"],
                "short_label": model["short_name"],
                "intelligence": round_or_none(model.get("intelligence_index")),
                "speed_tps": round_or_none(
                    (model.get("timescaleData") or {}).get("median_output_speed")
                ),
                "blended_price": round_or_none(
                    model.get("price_1m_blended_3_to_1")
                    if model.get("price_1m_blended_3_to_1") is not None
                    else model.get("price_1m_blended_0_3_1"),
                    4,
                ),
                "input_price": round_or_none(model.get("price_1m_input_tokens"), 4),
                "output_price": round_or_none(model.get("price_1m_output_tokens"), 4),
                "detail_url": f"https://artificialanalysis.ai{model['model_url']}",
                "detail_label": "Model details",
                "color": model["model_creators"].get("color") or "#1d4ed8",
            }
            for model in ranked_models
        ],
    }


def build_scale_price_frontier(models: list[dict[str, Any]]) -> dict[str, Any]:
    def valid_model(model: dict[str, Any]) -> bool:
        return (
            bool(model.get("release_date"))
            and not model.get("deleted")
            and not model.get("deprecated")
        )

    def model_url(model: dict[str, Any]) -> str:
        return f"https://artificialanalysis.ai{model['model_url']}"

    def build_milestones(
        seed_key: str,
        value_key: str,
        minimum: float,
        digits: int,
        open_weights_only: bool = False,
        annual: bool = False,
    ) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = copy.deepcopy(FRONTIER_SEED_ROWS[seed_key])
        seen: set[tuple[str, str, float]] = set()
        for row in rows:
            seen.add((row["date"], row["short_label"], float(row["value"])))
        for model in models:
            value = model.get(value_key)
            if value is None or not valid_model(model):
                continue
            if open_weights_only and not model.get("is_open_weights"):
                continue
            numeric = float(value)
            if numeric < minimum:
                continue
            # API launch dates can precede weight availability; prefer verified releases.
            if open_weights_only and any(
                (model.get("release_name") or model["short_name"]) == seed["model"]
                and numeric == seed["value"]
                for seed in FRONTIER_SEED_ROWS[seed_key]
            ):
                continue
            key = (model["release_date"], model["short_name"], numeric)
            if key in seen:
                continue
            seen.add(key)
            rows.append(
                {
                    "date": model["release_date"],
                    "vendor": model["model_creators"]["name"],
                    "model": model["name"],
                    "short_label": model["short_name"],
                    "value": round(numeric, digits),
                    "detail_url": model_url(model),
                    "source_url": model_url(model),
                    "source_label": "Artificial Analysis model details",
                    "detail_label": "Model details",
                }
            )

        rows.sort(key=lambda item: (item["date"], item["value"], item["short_label"]))
        if annual:
            yearly_rows: list[dict[str, Any]] = []
            start_year = int(FRONTIER_START_DATE[:4])
            end_year = int(FRONTIER_END_DATE[:4])
            for year in range(start_year, end_year + 1):
                year_end = min(f"{year}-12-31", now_utc().date().isoformat())
                if int(year_end[:4]) < year:
                    break
                candidates = [row for row in rows if row["date"] <= year_end]
                if not candidates:
                    continue
                best_value = max(row["value"] for row in candidates)
                best = min(
                    [row for row in candidates if row["value"] == best_value],
                    key=lambda item: item["date"],
                )
                yearly = copy.deepcopy(best)
                if best["date"][:4] != str(year):
                    yearly["date"] = year_end
                    yearly["carried_forward"] = True
                yearly["year"] = year
                yearly_rows.append(yearly)
            return yearly_rows

        best = float("-inf")
        milestones: list[dict[str, Any]] = []
        for row in rows:
            if row["value"] > best:
                best = row["value"]
                milestones.append(row)
        return milestones

    return {
        "note": "Lines start in 2021 and combine curated source-backed historical records with the latest Artificial Analysis model metadata. Model size tracks the largest open-weight/open-access LLM by total disclosed parameters for each year, so sparse MoE and dense models are not quality-equivalent. Output-token price uses public USD text-token API prices and excludes tool-call, image, audio, video, and subscription pricing.",
        "source_url": MODELS_URL,
        "source_label": "Artificial Analysis models",
        "generated_at_pretty": pretty_date(now_utc()),
        "start_date": FRONTIER_START_DATE,
        "end_date": FRONTIER_END_DATE,
        "default_metric": "model_size",
        "metrics": {
            "model_size": {
                "label": "Largest open-weight LLM size",
                "description": "Largest reviewed open-weight/open-access LLM size by year, measured in total disclosed parameters.",
                "y_label": "Parameters",
                "unit": "B parameters",
                "value_format": "parameters",
                "rows": build_milestones(
                    "model_size",
                    "parameters",
                    minimum=100,
                    digits=3,
                    open_weights_only=True,
                    annual=True,
                ),
            },
            "output_price": {
                "label": "Most expensive output token",
                "description": "Highest reviewed public text-output token price by year since 2021.",
                "y_label": "Output price",
                "unit": "USD per 1M output tokens",
                "value_format": "usd",
                "rows": build_milestones(
                    "output_price",
                    "price_1m_output_tokens",
                    minimum=0.0001,
                    digits=4,
                    annual=True,
                ),
            },
        },
    }


def fetch_provider_rows() -> tuple[list[dict[str, Any]], bool]:
    html = fetch_text(PROVIDERS_URL)
    for payload in manifest_payloads(html):
        if isinstance(payload, list) and payload and all(
            isinstance(row, dict) and isinstance(row.get("host"), dict)
            and isinstance(row.get("model"), dict) and "pricing" in row
            for row in payload
        ):
            return payload, True
    try:
        return decode_embedded_array(html, '\\"hostsModels\\":[{\\"id\\"'), False
    except ValueError:
        for marker in (
            '\\"rows\\":[{\\"id\\"',
            '\\"rows\\":[{\\"label\\"',
        ):
            try:
                return decode_embedded_array(html, marker), True
            except ValueError:
                continue
    raise ValueError("Could not find embedded Artificial Analysis provider data")


def fill_missing_model_speeds(
    models: list[dict[str, Any]],
    host_models: list[dict[str, Any]],
    modern_schema: bool,
) -> None:
    if not modern_schema:
        return
    for model in models:
        timescale = model.get("timescaleData") or {}
        if timescale.get("median_output_speed") is not None:
            continue
        slug = str(model.get("model_url") or "").removeprefix("/models/")
        candidates = [
            row
            for row in host_models
            if isinstance(row.get("model"), dict)
            and isinstance(row.get("performance"), dict)
            and row["model"].get("slug") == slug
            and not row["model"].get("deprecated")
            and row["performance"].get("medianOutputTokensPerSecond")
            is not None
        ]
        if not candidates:
            continue
        vendor = str(model.get("model_creators", {}).get("name") or "").lower()
        first_party = [
            row
            for row in candidates
            if vendor
            and isinstance(row.get("host"), dict)
            and (
                vendor in str(row["host"].get("name") or "").lower()
                or str(row["host"].get("name") or "").lower() in vendor
            )
        ]
        selected = (first_party or candidates)[0]
        timescale["median_output_speed"] = selected["performance"][
            "medianOutputTokensPerSecond"
        ]
        model["timescaleData"] = timescale


def build_provider_leaderboard(
    host_models: list[dict[str, Any]], modern_schema: bool
) -> dict[str, Any]:
    valid_rows = [
        row
        for row in host_models
        if isinstance(row, dict)
        and isinstance(row.get("host"), dict)
        and isinstance(row.get("model"), dict)
        and not row.get("deleted")
        and not row["host"].get("deleted")
        and not row["model"].get("deleted")
        and not row["model"].get("deprecated")
    ]

    def intelligence(row: dict[str, Any]) -> Any:
        return row["model"].get(
            "intelligenceIndex" if modern_schema else "intelligence_index"
        )

    def blended_price(row: dict[str, Any]) -> Any:
        if modern_schema:
            pricing = row.get("pricing")
            if not isinstance(pricing, dict):
                return None
            input_price = pricing.get("price1mInputTokens")
            output_price = pricing.get("price1mOutputTokens")
            if input_price is None or output_price is None:
                return None
            return (3 * float(input_price) + float(output_price)) / 4
        return (
            row.get("price_1m_blended_3_to_1")
            if row.get("price_1m_blended_3_to_1") is not None
            else row.get("price_1m_blended_0_3_1")
        )

    def latency(row: dict[str, Any]) -> Any:
        if modern_schema:
            performance = row.get("performance")
            if not isinstance(performance, dict):
                return None
            return performance.get("timeToFirstAnswerToken",
                                   performance.get("medianTimeToFirstAnswerTokenSeconds"))
        return (row.get("timescaleData") or {}).get("median_time_to_first_chunk")

    def context_window(row: dict[str, Any]) -> Any:
        if modern_schema:
            features = row.get("features")
            if not isinstance(features, dict):
                return None
            return features.get("contextWindowTokens")
        return row.get("context_window_tokens")

    def model_label(row: dict[str, Any]) -> str:
        if modern_schema:
            return row.get("label") or row["model"].get("slug", "Unknown")
        return row["model"]["short_name"]

    def detail_url(row: dict[str, Any]) -> str:
        if modern_schema:
            return f"https://artificialanalysis.ai/providers/{row['host']['slug']}"
        return f"https://artificialanalysis.ai{row['hosts_url']}"

    metrics = {
        "intelligence": {
            "label": "Intelligence Index",
            "description": "Higher is better. Ranked by each provider's strongest currently benchmarked endpoint.",
            "higher_is_better": True,
            "extractor": intelligence,
        },
        "price": {
            "label": "Blended price",
            "description": "Lower is better. Ranked by the provider's lowest currently benchmarked blended USD price (3:1 input/output mix).",
            "higher_is_better": False,
            "extractor": blended_price,
        },
        "latency": {
            "label": "Latency",
            "description": "Lower is better. Ranked by median time to first answer token for the provider's fastest currently benchmarked endpoint.",
            "higher_is_better": False,
            "extractor": latency,
        },
        "context_window": {
            "label": "Context window",
            "description": "Higher is better. Ranked by the provider's largest currently benchmarked context window.",
            "higher_is_better": True,
            "extractor": context_window,
        },
    }

    metric_payloads: dict[str, Any] = {}
    for key, metric in metrics.items():
        best_by_provider: dict[str, tuple[float, dict[str, Any]]] = {}
        for row in valid_rows:
            value = metric["extractor"](row)
            if value is None:
                continue
            provider = row["host"]["name"]
            current = best_by_provider.get(provider)
            numeric = float(value)
            if current is None:
                best_by_provider[provider] = (numeric, row)
                continue
            current_value = current[0]
            if metric["higher_is_better"] and numeric > current_value:
                best_by_provider[provider] = (numeric, row)
            elif not metric["higher_is_better"] and numeric < current_value:
                best_by_provider[provider] = (numeric, row)

        ranked = sorted(
            best_by_provider.values(),
            key=lambda item: item[0],
            reverse=metric["higher_is_better"],
        )[:25]
        metric_payloads[key] = {
            "label": metric["label"],
            "description": metric["description"],
            "higher_is_better": metric["higher_is_better"],
            "rows": [
                {
                    "rank": rank,
                    "provider": row["host"]["name"],
                    "model": model_label(row),
                    "value": round_or_none(value, 6),
                    "detail_url": detail_url(row),
                    "detail_label": "Provider details",
                }
                for rank, (value, row) in enumerate(ranked, start=1)
            ],
        }

    return {
        "default_metric": "intelligence",
        "generated_at_pretty": pretty_date(now_utc()),
        "source_url": PROVIDERS_URL,
        "source_label": "Artificial Analysis provider leaderboard",
        "note": "Each provider rank uses that provider's best currently benchmarked endpoint for the selected metric, so the representative model can change across metrics.",
        "metrics": metric_payloads,
    }


def strip_generated_dates(payload: dict[str, Any]) -> dict[str, Any]:
    clone = copy.deepcopy(payload)
    for key in ("generated_at", "generated_at_pretty", "generated_at_iso"):
        clone.pop(key, None)
    if isinstance(clone.get("benchmark_snapshot"), dict):
        clone["benchmark_snapshot"].pop("generated_at_pretty", None)
    if isinstance(clone.get("provider_leaderboard"), dict):
        clone["provider_leaderboard"].pop("generated_at_pretty", None)
    if isinstance(clone.get("scale_price_frontier"), dict):
        clone["scale_price_frontier"].pop("generated_at_pretty", None)
    return clone


def main() -> None:
    current = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    updated = copy.deepcopy(current)

    updated["summary_note"] = (
        "This tracker loads the latest repo snapshot. The button below checks GitHub "
        "for a newer snapshot at most once per day in this browser; official pricing "
        "pages can still change between repo refreshes."
    )

    models, _has_full_model_metadata = fetch_models()
    host_models, modern_provider_schema = fetch_provider_rows()
    fill_missing_model_speeds(models, host_models, modern_provider_schema)

    upsert_api_rows(updated)
    updated["benchmark_snapshot"] = build_benchmark_snapshot(models)
    updated["scale_price_frontier"] = build_scale_price_frontier(models)
    updated["provider_leaderboard"] = build_provider_leaderboard(
        host_models, modern_provider_schema
    )

    if strip_generated_dates(updated) != strip_generated_dates(current):
        stamp = now_utc()
        updated["generated_at"] = stamp.date().isoformat()
        updated["generated_at_pretty"] = pretty_date(stamp)
        updated["generated_at_iso"] = stamp.replace(microsecond=0).isoformat()
        updated["benchmark_snapshot"]["generated_at_pretty"] = pretty_date(stamp)
        updated["scale_price_frontier"]["generated_at_pretty"] = pretty_date(stamp)
        updated["provider_leaderboard"]["generated_at_pretty"] = pretty_date(stamp)
    else:
        updated["generated_at"] = current.get("generated_at")
        updated["generated_at_pretty"] = current.get("generated_at_pretty")
        updated["generated_at_iso"] = current.get("generated_at_iso")
        updated["benchmark_snapshot"]["generated_at_pretty"] = current.get(
            "benchmark_snapshot", {}
        ).get("generated_at_pretty", current.get("generated_at_pretty"))
        updated["scale_price_frontier"]["generated_at_pretty"] = current.get(
            "scale_price_frontier", {}
        ).get("generated_at_pretty", current.get("generated_at_pretty"))
        updated["provider_leaderboard"]["generated_at_pretty"] = current.get(
            "provider_leaderboard", {}
        ).get("generated_at_pretty", current.get("generated_at_pretty"))

    DATA_PATH.write_text(
        json.dumps(updated, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"Refreshed {DATA_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
