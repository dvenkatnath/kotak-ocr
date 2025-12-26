import { useState, useRef, useEffect } from 'react'
import './index.css'

function App() {
  const [mode, setMode] = useState('single') // 'single' or 'batch'
  const [file, setFile] = useState(null)
  const [batchFiles, setBatchFiles] = useState([])
  const [targetFolder, setTargetFolder] = useState('Default_Batch')
  const [loading, setLoading] = useState(false)
  const [result, setResult] = useState(null)
  const [batchStatus, setBatchStatus] = useState(null)
  const [error, setError] = useState(null)
  const fileInputRef = useRef(null)
  const batchInputRef = useRef(null)

  const handleFileSelect = (e) => {
    const selectedFile = e.target.files[0]
    if (selectedFile) {
      const validExtensions = ['.pdf', '.tif', '.tiff', '.txt', '.jpg', '.jpeg', '.png'];
      const fileExt = selectedFile.name.toLowerCase().slice(selectedFile.name.lastIndexOf('.'));
      if (!validExtensions.includes(fileExt)) {
        setError('Please select a valid PDF, TIF, TXT or Image file.');
        return
      }
      setFile(selectedFile)
      setError(null)
      handleUpload(selectedFile)
    }
  }

  const handleBatchSelect = (e) => {
    const selectedFiles = Array.from(e.target.files)
    setBatchFiles(selectedFiles)
  }

  const handleUpload = async (fileToUpload) => {
    setLoading(true)
    setResult(null)
    setError(null)

    const formData = new FormData()
    formData.append('file', fileToUpload)

    try {
      const response = await fetch('http://localhost:8000/upload', {
        method: 'POST',
        body: formData,
      })

      if (!response.ok) {
        const errData = await response.json()
        throw new Error(errData.detail || 'Upload failed')
      }

      const data = await response.json()
      setResult(data.data)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  const runBatchOCR = async () => {
    if (batchFiles.length === 0) {
      setError('Please select files for batch processing.')
      return
    }
    setLoading(true)
    setBatchStatus(null)

    const formData = new FormData()
    batchFiles.forEach(f => formData.append('files', f))
    formData.append('target_folder', targetFolder)

    try {
      const response = await fetch('http://localhost:8000/batch-ocr', {
        method: 'POST',
        body: formData,
      })
      const data = await response.json()
      setBatchStatus(data)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  const triggerFileSelect = () => {
    fileInputRef.current.click()
  }

  const triggerBatchSelect = () => {
    batchInputRef.current.click()
  }

  const downloadJson = () => {
    const dataStr = "data:text/json;charset=utf-8," + encodeURIComponent(JSON.stringify(result, null, 2))
    const downloadAnchorNode = document.createElement('a')
    downloadAnchorNode.setAttribute("href", dataStr)
    downloadAnchorNode.setAttribute("download", "extraction_result.json")
    document.body.appendChild(downloadAnchorNode)
    downloadAnchorNode.click()
    downloadAnchorNode.remove()
  }

  return (
    <div className="app-container">
      <header className="header">
        <h1>KOTAK-Fund Transfer</h1>
        <div className="mode-switcher">
          <button
            className={`mode-btn ${mode === 'single' ? 'active' : ''}`}
            onClick={() => setMode('single')}
          >
            Data Hunt
          </button>
          <button
            className={`mode-btn ${mode === 'batch' ? 'active' : ''}`}
            onClick={() => setMode('batch')}
          >
            Batch OCR
          </button>
          <button
            className="mode-btn"
            onClick={() => alert("Coming soon")}
          >
            Settings
          </button>
        </div>
      </header>

      {mode === 'single' ? (
        <>
          {!result && !loading && (
            <div className="upload-card" onClick={triggerFileSelect}>
              <span className="icon">📄</span>
              <h2>Click to Upload</h2>
              <p>Support for PDF, TIF, TXT, JPG, PNG (Max 10MB)</p>
              <input
                type="file"
                ref={fileInputRef}
                onChange={handleFileSelect}
                style={{ display: 'none' }}
                accept=".pdf,.tif,.tiff,.txt,.jpg,.jpeg,.png"
              />
              {error && <p className="error-msg">{error}</p>}
            </div>
          )}

          {loading && (
            <div className="loading-container">
              <div className="loading-spinner"></div>
              <p className="status-msg">Processing file...</p>
            </div>
          )}

          {result && (
            <>
              <div className="actions" style={{ textAlign: 'right', marginBottom: '1rem' }}>
                <button className="btn" onClick={() => { setResult(null); setFile(null); }}>Upload New</button>
                <button className="btn" onClick={downloadJson} style={{ marginLeft: '1rem' }}>Download JSON</button>
              </div>

              <div className="results-layout">
                <div className="result-card header-card">
                  <h3>Header Info</h3>
                  {Object.entries(result.header[0]).map(([key, value]) => (
                    <div key={key} className="data-row">
                      <span className="data-label">{key}:</span>
                      <span className="data-value">{value}</span>
                    </div>
                  ))}
                </div>

                <div className="line-items-container">
                  <h3>Line Items ({result.LineItem.length})</h3>
                  <div className="line-items-grid">
                    {result.LineItem.map((item, idx) => (
                      <div key={idx} className="result-card line-item-card">
                        <h4>Transaction #{item["Transaction serial no"]}</h4>
                        <div className="line-item-data">
                          {Object.entries(item).map(([key, value]) => {
                            if (key === "Transaction serial no" || key === "Remittance Amount" || key === "Remittance Amount in word" || key === "Remittance Amt in number" || key === "Remittance Amt in words" || key === "Request letter date") return null;
                            return (
                              <div key={key} className="data-row">
                                <span className="data-label">{key}:</span>
                                <span className="data-value">{value}</span>
                              </div>
                            )
                          })}

                          <div className="data-row amount-highlight" style={{ marginTop: '0.5rem', borderTop: '1px solid #333', paddingTop: '0.5rem' }}>
                            <span className="data-label">Remittance Amount:</span>
                            <span className="data-value highlight">
                              {item["Remittance Amount"] || item["Remittance Amt in number"] || "Empty"}
                            </span>
                          </div>
                          <div className="data-row">
                            <span className="data-label">In Words:</span>
                            <span className="data-value" style={{ fontStyle: 'italic', fontSize: '0.85rem', color: '#aaa' }}>
                              {item["Remittance Amount in word"] || item["Remittance Amt in words"] || "Empty"}
                            </span>
                          </div>
                          {item["Request letter date"] && (
                            <div className="data-row" style={{ fontSize: '0.8rem', opacity: 0.7 }}>
                              <span className="data-label">Req. Date:</span>
                              <span className="data-value">{item["Request letter date"]}</span>
                            </div>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="json-view">
                  <pre>{JSON.stringify(result, null, 2)}</pre>
                </div>
              </div>
            </>
          )}
        </>
      ) : (
        <div className="batch-container">
          <div className="batch-controls result-card">
            <h3>Batch OCR Settings</h3>
            <div className="input-group">
              <label>Target Folder Name (under OCR/)</label>
              <input
                type="text"
                value={targetFolder}
                onChange={(e) => setTargetFolder(e.target.value)}
                placeholder="e.g. Project_Jan_2024"
              />
            </div>
            <div className="file-selector" onClick={triggerBatchSelect}>
              <span className="icon">📁</span>
              <p>{batchFiles.length > 0 ? `${batchFiles.length} files selected` : "Click to select multiple files"}</p>
              <input
                type="file"
                ref={batchInputRef}
                onChange={handleBatchSelect}
                style={{ display: 'none' }}
                multiple
                accept=".pdf,.tif,.tiff,.jpg,.jpeg,.png"
              />
            </div>
            <button className="btn start-btn" onClick={runBatchOCR} disabled={loading}>
              {loading ? "Processing..." : "Start Batch OCR"}
            </button>
          </div>

          {batchStatus && (
            <div className="batch-results result-card">
              <h3>Batch Results (Saved to OCR/{batchStatus.folder})</h3>
              <div className="batch-list">
                {batchStatus.results.map((r, i) => (
                  <div key={i} className={`batch-item ${r.status}`}>
                    <span>{r.filename}</span>
                    <span className="status-badge">{r.status.toUpperCase()}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
      <footer className="footer">
        Powered by Shepardtri
      </footer>
    </div>
  )
}

export default App
