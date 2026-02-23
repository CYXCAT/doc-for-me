import os
import torch
from pdf2image import convert_from_path
from transformers import AutoProcessor, Qwen2VLForConditionalGeneration
from qwen_vl_utils import process_vision_info
from PIL import Image
import re
from pathlib import Path
from typing import List, Dict
import asyncio
from concurrent.futures import ThreadPoolExecutor

os.environ['HF_HUB_OFFLINE'] = '1'
os.environ['TRANSFORMERS_OFFLINE'] = '1'
os.environ['HF_DATASETS_OFFLINE'] = '1'

MODEL_DIR = "dse-qwen2-2b-mrl-v1"
DPI = 200
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
POPPLER_PATH = "/usr/bin"

executor = ThreadPoolExecutor(max_workers=1)

class PipelineService:
    def __init__(self, job_store=None):
        self.job_store = job_store
        self.model = None
        self.processor = None
        self.embeddings_cache: Dict[str, torch.Tensor] = {}
        self.image_paths_cache: Dict[str, List[str]] = {}
        self._model_loaded = False
    
    def _load_model(self):
        if self._model_loaded:
            return
        
        self.processor = AutoProcessor.from_pretrained(
            MODEL_DIR,
            min_pixels=28*28,
            max_pixels=2560*28*28,
            local_files_only=True
        )
        
        self.model = Qwen2VLForConditionalGeneration.from_pretrained(
            MODEL_DIR,
            torch_dtype=torch.bfloat16,
            local_files_only=True
        ).to(DEVICE).eval()
        
        self.processor.tokenizer.padding_side = "left"
        self.model.padding_side = "left"
        self._model_loaded = True
    
    def _get_embedding(self, last_hidden_state: torch.Tensor, dimension: int = 1536) -> torch.Tensor:
        reps = last_hidden_state[:, -1]
        reps = torch.nn.functional.normalize(reps[:, :dimension], p=2, dim=-1)
        return reps
    
    def _natural_sort_key(self, s: str):
        return [int(text) if text.isdigit() else text.lower() for text in re.split('([0-9]+)', s)]
    
    async def process_pdf(self, job_id: str, pdf_path: str):
        try:
            self.job_store.update_job(job_id, status="processing", message="开始处理PDF文件")
            
            self.job_store.update_job(job_id, message="开始转换PDF为图片")
            
            loop = asyncio.get_event_loop()
            images = await loop.run_in_executor(
                executor,
                lambda: convert_from_path(pdf_path, dpi=DPI, poppler_path=POPPLER_PATH)
            )
            
            upload_dir = Path(f"uploads/{job_id}")
            
            image_dir = upload_dir / "images"
            image_dir.mkdir(exist_ok=True)
            
            image_paths = []
            for i, page in enumerate(images):
                img_path = image_dir / f"page_{i+1}.png"
                page.save(img_path, "PNG")
                image_paths.append(f"page_{i+1}.png")
            
            self.job_store.update_job(
                job_id,
                message="PDF转图片完成",
                progress=33,
                image_count=len(images)
            )
            
            await asyncio.sleep(0.1)
            
            self.job_store.update_job(job_id, message="开始生成向量嵌入")
            
            self._load_model()
            
            embeddings_list = []
            sorted_paths = sorted(image_paths, key=self._natural_sort_key)
            
            for idx, img_name in enumerate(sorted_paths):
                img_path = image_dir / img_name
                image = Image.open(img_path).convert("RGB")
                
                message = [{
                    'role': 'user',
                    'content': [
                        {'type': 'image', 'image': image},
                        {'type': 'text', 'text': 'What is shown in this image?'}
                    ]
                }]
                
                text_input = self.processor.apply_chat_template(
                    message, tokenize=False, add_generation_prompt=True
                ) + "<|endoftext|>"
                
                img_inputs, video_inputs = process_vision_info([message])
                
                inputs = self.processor(
                    text=[text_input],
                    images=img_inputs,
                    videos=video_inputs,
                    padding='longest',
                    return_tensors='pt'
                ).to(DEVICE)
                
                cache_position = torch.arange(0, len([text_input])).to(DEVICE)
                inputs = self.model.prepare_inputs_for_generation(
                    **inputs, cache_position=cache_position, use_cache=False
                )
                
                with torch.no_grad():
                    output = self.model(**inputs, return_dict=True, output_hidden_states=True)
                
                emb = self._get_embedding(output.hidden_states[-1])
                embeddings_list.append(emb.cpu())
                
                progress = 33 + int((idx + 1) / len(sorted_paths) * 67)
                self.job_store.update_job(
                    job_id,
                    progress=progress,
                    message=f"正在处理图片 {idx+1}/{len(sorted_paths)}"
                )
            
            embeddings = torch.vstack(embeddings_list)
            self.embeddings_cache[job_id] = embeddings
            self.image_paths_cache[job_id] = sorted_paths
            
            self.job_store.update_job(
                job_id,
                status="completed",
                progress=100,
                message="处理完成"
            )
            
        except Exception as e:
            self.job_store.update_job(
                job_id,
                status="failed",
                message=f"处理失败: {str(e)}"
            )
    
    def search(self, job_id: str, query: str, top_k: int = 3) -> List[Dict]:
        if job_id not in self.embeddings_cache:
            raise ValueError("Job embeddings not found")
        
        self._load_model()
        
        message = [[{
            'role': 'user',
            'content': [
                {'type': 'image', 'image': Image.new('RGB', (28, 28))},
                {'type': 'text', 'text': f'Query: {query}'}
            ]
        }]]
        
        text_input = [
            self.processor.apply_chat_template(
                message[0], tokenize=False, add_generation_prompt=True
            ) + "<|endoftext|>"
        ]
        
        img_inputs, video_inputs = process_vision_info(message)
        inputs = self.processor(
            text=text_input,
            images=img_inputs,
            videos=video_inputs,
            padding='longest',
            return_tensors='pt'
        ).to(DEVICE)
        
        cache_position = torch.arange(0, len(text_input)).to(DEVICE)
        inputs = self.model.prepare_inputs_for_generation(
            **inputs, cache_position=cache_position, use_cache=False
        )
        
        with torch.no_grad():
            output = self.model(**inputs, return_dict=True, output_hidden_states=True)
        
        q_emb = self._get_embedding(output.hidden_states[-1])
        embeddings = self.embeddings_cache[job_id].to(DEVICE)
        
        similarities = (q_emb @ embeddings.T).squeeze()
        topk = similarities.topk(top_k)
        
        results = []
        for idx, score in zip(topk.indices, topk.values):
            results.append({
                "image": self.image_paths_cache[job_id][idx.item()],
                "score": float(score.item())
            })
        
        return results
