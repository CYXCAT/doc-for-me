import React, { useState, useEffect, useRef } from 'react';
import axios from 'axios';
import './App.css';

const API_BASE = 'http://localhost:9000';

function App() {
  const [jobId, setJobId] = useState(null);
  const [status, setStatus] = useState(null);
  const [query, setQuery] = useState('');
  const [results, setResults] = useState([]);
  const [uploading, setUploading] = useState(false);
  const eventSourceRef = useRef(null);

  useEffect(() => {
    if (jobId && eventSourceRef.current === null) {
      const eventSource = new EventSource(`${API_BASE}/api/jobs/${jobId}/events`);
      eventSourceRef.current = eventSource;

      eventSource.onmessage = (event) => {
        if (event.data && event.data.trim() !== '') {
          try {
            const data = JSON.parse(event.data);
            setStatus(data);
            
            if (data.status === 'completed' || data.status === 'failed') {
              eventSource.close();
              eventSourceRef.current = null;
            }
          } catch (e) {
            console.error('Failed to parse event data:', e);
          }
        }
      };

      eventSource.onerror = (error) => {
        console.error('SSE error:', error);
        eventSource.close();
        eventSourceRef.current = null;
      };
    }

    return () => {
      if (eventSourceRef.current) {
        eventSourceRef.current.close();
        eventSourceRef.current = null;
      }
    };
  }, [jobId]);

  const handleFileUpload = async (e) => {
    const file = e.target.files[0];
    if (!file) return;

    setUploading(true);
    setStatus(null);
    setResults([]);
    setQuery('');

    const formData = new FormData();
    formData.append('file', file);

    try {
      const response = await axios.post(`${API_BASE}/api/jobs`, formData, {
        headers: {
          'Content-Type': 'multipart/form-data',
        },
      });

      setJobId(response.data.job_id);
      setUploading(false);
    } catch (error) {
      console.error('Upload error:', error);
      alert('上传失败: ' + (error.response?.data?.detail || error.message));
      setUploading(false);
    }
  };

  const handleSearch = async () => {
    if (!jobId || !query.trim()) return;

    try {
      const response = await axios.post(
        `${API_BASE}/api/jobs/${jobId}/search`,
        { query: query.trim() }
      );
      setResults(response.data.results);
    } catch (error) {
      console.error('Search error:', error);
      alert('搜索失败: ' + (error.response?.data?.detail || error.message));
    }
  };

  const getStatusMessage = () => {
    if (!status) return '';
    return status.message || '';
  };

  const getStatusColor = () => {
    if (!status) return '#666';
    if (status.status === 'completed') return '#28a745';
    if (status.status === 'failed') return '#dc3545';
    return '#007bff';
  };

  return (
    <div className="App">
      <div className="container">
        <h1>PDF Embedding Server</h1>

        <div className="upload-section">
          <h2>上传PDF文件</h2>
          <input
            type="file"
            accept=".pdf"
            onChange={handleFileUpload}
            disabled={uploading}
          />
        </div>

        {status && (
          <div className="status-section">
            <h2>处理状态</h2>
            <div className="status-info">
              <div className="status-bar">
                <div
                  className="status-progress"
                  style={{ width: `${status.progress || 0}%` }}
                />
              </div>
              <p className="status-message" style={{ color: getStatusColor() }}>
                {getStatusMessage()}
              </p>
              {status.image_count > 0 && (
                <p className="status-detail">
                  共生成 {status.image_count} 张图片
                </p>
              )}
            </div>
          </div>
        )}

        {status?.status === 'completed' && (
          <div className="search-section">
            <h2>搜索相似图片</h2>
            <div className="search-input">
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="输入查询内容"
                onKeyPress={(e) => e.key === 'Enter' && handleSearch()}
              />
              <button onClick={handleSearch}>搜索</button>
            </div>

            {results.length > 0 && (
              <div className="results">
                <h3>搜索结果</h3>
                <ul>
                  {results.map((result, idx) => (
                    <li key={idx}>
                      <span className="image-name">{result.image}</span>
                      <span className="score">
                        相似度: {result.score.toFixed(4)}
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

export default App;
