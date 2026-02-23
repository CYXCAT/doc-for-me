from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
import uuid
import asyncio
from typing import Dict, Optional
import uvicorn
from pathlib import Path

from services.job_store import JobStore
from services.pipeline import PipelineService

app = FastAPI(title="PDF Embedding Server")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

job_store = JobStore()
pipeline = PipelineService(job_store=job_store)

class QueryRequest(BaseModel):
    query: str

@app.post("/api/jobs")
async def create_job(file: UploadFile = File(...)):
    job_id = str(uuid.uuid4())
    job_store.create_job(job_id)
    
    upload_dir = Path(f"uploads/{job_id}")
    upload_dir.mkdir(parents=True, exist_ok=True)
    
    pdf_path = upload_dir / file.filename
    with open(pdf_path, "wb") as f:
        content = await file.read()
        f.write(content)
    
    asyncio.create_task(pipeline.process_pdf(job_id, str(pdf_path)))
    
    return {"job_id": job_id}

@app.get("/api/jobs/{job_id}/status")
async def get_job_status(job_id: str):
    job = job_store.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job

@app.get("/api/jobs/{job_id}/events")
async def stream_events(job_id: str):
    return StreamingResponse(
        job_store.stream_events(job_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"
        }
    )

@app.post("/api/jobs/{job_id}/search")
async def search(job_id: str, request: QueryRequest):
    job = job_store.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    if job["status"] != "completed":
        raise HTTPException(status_code=400, detail="Job not completed")
    
    results = pipeline.search(job_id, request.query)
    return {"results": results}

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=9000)
