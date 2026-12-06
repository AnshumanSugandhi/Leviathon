"""Skills API routes: list, upload, and delete drop-in .md production skills."""
from __future__ import annotations

from fastapi import APIRouter, File, HTTPException, UploadFile

from ...skills import registry

router = APIRouter(prefix="/api/skills", tags=["skills"])


@router.get("")
def get_skills():
    items = registry.list_skills()
    return {"skills": items, "count": len(items)}


@router.post("/upload")
async def upload_skill(file: UploadFile = File(...)):
    if not file.filename or not file.filename.lower().endswith(".md"):
        raise HTTPException(400, "Upload a Markdown (.md) skill file.")
    raw = (await file.read()).decode("utf-8", errors="ignore")
    skill = registry.save_uploaded_skill(file.filename, raw)
    return {"ok": True, "skill": skill}


@router.delete("/{skill_id}")
def remove_skill(skill_id: str):
    if not registry.delete_uploaded_skill(skill_id):
        raise HTTPException(404, "Uploaded skill not found (built-in repo skills cannot be deleted via API).")
    return {"ok": True, "deleted": skill_id}
