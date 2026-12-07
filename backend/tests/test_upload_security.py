from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.main import app
from app.services.document_storage import resolve_stored_file, validate_upload

PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\x0f\x00"
    b"\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82"
)


def test_validate_upload_accepts_real_png():
    mime = validate_upload("receipt.png", PNG, "image/png")
    assert mime == "image/png"


def test_validate_upload_rejects_renamed_exe_as_png():
    try:
        validate_upload("receipt.png", b"MZ fake executable", "image/png")
    except ValueError as exc:
        assert "do not match" in str(exc)
    else:
        raise AssertionError("renamed executable should be rejected")


def test_validate_upload_accepts_octet_stream_when_suffix_matches():
    mime = validate_upload("receipt.png", PNG, "application/octet-stream")
    assert mime == "image/png"


def test_resolve_stored_file_rejects_parent_escape():
    try:
        resolve_stored_file("../secret.txt")
    except HTTPException as exc:
        assert exc.status_code == 400
    else:
        raise AssertionError("path escape should be rejected")


def test_upload_file_endpoint_rejects_escaped_stored_path():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.api.deps import get_db
    from app.core.database import Base
    from app.models.uploaded_document import UploadedDocument
    from app.services.seed import PROPERTY_ROTHSCHILD_ID, seed_reference_data

    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    seed_reference_data(session)
    document = UploadedDocument(
        property_id=PROPERTY_ROTHSCHILD_ID,
        filename="escape.png",
        stored_path="../escape.png",
        mime_type="image/png",
        transaction_type="expense",
        status="pending",
    )
    session.add(document)
    session.commit()

    def override_get_db():
        yield session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            response = client.get(f"/api/v1/uploads/{document.id}/file")
        assert response.status_code == 400
    finally:
        app.dependency_overrides.clear()
        session.close()
