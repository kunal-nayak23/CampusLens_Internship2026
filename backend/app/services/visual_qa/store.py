"""Database + file storage for Visual Q&A conversations."""
import hashlib
import uuid
from pathlib import Path

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.models import QAMessage, QASession, Upload, User
from app.schemas.qa import AnswerPayload, AskResponse, ImageRef, QAMessageOut, QASessionDetail, QASessionOut
from app.services.image_service import PreparedImage
from app.services.ownership import visible_sessions
from app.services.visual_qa.prompts import Turn
from app.services.visual_qa.service import QAResult

HISTORY_MESSAGES = 6        # last 3 question/answer pairs are sent as context
MAX_MESSAGES_PER_SESSION = 40
TITLE_CHARS = 60


def ensure_room(session: QASession) -> None:
    if len(session.messages) >= MAX_MESSAGES_PER_SESSION:
        raise AppError(422, "session_full", "This conversation is full. Please start a new conversation.")


def history_for_prompt(session: QASession) -> list[Turn]:
    recent = session.messages[-HISTORY_MESSAGES:]
    turns: list[Turn] = []
    for m in recent:
        text = m.text
        if m.role == "assistant" and isinstance(m.payload, dict):
            vtext = m.payload.get("visible_text") or []
            if vtext:
                vt = "; ".join(str(v) for v in vtext[:4])[:220]
                if vt and vt.lower() not in text.lower():
                    text = f"{text} [Visible text from earlier photo: {vt}]"
        turns.append(Turn(m.role, text))
    return turns


def _ids(m: QAMessage) -> list[str]:
    ids = list(m.image_ids or [])
    if m.image_id and m.image_id not in ids:
        ids.insert(0, m.image_id)
    return ids


def active_images(db: Session, settings: Settings, session: QASession) -> list[PreparedImage]:
    """The most recent photo(s) in the conversation (reloaded from disk for follow-up questions)."""
    for m in reversed(session.messages):
        if m.role == "user" and _ids(m):
            out = []
            for i in _ids(m):
                up = db.get(Upload, i)
                path = settings.upload_path / up.stored_filename if up else None
                if up and path.is_file():
                    out.append(PreparedImage(path.read_bytes(), up.mime_type, up.width, up.height, up.size_bytes,
                                             up.original_filename))
            if out:
                return out
    return []


def active_image(db: Session, settings: Settings, session: QASession) -> PreparedImage | None:
    imgs = active_images(db, settings, session)
    return imgs[0] if imgs else None


def _refs(m: QAMessage, images: dict[str, Upload]) -> list[ImageRef]:
    return [ImageRef(id=up.id, width=up.width, height=up.height) for up in (images.get(i) for i in _ids(m)) if up]


def message_out(m: QAMessage, images: dict[str, Upload]) -> QAMessageOut:
    refs = _refs(m, images)
    return QAMessageOut(
        id=m.id, role=m.role, text=m.text, image=refs[0] if refs else None, images=refs,
        answer=AnswerPayload(**m.payload) if m.payload else None,
        model=m.model, latency_ms=m.latency_ms, created_at=m.created_at,
    )


def _images_for(db: Session, messages: list[QAMessage]) -> dict[str, Upload]:
    ids = [i for m in messages for i in _ids(m)]
    if not ids:
        return {}
    return {u.id: u for u in db.scalars(select(Upload).where(Upload.id.in_(ids)))}


def session_out(db: Session, session: QASession) -> QASessionOut:
    thumb = next((_ids(m)[0] for m in session.messages if _ids(m)), None)
    return QASessionOut(id=session.id, title=session.title, created_at=session.created_at,
                        updated_at=session.updated_at, message_count=len(session.messages),
                        thumbnail_image_id=thumb)


def session_detail(db: Session, session: QASession) -> QASessionDetail:
    images = _images_for(db, session.messages)
    base = session_out(db, session)
    return QASessionDetail(**base.model_dump(), messages=[message_out(m, images) for m in session.messages])


def list_sessions(db: Session, limit: int, q: str = "", *, user: User) -> list[QASessionOut]:
    stmt = select(QASession).where(visible_sessions(user))
    if q.strip():
        like = f"%{q.strip()}%"
        matching = select(QAMessage.session_id).where(QAMessage.text.ilike(like))
        stmt = stmt.where(or_(QASession.title.ilike(like), QASession.id.in_(matching)))
    rows = db.scalars(stmt.order_by(QASession.updated_at.desc()).limit(limit)).all()
    return [session_out(db, s) for s in rows]


def count_sessions(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(QASession)) or 0


def save_turn(
    db: Session,
    settings: Settings,
    session: QASession | None,
    question: str,
    new_images: list[PreparedImage] | PreparedImage | None,
    result: QAResult,
    *,
    user: User,
) -> AskResponse:
    """Persist one question + answer atomically (nothing is saved if anything fails)."""
    if isinstance(new_images, PreparedImage):
        new_images = [new_images]
    new_images = list(new_images or [])
    written: list[Path] = []
    try:
        if session is None:
            session = QASession(
                id=str(uuid.uuid4()),
                title=" ".join(question.split())[:TITLE_CHARS],
                user_id=user.id,
            )
            db.add(session)

        uploads = []
        settings.upload_path.mkdir(parents=True, exist_ok=True)
        for pos, new_image in enumerate(new_images):
            upload_id = str(uuid.uuid4())
            ext = ".png" if new_image.mime_type == "image/png" else ".jpg"
            stored = f"{upload_id}{ext}"
            path = settings.upload_path / stored
            path.write_bytes(new_image.data)
            written.append(path)
            upload = Upload(
                id=upload_id, user_id=user.id, position=pos, label="visual_qa",
                original_filename=Path(new_image.filename).name[:200] or "photo",
                stored_filename=stored, mime_type=new_image.mime_type,
                size_bytes=len(new_image.data), width=new_image.width, height=new_image.height,
                sha256=hashlib.sha256(new_image.data).hexdigest(),
            )
            db.add(upload)
            uploads.append(upload)
        db.flush()

        ids = [u.id for u in uploads]
        user_msg = QAMessage(session=session, role="user", text=question, image_id=ids[0] if ids else None,
                             image_ids=ids or None)
        assistant_msg = QAMessage(session=session, role="assistant", text=result.payload.answer,
                                  payload=result.payload.model_dump(), model=result.model,
                                  latency_ms=result.latency_ms)
        db.add_all([user_msg, assistant_msg])
        db.commit()
    except Exception:
        db.rollback()
        for p in written:
            p.unlink(missing_ok=True)
        raise

    db.refresh(session)
    images = _images_for(db, [user_msg, assistant_msg])
    return AskResponse(session=session_out(db, session),
                       user_message=message_out(user_msg, images),
                       assistant_message=message_out(assistant_msg, images))


def delete_session(db: Session, settings: Settings, session: QASession) -> None:
    image_ids = [i for m in session.messages for i in _ids(m)]
    uploads = [u for u in (db.get(Upload, i) for i in image_ids) if u]
    paths = [settings.upload_path / u.stored_filename for u in uploads]
    db.delete(session)
    db.flush()
    for u in uploads:
        db.delete(u)
    db.commit()
    for p in paths:
        p.unlink(missing_ok=True)
