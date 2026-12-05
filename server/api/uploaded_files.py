from fastapi import APIRouter, Depends, HTTPException
from services.auth import get_current_user
from services.uploaded_files import get_uploaded_files, delete_uploaded_file

router = APIRouter()

@router.get("/uploaded_files/")
async def list_uploaded_files(subject: str, user_id: str = Depends(get_current_user)):
    return {"files": await get_uploaded_files(user_id, subject)}


@router.delete("/uploaded_files/{file_id}")
async def delete_uploaded_file_endpoint(file_id: str, user_id: str = Depends(get_current_user)):
    try:
        deleted = await delete_uploaded_file(user_id, file_id)
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    if not deleted:
        raise HTTPException(status_code=404, detail="File not found")
    return {"message": "File deleted successfully."}