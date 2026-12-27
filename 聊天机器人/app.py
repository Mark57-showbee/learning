# -*- coding: utf-8 -*-
"""AI 聊天机器人后端：Flask 静态托管 + 流式转发 DeepSeek。"""
import json
import os

import requests
from flask import Flask, Response, request, send_from_directory
from flask_cors import CORS

import config

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")

app = Flask(__name__, static_folder=STATIC_DIR, static_url_path="/static")
CORS(app)


@app.route("/")
def index():
    return send_from_directory(STATIC_DIR, "index.html")


@app.route("/api/health")
def health():
    return {"status": "ok", "model": config.MODEL}


def _sse(payload: str) -> str:
    """把一条文本包装成 SSE 的 data 帧。"""
    return f"data: {payload}\n\n"


@app.route("/api/chat", methods=["POST"])
def chat():
    data = request.get_json(silent=True) or {}
    messages = data.get("messages", [])
    if not messages:
        return {"error": "messages 不能为空"}, 400

    def generate():
        payload = {
            "model": config.MODEL,
            "messages": messages,
            "stream": True,
            "temperature": 0.7,
        }
        headers = {
            "Authorization": f"Bearer {config.API_KEY}",
            "Content-Type": "application/json",
        }
        try:
            resp = requests.post(
                config.API_URL,
                json=payload,
                headers=headers,
                stream=True,
                timeout=60,
            )
            if resp.status_code != 200:
                err = f"DeepSeek 返回错误 {resp.status_code}: {resp.text[:300]}"
                yield _sse(json.dumps({"error": err}, ensure_ascii=False))
                return

            for raw in resp.iter_lines(decode_unicode=True):
                if not raw:
                    continue
                if raw.startswith("data: "):
                    chunk = raw[6:].strip()
                    if chunk == "[DONE]":
                        yield _sse("[DONE]")
                        break
                    yield _sse(chunk)
        except Exception as exc:  # noqa: BLE001
            yield _sse(json.dumps({"error": str(exc)}, ensure_ascii=False))

    return Response(
        generate(),
        mimetype="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False, threaded=True)
