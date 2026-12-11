from pathlib import Path
from typing import Optional
import barcode
from barcode.writer import ImageWriter
import qrcode
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.operations import BarcodeRecord

settings = get_settings()


def generate_barcode_image(code_value: str) -> str:
    """Generate a Code128 PNG barcode and return its relative URL path."""
    out_dir = settings.upload_path / "barcodes"
    out_dir.mkdir(parents=True, exist_ok=True)
    safe_code = "".join(c for c in code_value if c.isalnum() or c in ("-", "_"))
    file_stem = out_dir / safe_code
    code128 = barcode.get("code128", code_value, writer=ImageWriter())
    saved_path = Path(code128.save(str(file_stem), options={"module_width": 0.35, "module_height": 12.0, "font_size": 9, "text_distance": 4.0, "quiet_zone": 3.0}))
    return f"/uploads/barcodes/{saved_path.name}"


def generate_qr_image(payload: str, filename_stem: str) -> str:
    """Generate a QR code PNG and return its relative URL path."""
    out_dir = settings.upload_path / "qrcodes"
    out_dir.mkdir(parents=True, exist_ok=True)
    safe_stem = "".join(c for c in filename_stem if c.isalnum() or c in ("-", "_"))
    dest = out_dir / f"{safe_stem}.png"
    qr = qrcode.QRCode(version=1, box_size=8, border=2)
    qr.add_data(payload)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#0A192F", back_color="white")
    img.save(dest)
    return f"/uploads/qrcodes/{dest.name}"


def register_barcode_record(
    db: Session,
    code_value: str,
    code_type: str,
    entity_type: str,
    entity_id: int,
    image_path: str,
    generated_by: Optional[int] = None,
    rfid_uid: Optional[str] = None,
) -> BarcodeRecord:
    existing = db.query(BarcodeRecord).filter(BarcodeRecord.code_value == code_value).first()
    if existing:
        existing.image_path = image_path
        if rfid_uid:
            existing.rfid_uid = rfid_uid
        return existing

    rec = BarcodeRecord(
        code_value=code_value,
        code_type=code_type,
        entity_type=entity_type,
        entity_id=entity_id,
        image_path=image_path,
        rfid_uid=rfid_uid,
        generated_by=generated_by,
    )
    db.add(rec)
    return rec
