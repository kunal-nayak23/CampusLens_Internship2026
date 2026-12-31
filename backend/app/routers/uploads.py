from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.security import current_user
from app.db.session import get_db
from app.models import Upload, User
from app.services.ownership import can_view_upload

router = APIRouter(prefix="/uploads", tags=["uploads"])


@router.get("/{upload_id}/file")
def get_upload_file(upload_id: str, db: Session = Depends(get_db), settings: Settings = Depends(get_settings),
                    user: User = Depends(current_user)):
    """Serve a stored image or document to the person allowed to see it. `<img src>` works because the browser sends the
    session cookie; knowing an image id is not enough."""
    upload = db.get(Upload, upload_id)
    path = settings.upload_path / upload.stored_filename if upload else None
    if not upload or not can_view_upload(user, upload) or not path.is_file():
        raise AppError(404, "not_found", "That file does not exist.")
    # Images and PDFs open in the browser; other documents (DOCX, XLSX, text) are downloaded, never rendered.
    inline = upload.mime_type.startswith("image/") or upload.mime_type == "application/pdf"
    safe = upload.original_filename.encode("ascii", "replace").decode().replace('"', "'")
    return FileResponse(
        path,
        media_type=upload.mime_type,
        # no-store: a shared computer must not show one student's photos to the next person.
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
                 "Content-Disposition": f'{"inline" if inline else "attachment"}; filename="{safe}"'},
    )
