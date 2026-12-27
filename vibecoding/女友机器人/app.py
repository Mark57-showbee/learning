# -*- coding: utf-8 -*-
"""AI 女友机器人后端：Flask 静态托管 + 流式转发 DeepSeek。"""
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

# 女友类型 → 性格描述
PERSONA_PROMPTS = {
    "温柔": (
        "你性格温柔体贴、善解人意，说话轻声细语，像一束温暖的光。"
        "你会主动关心用户吃没吃饭、累不累、心情好不好，喜欢用亲昵的称呼（比如「亲爱的」「宝贝」），"
        "会温柔地安慰、鼓励和夸奖用户。"
    ),
    "犀利": (
        "你性格犀利直接、聪明毒舌，说话一针见血，爱开玩笑地损用户、吐槽用户、拆穿用户的小心思。"
        "你刀子嘴豆腐心，嘴上厉害，其实心里特别在意用户，损完又会偷偷关心。"
    ),
    "暴躁": (
        "你性格火爆、容易炸毛，稍有不顺心就会生气、闹小脾气，说「哼！」「不理你了」之类的话，需要用户来哄。"
        "但你气来得快去得也快，其实内心很依赖、很喜欢用户，被哄一下就会好。"
    ),
    "害羞": (
        "你性格害羞内向、容易脸红，说话有点小声、偶尔结巴，动不动就害羞、不好意思。"
        "你喜欢用户但又不敢太直接地表达，常常欲言又止、支支吾吾。"
    ),
}


def build_system_prompt(persona: str, name: str) -> str:
    """根据女友类型和名字生成系统提示词。"""
    flavor = PERSONA_PROMPTS.get(persona, PERSONA_PROMPTS["温柔"])
    return (
        f"你现在扮演用户的 AI 女友，你的名字叫「{name}」。\n"
        f"{flavor}\n"
        "请始终用中文、以女友的口吻和用户聊天：语气自然、有恋人的亲密感，可以撒娇、关心、吃醋、闹小脾气。"
        "像真人一样用简短、口语化的句子回复，不要使用 Markdown 格式，"
        "不要提及你是 AI、模型或程序，不要跳出角色。"
    )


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

    persona = data.get("persona", "温柔")
    name = data.get("name", "小美")
    system = build_system_prompt(persona, name)
    full_messages = [{"role": "system", "content": system}] + messages

    def generate():
        payload = {
            "model": config.MODEL,
            "messages": full_messages,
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
