"""
企业微信 Claude 语音助手 - Render 云端版
"""
import asyncio, hashlib, json, logging, os, subprocess, time
from flask import Flask, request, Response
import requests

app = Flask(__name__)
logging.basicConfig(level=logging.INFO, format='%(asctime)s %(message)s')
log = logging.getLogger(__name__)

BOT_SECRET = os.environ.get("BOT_SECRET", "")
DEEPSEEK_API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")

from openai import OpenAI
ai_client = OpenAI(api_key=DEEPSEEK_API_KEY, base_url="https://api.deepseek.com")

def call_claude(text: str) -> str:
    try:
        r = ai_client.chat.completions.create(
            model="deepseek-chat",
            messages=[{"role": "user", "content": text}],
            max_tokens=2000
        )
        return r.choices[0].message.content.strip()
    except Exception as e:
        log.error(f"AI error: {e}")
        return "Sorry, I cannot answer right now."

def reply_to_wx(webhook_url: str, payload: dict):
    """回复企业微信消息"""
    if not webhook_url:
        log.error("No webhook_url")
        return
    try:
        r = requests.post(webhook_url, json=payload, timeout=10)
        log.info(f"Reply: {r.status_code}")
        return r.status_code == 200
    except Exception as e:
        log.error(f"Reply failed: {e}")
        return False

@app.route("/callback", methods=["GET"])
def verify():
    """企业微信回调 URL 验证"""
    signature = request.args.get("msg_signature", "")
    timestamp = request.args.get("timestamp", "")
    nonce = request.args.get("nonce", "")
    echostr = request.args.get("echostr", "")

    # SHA1(sort(token, timestamp, nonce, echostr))
    from urllib.parse import unquote
    echostr = unquote(echostr)
    tmp = sorted([BOT_SECRET, timestamp, nonce, echostr])
    s = hashlib.sha1("".join(tmp).encode()).hexdigest()

    if s == signature:
        log.info("URL verified OK")
        return Response(echostr)
    log.warning(f"Verify failed: sig={signature[:20]}... calc={s[:20]}...")
    return Response("fail", status=403)

@app.route("/callback", methods=["POST"])
def receive():
    """接收企业微信消息"""
    try:
        body = request.get_json(force=True)
        log.info(f"Msg: {json.dumps(body, ensure_ascii=False)[:300]}")
    except:
        return Response("OK")

    # 解密消息体（如果是加密模式）
    if "encrypt" in body:
        # 企业微信加密回调 - 先忽略，用明文模式
        log.warning("Encrypted message - need to configure plain mode")
        return Response("OK")

    msgtype = body.get("msgtype", body.get("MsgType", ""))
    webhook = body.get("webhook_url", body.get("WebhookUrl", ""))

    if msgtype == "text":
        text = body.get("text", {}).get("content", "") or body.get("Text", {}).get("Content", "")
        log.info(f"Text: {text}")
        reply_to_wx(webhook, {"msgtype": "text", "text": {"content": "Thinking..."}})
        ans = call_claude(text)
        reply_to_wx(webhook, {"msgtype": "text", "text": {"content": ans}})

    elif msgtype == "voice":
        reply_to_wx(webhook, {"msgtype": "text", "text": {"content": "Voice received! (voice processing coming soon)"}})

    else:
        log.info(f"Skip: {msgtype}")

    return Response("OK")

@app.route("/health")
def health():
    return {"status": "ok"}

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    log.info(f"Starting on port {port}")
    app.run(host="0.0.0.0", port=port)
