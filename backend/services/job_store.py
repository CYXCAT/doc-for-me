import asyncio
import json
from typing import Dict, Optional
from datetime import datetime

class JobStore:
    def __init__(self):
        self.jobs: Dict[str, Dict] = {}
        self.event_queues: Dict[str, asyncio.Queue] = {}
    
    def create_job(self, job_id: str):
        self.jobs[job_id] = {
            "job_id": job_id,
            "status": "pending",
            "progress": 0,
            "message": "任务已创建",
            "created_at": datetime.now().isoformat(),
            "image_count": 0
        }
        self.event_queues[job_id] = asyncio.Queue()
    
    def get_job(self, job_id: str) -> Optional[Dict]:
        return self.jobs.get(job_id)
    
    def update_job(self, job_id: str, **kwargs):
        if job_id in self.jobs:
            self.jobs[job_id].update(kwargs)
            self._emit_event(job_id, self.jobs[job_id])
    
    def _emit_event(self, job_id: str, data: Dict):
        if job_id in self.event_queues:
            try:
                self.event_queues[job_id].put_nowait(data)
            except asyncio.QueueFull:
                pass
    
    async def stream_events(self, job_id: str):
        if job_id not in self.event_queues:
            yield f"data: {{}}\n\n"
            return
        
        queue = self.event_queues[job_id]
        
        while True:
            try:
                data = await asyncio.wait_for(queue.get(), timeout=1.0)
                yield f"data: {json.dumps(data, ensure_ascii=False)}\n\n"
                
                if data.get("status") in ["completed", "failed"]:
                    break
            except asyncio.TimeoutError:
                yield f": keepalive\n\n"
