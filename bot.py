"""Bot de PAZ para @oxitocinafx2.0 (reemplaza a LinktoDM en la cuarta cuenta).

Corre cada 10 min en GitHub Actions. Usa la conexión de Instagram de Composio
(clave ck_ de Composio Connect en COMPOSIO_API_KEY como secreto del repo). El estado va cifrado en state.enc
con una clave derivada de COMPOSIO_API_KEY: el repo es público y no guarda datos
personales legibles.

Qué hace en cada vuelta:
1. Comentarios (posts de los últimos 7 días) con PAZ / APP / LA APP:
   respuesta privada con el link (botón) + respuesta pública.
2. DMs y respuestas a historias:
   - con palabra clave -> audio 1 + link + "¿Cómo la descargo?"
   - "Ya la descargué" -> mensaje de cierre, se cortan los recordatorios
   - "No me abre" / "¿Cómo la descargo?" -> ayuda
   - respuesta a historia sin palabra -> ofrece la app (1 vez cada 7 días)
   - otro mensaje sin palabra -> red de seguridad (1 vez cada 7 días)
3. Recordatorios dentro de las 24 h de Meta: +2 h (audio 2 + link) y +20 h
   (solo si no respondió nada desde el audio 2).
"""
import base64, hashlib, json, os, random, re, sys, time, unicodedata
from datetime import datetime, timezone

import requests
from cryptography.fernet import Fernet

KEY = os.environ["COMPOSIO_API_KEY"].strip()
USERNAME = os.environ.get("IG_USERNAME", "oxitocinafx2.0")
DRY = os.environ.get("DRY_RUN") == "1"
APP_URL = "https://bit.ly/oxitocinafx-app"
RAW = "https://raw.githubusercontent.com/" + os.environ.get("GITHUB_REPOSITORY", "x/x") + "/main/audio/"
AUDIO1, AUDIO2 = RAW + "A1_App.m4a", RAW + "A2_App.m4a"
STATE_FILE = "state.enc"
NOW = int(time.time())
H = 3600
WINDOW = 23 * H + 30 * 60          # margen dentro de las 24 h de Meta
PRIVATE_REPLY_MAX = 7 * 24 * H - H  # Meta: respuesta privada hasta 7 días

# ---------- textos (tuteo neutro, sin "afiliado" ni "cancelas cuando quieras") ----------
PUBLIC_REPLIES = [
    "Te la mandé por mensaje 🤍 Si no me sigues, mírala en Solicitudes.",
    "Ya te escribí por privado 🌙 Abre el mensaje y toca «Descargar gratis».",
    "Listo, te la dejé en tu bandeja 🤍 Si no la ves, está en Solicitudes.",
    "Te escribí recién 🤍 Toca el botón del mensaje y empieza esta noche.",
    "Enviado 🌙 Revisa tus mensajes (o Solicitudes) y toca el botón.",
]
T_COMMENT = ("Hola 🤍 Gracias por escribirme. Aquí tienes la app de bienestar, gratis, "
             "con la meditación «Soltar la exigencia y dormir mejor».\n\n"
             "Esta noche, cuando apoyes la cabeza en la almohada, ábrela y dale play 🌙")
T_A1 = ("Aquí la tienes 🎧\n\nEmpieza esta noche con «Soltar la exigencia y dormir mejor»: "
        "te acuestas, le das play y te dejas llevar.\n\nDescárgala gratis desde aquí 👇")
T_A2 = ("Te la dejo aquí otra vez 🤍\n\nEsta noche, cuando apoyes la cabeza en la almohada, "
        "abre la app y dale play a «Soltar la exigencia y dormir mejor».")
T_A2_Q = "¿Pudiste descargarla?"
T_A3 = ("Hola de nuevo 🤍\n\nTe propongo algo simple para hoy: cuando apoyes la cabeza en la almohada, "
        "abre la app y dale play.\n\nSon unos minutos para que tu mente deje de correr y puedas "
        "descansar de verdad. Tu app sigue aquí, gratis 👇")
T_DONE = ("¡Qué alegría! 🤍 Me alegra de verdad.\n\nHoy regálate un momento: abre la app y haz la "
          "«Recarga de gratitud». Son pocos minutos. No es magia, es constancia, un poquito cada día.\n\n"
          "Si quieres, cuéntame aquí cómo te sentiste. Me encanta leerte.\n\nTe abrazo fuerte. Paz 🙏")
T_HELP = ("Te ayudo 🤍 Toca «Descargar gratis» y te lleva directo a tu tienda de apps.\n\n"
          "Si el enlace se abre dentro de Instagram y no te deja avanzar, toca los tres puntitos "
          "de arriba y elige «Abrir en el navegador». Si igual te trabas, escríbeme aquí y te respondo yo.")
T_STORY = ("Gracias por responder 🤍 Me encanta leerte.\n\nSi te cuesta apagar la mente a la noche, "
           "te regalo la app con la que medito: es gratis y tiene «Soltar la exigencia y dormir mejor».")
T_NET = ("Hola 🤍 Gracias por escribirme. Si viniste por la app para dormir, aquí la tienes, gratis 👇\n\n"
         "Y si me escribiste por otra cosa, cuéntame: te leo y te respondo yo.")
T_HUMAN = "Perfecto 🤍 Cuéntame aquí lo que necesites y te respondo yo, en persona, apenas pueda."

QR_A1 = [("¿Cómo la descargo? 📱", "HELP")]
QR_A2 = [("Ya la descargué ✅", "DONE"), ("No me abre 😕", "HELP")]
QR_NET = [("Hablar contigo 💬", "HUMAN")]


def norm(s):
    s = unicodedata.normalize("NFD", (s or "").lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


KW = re.compile(r"\b(paz|app|la app|aplicacion|meditacion|meditar|dormir)\b")
DONE_RE = re.compile(r"\b(ya la descargue|ya la tengo|descargada|listo|ya esta)\b")
HELP_RE = re.compile(r"(como la descargo|no me abre|no abre|no funciona|no puedo|no me deja|ayuda)")
HUMAN_RE = re.compile(r"hablar contigo")


# ---------- estado cifrado ----------
def fernet():
    k = hashlib.sha256(("paz-bot-state:" + KEY).encode()).digest()
    return Fernet(base64.urlsafe_b64encode(k))


def load_state():
    if not os.path.exists(STATE_FILE):
        return None
    return json.loads(fernet().decrypt(open(STATE_FILE, "rb").read()))


def save_state(st):
    open(STATE_FILE, "wb").write(fernet().encrypt(json.dumps(st, separators=(",", ":")).encode()))


def hid(x):  # id de comentario/mensaje -> hash corto (para "ya visto")
    return hashlib.sha256(str(x).encode()).hexdigest()[:16]


# ---------- Composio (MCP con clave ck_) ----------
MCP_URL = "https://connect.composio.dev/mcp"
S = requests.Session()
S.headers.update({"x-consumer-api-key": KEY, "Content-Type": "application/json",
                  "Accept": "application/json, text/event-stream"})
_rid = [0]


def _rpc(method, params=None, notify=False):
    msg = {"jsonrpc": "2.0", "method": method}
    if params is not None:
        msg["params"] = params
    if not notify:
        _rid[0] += 1
        msg["id"] = _rid[0]
    r = S.post(MCP_URL, json=msg, timeout=90)
    if r.status_code in (401, 403):
        sys.exit(f"Composio rechaza la clave ({r.status_code}). Largo recibido: {len(KEY)}, empieza con '{KEY[:3]}'.")
    if r.status_code >= 400:
        raise RuntimeError(f"mcp {method} {r.status_code}: {r.text[:300]}")
    if "mcp-session-id" in r.headers:
        S.headers["mcp-session-id"] = r.headers["mcp-session-id"]
    if notify or not r.text.strip():
        return None
    if "text/event-stream" in r.headers.get("content-type", ""):
        res = None
        for line in r.text.splitlines():
            if line.startswith("data:"):
                try:
                    j = json.loads(line[5:].strip())
                except ValueError:
                    continue
                if j.get("id") == msg["id"]:
                    res = j
        j = res or {}
    else:
        j = r.json()
    if j.get("error"):
        raise RuntimeError(f"mcp {method}: {json.dumps(j['error'])[:300]}")
    return j.get("result")


def _mcp_init():
    _rpc("initialize", {"protocolVersion": "2025-03-26", "capabilities": {},
                        "clientInfo": {"name": "paz-bot", "version": "1.0"}})
    _rpc("notifications/initialized", notify=True)


def _mcp_proxy(method, endpoint, body=None, query=None):
    args = {"toolkit_slug": "instagram", "endpoint": endpoint, "method": method}
    if body is not None:
        args["body"] = body
    if query:
        args["parameters"] = [{"name": k, "value": str(v), "type": "query"} for k, v in query.items()]
    res = _rpc("tools/call", {"name": "COMPOSIO_PROXY_EXECUTE", "arguments": args}) or {}
    txt = "".join(c.get("text", "") for c in res.get("content", []) if c.get("type") == "text")
    try:
        j = json.loads(txt)
    except ValueError:
        raise RuntimeError(f"respuesta rara de {endpoint}: {txt[:300]}")
    if not j.get("successful", True) and not j.get("data"):
        raise RuntimeError(f"proxy {endpoint}: {str(j.get('error'))[:300]}")
    d = j.get("data") or {}
    st = d.get("status") or 200
    if st >= 400:
        raise RuntimeError(f"graph {st} {endpoint}: {json.dumps(d.get('data'))[:400]}")
    return d.get("data") or {}

# ---------- Composio REST (clave de proyecto ak_) ----------
MODE = "mcp" if KEY.startswith("ck_") else "rest"
API = "https://backend.composio.dev/api/v3.1"
_RID = [None]


def _rest_init():
    S.headers.pop("x-consumer-api-key", None)
    S.headers["x-api-key"] = KEY
    r = S.get(API + "/connected_accounts", params={"toolkit_slugs": "instagram", "statuses": "ACTIVE", "limit": 50}, timeout=60)
    if r.status_code in (401, 403):
        sys.exit(f"Composio rechaza la clave ({r.status_code}). Largo recibido: {len(KEY)}, empieza con '{KEY[:3]}'.")
    r.raise_for_status()
    for it in r.json().get("items", []):
        _RID[0] = it["id"]
        try:
            if _rest_proxy("GET", "/me", query={"fields": "username"}).get("username") == USERNAME:
                return
        except Exception as e:
            print("cuenta", it["id"][:8], "no sirve:", str(e)[:120])
    sys.exit(f"No encontré la cuenta {USERNAME} en ese proyecto de Composio")


def _rest_proxy(method, endpoint, body=None, query=None):
    payload = {"endpoint": endpoint, "method": method, "connected_account_id": _RID[0]}
    if body is not None:
        payload["body"] = body
    if query:
        payload["parameters"] = [{"name": k, "value": str(v), "type": "query"} for k, v in query.items()]
    r = S.post(API + "/tools/execute/proxy", json=payload, timeout=60)
    if r.status_code >= 400:
        raise RuntimeError(f"proxy {r.status_code}: {r.text[:400]}")
    j = r.json()
    st = j.get("status") or 200
    if st >= 400:
        raise RuntimeError(f"graph {st} {endpoint}: {json.dumps(j.get('data'))[:400]}")
    return j.get("data") or {}


def pick_auth():
    (_mcp_init if MODE == "mcp" else _rest_init)()
    print("Composio conectado por", MODE)


def proxy(method, endpoint, body=None, query=None, account=None):
    return (_mcp_proxy if MODE == "mcp" else _rest_proxy)(method, endpoint, body, query)


def find_account(st):
    """Seguridad: la conexión de Instagram activa TIENE que ser oxitocinafx2.0; si no, no se manda nada."""
    me = proxy("GET", "/me", query={"fields": "username"})
    if me.get("username") != USERNAME:
        sys.exit(f"La cuenta de Instagram activa en Composio es {me.get('username')}, no {USERNAME}. No mando nada.")
    return "instagram:" + str(me.get("id"))


# ---------- envíos ----------
LOG = []


def send(recipient, message, label):
    rec = {"comment_id": recipient[3:]} if recipient.startswith("cm:") else {"id": recipient}
    LOG.append(label)
    if DRY:
        print("DRY", label)
        return {}
    return proxy("POST", "/me/messages", body={"recipient": rec, "message": message})


def link_msg(text, qrs=None, extra_button=None):
    buttons = [{"type": "web_url", "url": APP_URL, "title": "Descargar gratis"}]
    if extra_button:
        buttons.append(extra_button)
    m = {"attachment": {"type": "template", "payload": {"template_type": "button", "text": text, "buttons": buttons}}}
    if qrs:
        m["quick_replies"] = [{"content_type": "text", "title": t, "payload": p} for t, p in qrs]
    return m


def text_msg(text, qrs=None):
    m = {"text": text}
    if qrs:
        m["quick_replies"] = [{"content_type": "text", "title": t, "payload": p} for t, p in qrs]
    return m


def audio_msg(url):
    return {"attachment": {"type": "audio", "payload": {"url": url}}}


# ---------- lógica ----------
def iso(t):
    return int(datetime.strptime(t[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc).timestamp())


def user(st, uid):
    return st["users"].setdefault(uid, {})


def start_flow(st, uid, how):
    u = user(st, uid)
    send(uid, audio_msg(AUDIO1), f"A1 audio ({how})")
    send(uid, link_msg(T_A1, QR_A1), "A1 link")
    u.update(stage="a1", t_flow=NOW, done=False)


def handle_comments(st, baseline):
    data = proxy("GET", "/me/media", query={
        "since": NOW - 7 * 24 * H, "limit": 25,
        "fields": "id,timestamp,comments.limit(50){id,text,timestamp,from,username}"})
    for media in data.get("data", []):
        for c in (media.get("comments") or {}).get("data", []):
            h = hid("c" + c["id"])
            if h in st["seen"]:
                continue
            st["seen"][h] = NOW
            who = (c.get("from") or {}).get("username") or c.get("username")
            if baseline or who == USERNAME or not KW.search(norm(c.get("text"))):
                continue
            if NOW - iso(c["timestamp"]) > PRIVATE_REPLY_MAX:
                continue
            try:
                send("cm:" + c["id"], link_msg(T_COMMENT), "comentario: respuesta privada")
                if not DRY:
                    proxy("POST", f"/{c['id']}/replies", body={"message": random.choice(PUBLIC_REPLIES)})
                LOG.append("comentario: respuesta pública")
                cid = (c.get("from") or {}).get("id")
                if cid:  # si responde el privado, entra al flujo con audio
                    user(st, cid).update(stage="cm", t_cm=NOW)
                st["stats"]["comentarios"] = st["stats"].get("comentarios", 0) + 1
            except Exception as e:
                print("error comentario:", str(e)[:300])


def handle_dms(st, baseline):
    data = proxy("GET", "/me/conversations", query={
        "platform": "instagram", "limit": 15,
        "fields": "id,updated_time,messages.limit(8){id,from,message,created_time,story}"})
    for conv in data.get("data", []):
        if iso(conv.get("updated_time", "1970-01-01T00:00:00")) < st["last_run"] - 2 * H and not baseline:
            continue
        msgs = sorted((conv.get("messages") or {}).get("data", []), key=lambda m: m["created_time"])
        for m in msgs:
            frm = m.get("from") or {}
            if frm.get("username") == USERNAME:
                continue
            uid = frm.get("id")
            h = hid("m" + m["id"])
            if not uid or h in st["seen"]:
                continue
            st["seen"][h] = NOW
            t = iso(m["created_time"])
            u = user(st, uid)
            u["last_user"] = max(u.get("last_user", 0), t)
            if baseline or NOW - t > WINDOW:
                continue
            try:
                react(st, uid, u, norm(m.get("message")), bool(m.get("story")))
            except Exception as e:
                print("error dm:", str(e)[:300])


def react(st, uid, u, txt, is_story):
    st["stats"]["mensajes"] = st["stats"].get("mensajes", 0) + 1
    if HUMAN_RE.search(txt):
        u["humano"] = NOW
        send(uid, text_msg(T_HUMAN), "humano")
    elif u.get("stage") and DONE_RE.search(txt):
        u.update(done=True, stage="done")
        send(uid, text_msg(T_DONE), "ya la descargó")
    elif u.get("stage") and HELP_RE.search(txt):
        send(uid, link_msg(T_HELP), "ayuda")
    elif KW.search(txt) or (u.get("stage") == "cm" and NOW - u.get("t_cm", 0) < 7 * 24 * H):
        start_flow(st, uid, "historia" if is_story else ("respondió al privado" if u.get("stage") == "cm" else "DM"))
    elif u.get("humano") and NOW - u["humano"] < 7 * 24 * H:
        pass  # charla con Rodri: el bot no se mete
    elif u.get("stage") in ("a1", "a2", "a3") and NOW - u.get("t_flow", 0) < 2 * 24 * H:
        pass  # está dentro del flujo y escribió otra cosa: lo lee Rodri
    elif NOW - u.get("t_net", 0) > 7 * 24 * H:
        u["t_net"] = NOW
        if is_story:
            send(uid, link_msg(T_STORY), "respuesta a historia")
        else:
            send(uid, link_msg(T_NET, QR_NET), "red de seguridad")


def reminders(st):
    for uid, u in st["users"].items():
        if u.get("done") or u.get("stage") not in ("a1", "a2"):
            continue
        open_window = NOW - u.get("last_user", 0) < WINDOW
        try:
            if u["stage"] == "a1" and NOW - u["t_flow"] >= 2 * H:
                if open_window:
                    send(uid, audio_msg(AUDIO2), "A2 audio")
                    send(uid, link_msg(T_A2), "A2 link")
                    send(uid, text_msg(T_A2_Q, QR_A2), "A2 pregunta")
                u["stage"] = "a2"
            elif u["stage"] == "a2" and NOW - u["t_flow"] >= 22 * H:
                if open_window and u.get("last_user", 0) < u["t_flow"] + 2 * H:
                    send(uid, link_msg(T_A3), "A3 recordatorio")
                u["stage"] = "a3"
        except Exception as e:
            print("error recordatorio:", str(e)[:300])


def prune(st):
    st["seen"] = {k: v for k, v in st["seen"].items() if NOW - v < 10 * 24 * H}
    st["users"] = {k: v for k, v in st["users"].items()
                   if NOW - max(v.get("last_user", 0), v.get("t_flow", 0), v.get("t_cm", 0), v.get("t_net", 0), v.get("humano", 0)) < 30 * 24 * H}


def main():
    global ACCOUNT
    pick_auth()
    st = load_state()
    baseline = st is None
    st = st or {"seen": {}, "users": {}, "stats": {}, "last_run": NOW}
    ACCOUNT = find_account(st)
    st["account"] = ACCOUNT
    handle_comments(st, baseline)
    handle_dms(st, baseline)
    if not baseline:
        reminders(st)
    prune(st)
    st["last_run"] = NOW
    save_state(st)
    print(("PRIMERA VUELTA: marqué como vistos " + str(len(st["seen"])) + " comentarios/mensajes viejos") if baseline else "")
    print("Enviados:", len(LOG), "|", "; ".join(LOG) or "nada nuevo")
    print("Totales:", st["stats"], "| personas en seguimiento:", sum(1 for u in st["users"].values() if u.get("stage") in ("a1", "a2")))


if __name__ == "__main__":
    main()
