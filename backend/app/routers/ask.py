import json
from typing import Optional
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from ..texts import T
from pydantic import BaseModel, Field
from sqlmodel import Session, select
from ..db import engine
from ..models.tables import Chat, Message, Alert
from ..ai import agent

router = APIRouter(prefix="/ask", tags=["ask"])


def sse(gen):
    def run():
        try:
            for ev, data in gen:
                yield f"event: {ev}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"
        except Exception as e:  # friendly error instead of a broken stream
            agent.log.exception("stream failed")
            yield f"event: error\ndata: {json.dumps({'message': str(e)[:200]})}\n\n"
    return StreamingResponse(run(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


def msg_view(m: Message):
    return {"id": m.id, "role": m.role, "text": m.text, "lang": m.lang, "audio": [f"/api/audio/{f}" for f in json.loads(m.audio_paths_json)],
            "sources": json.loads(m.sources_json), "extra": json.loads(m.extra_json), "created_at": m.created_at}


class NewChat(BaseModel):
    alert_id: Optional[int] = None
    lang: Optional[str] = Field(default=None, pattern="^(ta|en)$")


@router.post("/chats")
def new_chat(body: NewChat = NewChat()):
    with Session(engine) as s:
        state = {}
        first = None
        if body.alert_id:
            a = s.get(Alert, body.alert_id)
            if a:
                d = json.loads(a.data_json)
                state["alert"] = {k: v for k, v in d.items() if k not in ("text",)} | {"text_en": d.get("text", {}).get("en"), "text_ta": d.get("text", {}).get("ta")}
                lang = body.lang or "ta"
                state["lang"] = lang
                first = d.get("text", {}).get(lang)
        c = Chat(state_json=json.dumps(state, ensure_ascii=False, default=str))
        s.add(c); s.commit(); s.refresh(c)
        if first:
            s.add(Message(chat_id=c.id, role="assistant", text=first, lang=state["lang"], extra_json=json.dumps({"alert": True})))
            s.commit()
        msgs = s.exec(select(Message).where(Message.chat_id == c.id)).all()
        return {"id": c.id, "messages": [msg_view(m) for m in msgs]}


@router.get("/chats")
def list_chats():
    """Past chats, newest first (title = the farmer's first question unless renamed)."""
    with Session(engine) as s:
        chats = s.exec(select(Chat).where(Chat.deleted == False).order_by(Chat.id.desc()).limit(100)).all()  # noqa: E712
        out = []
        for c in chats:
            ms = s.exec(select(Message).where(Message.chat_id == c.id).order_by(Message.id)).all()
            users = [m for m in ms if m.role == "user" and (m.text or "").strip()]
            if not users and not c.title:
                continue  # empty new chat: not listed
            title = c.title or users[0].text.strip()[:80]
            last = ms[-1].created_at if ms else c.created_at
            out.append({"id": c.id, "title": title, "updated_at": (c.updated_at or last), "count": len(ms)})
        out.sort(key=lambda x: x["updated_at"], reverse=True)
        return {"chats": out}


class ChatPatch(BaseModel):
    title: str = Field(min_length=1, max_length=80)


@router.patch("/chats/{cid}")
def rename_chat(cid: int, body: ChatPatch):
    with Session(engine) as s:
        c = s.get(Chat, cid)
        if not c or c.deleted:
            raise HTTPException(404, "chat not found")
        c.title = body.title.strip(); s.add(c); s.commit()
        return {"ok": True}


@router.delete("/chats/{cid}")
def delete_chat(cid: int):
    """Hidden from the list (kept in the database, so follow-ups and claims never break)."""
    with Session(engine) as s:
        c = s.get(Chat, cid)
        if not c:
            raise HTTPException(404, "chat not found")
        c.deleted = True; s.add(c); s.commit()
        return {"ok": True}


@router.get("/chats/{cid}")
def get_chat(cid: int):
    with Session(engine) as s:
        if not s.get(Chat, cid):
            raise HTTPException(404, "chat not found")
        return {"id": cid, "messages": [msg_view(m) for m in s.exec(select(Message).where(Message.chat_id == cid).order_by(Message.id))]}


class MsgIn(BaseModel):
    text: str = Field(default="", max_length=1000)
    image_id: Optional[int] = None
    spoke: bool = False
    unclear: bool = False  # speech the app was not sure about: Ask confirms once
    lang: Optional[str] = Field(default=None, pattern="^(ta|en)$")  # Round 4: the app's language setting (photo answers use it)


@router.post("/chats/{cid}/messages")
def post_message(cid: int, body: MsgIn):
    with Session(engine) as s:
        if not s.get(Chat, cid):
            raise HTTPException(404, "chat not found")
    if not body.text.strip() and not body.image_id:
        raise HTTPException(400, "empty message")
    return sse(agent.handle(cid, body.text.strip(), body.image_id, body.spoke, unclear=body.unclear, ui_lang=body.lang))


class ConfirmIn(BaseModel):
    ok: bool = True


@router.post("/readback/{mid}/confirm")
def confirm(mid: int, body: ConfirmIn = ConfirmIn()):
    with Session(engine) as s:
        m = s.get(Message, mid)
        if not m:
            raise HTTPException(404, "message not found")
        cid = m.chat_id
        extra = json.loads(m.extra_json); extra["readback_answer"] = "yes" if body.ok else "fix"
        m.extra_json = json.dumps(extra, ensure_ascii=False); s.add(m); s.commit()
    if body.ok:
        return sse(agent.handle(cid, "", confirm=True))

    def fix():
        st = agent.load(cid)
        lang = st.get("lang", "ta")
        q = T("bot.ask.fixWhat", lang)
        st["questions"] = max(0, st.get("questions", 0) - 1)
        st["awaiting"] = "fix"  # the next words correct the read-back (e.g. "2 acres, 10 litre")
        agent.save_state(cid, st)
        yield from agent.emit_text(q, None)
        yield ("done", {"message_id": agent.save_msg(cid, "assistant", q, lang)})
    return sse(fix())
