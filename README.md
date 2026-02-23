# PDF Embedding Server

PDF文件上传、转图片、向量化、相似图片搜索的完整服务。

## 项目结构

```
pdf-embedding-server/
├── backend/          # FastAPI后端
│   ├── main.py      # 主应用入口
│   ├── services/    # 业务逻辑服务
│   └── requirements.txt
└── frontend/        # React前端
    ├── src/
    └── package.json
```

## 功能流程

1. 上传PDF文件
2. PDF转图片（完成后前端提示）
3. 图片向量化（完成后前端提示）
4. 文本查询搜索最相似图片

## 后端启动

```bash
cd backend
pip install -r requirements.txt
python main.py
```

后端运行在 http://localhost:9000

## 前端启动

```bash
cd frontend
npm install
npm start
```

前端运行在 http://localhost:3000

## API接口

- `POST /api/jobs` - 上传PDF文件，创建任务
- `GET /api/jobs/{job_id}/status` - 获取任务状态
- `GET /api/jobs/{job_id}/events` - SSE事件流，实时推送进度
- `POST /api/jobs/{job_id}/search` - 搜索相似图片

## 注意事项

- 需要模型目录 `dse-qwen2-2b-mrl-v1` 在backend目录下
- 需要安装 poppler-utils（PDF转图片依赖）
- 建议使用GPU加速向量化处理
