from fastapi import APIRouter, File, Response, UploadFile

from app.errors import ApiError
from app.schemas import DocumentInfo, DocumentList
from app.store import Document, store

router = APIRouter(tags=["documents"])


def _info(doc: Document) -> DocumentInfo:
    return DocumentInfo(id=doc.id, name=doc.name, size=doc.size, chars=doc.chars)


@router.post("/documents", status_code=201, response_model=DocumentList)
async def upload_documents(files: list[UploadFile] = File(default=[])) -> DocumentList:
    if not files:
        raise ApiError(400, "no files uploaded (multipart field 'files')")
    docs = []
    for f in files:
        data = await f.read()
        docs.append(store.add(f.filename or "unnamed", data))
    return DocumentList(documents=[_info(d) for d in docs])


@router.get("/documents", response_model=DocumentList)
def list_documents() -> DocumentList:
    return DocumentList(documents=[_info(d) for d in store.all()])


@router.delete("/documents/{doc_id}", status_code=204)
def delete_document(doc_id: str) -> Response:
    store.delete(doc_id)
    return Response(status_code=204)
