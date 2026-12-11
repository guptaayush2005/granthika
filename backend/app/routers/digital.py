from typing import Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models.core import User
from app.models.operations import DigitalResource
from app.utils.deps import STAFF_ROLES, get_optional_user, require_roles
from app.utils.security import ALLOWED_DOC_EXTENSIONS, save_validated_upload

router = APIRouter(prefix="/api/digital", tags=["Digital Library"])
settings = get_settings()


@router.get("")
def list_digital_resources(
    q: Optional[str] = None,
    resource_type: Optional[str] = None,
    current: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    query = db.query(DigitalResource).filter(DigitalResource.is_active == True)
    if q:
        like = f"%{q.strip()}%"
        query = query.filter(or_(DigitalResource.title.ilike(like), DigitalResource.author_names.ilike(like), DigitalResource.isbn_issn.ilike(like)))
    if resource_type:
        query = query.filter(DigitalResource.resource_type == resource_type)

    rows = query.order_by(DigitalResource.created_at.desc()).all()
    role_code = current.role.code if (current and current.role) else "guest"
    result = []
    for r in rows:
        allowed_roles = [x.strip() for x in (r.access_roles or "").split(",") if x.strip()]
        has_access = (r.license_type in ("open_access", "public_domain")) or (role_code in allowed_roles)
        if not current and r.license_type not in ("open_access", "public_domain"):
            has_access = False
        result.append(
            {
                "id": r.id,
                "title": r.title,
                "subtitle": r.subtitle,
                "resource_type": r.resource_type,
                "author_names": r.author_names,
                "publisher_name": r.publisher_name,
                "publication_year": r.publication_year,
                "isbn_issn": r.isbn_issn,
                "license_type": r.license_type,
                "allow_download": r.allow_download and has_access,
                "has_access": has_access,
                "external_url": r.external_url if has_access else None,
                "file_path": r.file_path if has_access else None,
                "file_size_bytes": r.file_size_bytes,
                "download_count": r.download_count,
                "view_count": r.view_count,
                "description": r.description,
                "created_at": r.created_at,
            }
        )
    return result


@router.post("", status_code=201)
async def create_digital_resource(
    title: str = Form(...),
    resource_type: str = Form("ebook"),
    author_names: Optional[str] = Form(None),
    publisher_name: Optional[str] = Form(None),
    publication_year: Optional[int] = Form(None),
    isbn_issn: Optional[str] = Form(None),
    license_type: str = Form("institutional_license"),
    allow_download: bool = Form(True),
    external_url: Optional[str] = Form(None),
    description: Optional[str] = Form(None),
    file: Optional[UploadFile] = File(None),
    staff: User = Depends(require_roles(STAFF_ROLES)),
    db: Session = Depends(get_db),
):
    file_path = None
    size_bytes = 0
    mime_type = None
    if file and file.filename:
        file_path, size_bytes, mime_type = await save_validated_upload(file, "digital", ALLOWED_DOC_EXTENSIONS, max_mb=25)
    elif not external_url:
        raise HTTPException(status_code=400, detail="Either a document file or an external resource URL must be provided")

    res = DigitalResource(
        title=title.strip(),
        resource_type=resource_type,
        author_names=author_names,
        publisher_name=publisher_name,
        publication_year=publication_year,
        isbn_issn=isbn_issn,
        file_path=file_path,
        external_url=external_url,
        file_size_bytes=size_bytes,
        mime_type=mime_type,
        license_type=license_type,
        allow_download=allow_download,
        description=description,
        uploaded_by=staff.id,
    )
    db.add(res)
    db.commit()
    db.refresh(res)
    return res


@router.get("/{res_id}/download")
def download_digital_resource(res_id: int, current: Optional[User] = Depends(get_optional_user), db: Session = Depends(get_db)):
    res = db.query(DigitalResource).filter(DigitalResource.id == res_id, DigitalResource.is_active == True).first()
    if not res:
        raise HTTPException(status_code=404, detail="Digital resource not found")
    if res.license_type not in ("open_access", "public_domain") and not current:
        raise HTTPException(status_code=401, detail="Sign in required to access institutional licensed documents")
    if not res.allow_download:
        raise HTTPException(status_code=403, detail="Download restricted by copyright/licensing policy")
    if not res.file_path:
        raise HTTPException(status_code=400, detail="Resource is an external link, not a downloadable file")

    abs_path = (settings.upload_path / res.file_path.replace("/uploads/", "")).resolve()
    if not abs_path.exists():
        raise HTTPException(status_code=404, detail="File missing on storage")

    res.download_count += 1
    res.view_count += 1
    db.commit()
    return FileResponse(path=str(abs_path), filename=abs_path.name, media_type=res.mime_type or "application/pdf")
