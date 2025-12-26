from fastapi import FastAPI, UploadFile, File, HTTPException, Form
from typing import List
from fastapi.middleware.cors import CORSMiddleware
import os
import shutil
import uuid
import json
from extractor import process_file

app = FastAPI()

# Enable CORS for frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

UPLOAD_DIR = "uploads"
RESULT_DIR = "results"

os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(RESULT_DIR, exist_ok=True)

@app.post("/upload")
async def upload_file(file: UploadFile = File(...)):
    if not file.filename.lower().endswith(('.pdf', '.tif', '.tiff', '.txt')):
        raise HTTPException(status_code=400, detail="Only PDF, TIF, and TXT files are supported")
    
    file_id = str(uuid.uuid4())
    ext = os.path.splitext(file.filename)[1]
    file_path = os.path.join(UPLOAD_DIR, f"{file_id}{ext}")
    
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
        
    try:
        output = process_file(file_path)
        result = output["result"]
        text = output["text"]
        
        # Save JSON result
        result_path = os.path.join(RESULT_DIR, f"{file_id}.json")
        with open(result_path, "w") as f:
            json.dump(result, f, indent=2)
            
        # Also save OCR text for single upload if needed
        ocr_dir = os.path.join("OCR", "Single_Uploads")
        os.makedirs(ocr_dir, exist_ok=True)
        txt_path = os.path.join(ocr_dir, f"{file.filename}.txt")
        with open(txt_path, "w") as f:
            f.write(text)
            
        return {
            "file_id": file_id,
            "filename": file.filename,
            "data": result,
            "txt_path": txt_path
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/batch-ocr")
async def batch_ocr(files: List[UploadFile] = File(...), target_folder: str = Form("Default_Batch")):
    base_ocr_dir = os.path.join("OCR", target_folder)
    os.makedirs(base_ocr_dir, exist_ok=True)
    
    results = []
    from extractor import extract_text_from_pdf, extract_text_from_tif, extract_text_from_image
    
    for file in files:
        ext = os.path.splitext(file.filename)[1].lower()
        temp_path = os.path.join(UPLOAD_DIR, f"batch_{uuid.uuid4()}{ext}")
        
        with open(temp_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
            
        try:
            text = ""
            if ext == '.pdf':
                text = extract_text_from_pdf(temp_path)
            elif ext in ['.tif', '.tiff']:
                text = extract_text_from_tif(temp_path)
            elif ext in ['.jpg', '.jpeg', '.png']:
                text = extract_text_from_image(temp_path)
            elif ext == '.txt':
                with open(temp_path, "r", encoding="utf-8", errors="ignore") as f:
                    text = f.read()
            
            if text:
                txt_filename = os.path.splitext(file.filename)[0] + ".txt"
                txt_path = os.path.join(base_ocr_dir, txt_filename)
                with open(txt_path, "w") as f:
                    f.write(text)
                results.append({"filename": file.filename, "status": "success", "txt_path": txt_path})
            else:
                results.append({"filename": file.filename, "status": "failed", "reason": "No text extracted"})
        except Exception as e:
            results.append({"filename": file.filename, "status": "error", "reason": str(e)})
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)
                
    return {"status": "completed", "folder": target_folder, "results": results}

@app.get("/ocr-folders")
async def list_ocr_folders():
    ocr_dir = "OCR"
    if not os.path.exists(ocr_dir):
        return {"folders": []}
    folders = [f for f in os.listdir(ocr_dir) if os.path.isdir(os.path.join(ocr_dir, f))]
    return {"folders": folders}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
