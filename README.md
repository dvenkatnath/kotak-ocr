# Kotak OCR Project

A full-stack application for OCR (Optical Character Recognition) processing of financial documents, supporting PDF, TIF, and TXT file formats.

## Features

- **Single File Upload**: Upload and process individual documents
- **Batch OCR Processing**: Process multiple files at once
- **Multiple Format Support**: PDF, TIF/TIFF, TXT, and image formats
- **RESTful API**: FastAPI backend with CORS support
- **Modern Frontend**: React + Vite frontend interface

## Project Structure

```
Kotak/
├── backend/          # FastAPI backend server
│   ├── main.py      # Main API endpoints
│   ├── extractor.py # OCR extraction logic
│   └── requirements.txt
├── frontend/         # React frontend application
│   ├── src/         # React components
│   └── package.json
└── README.md
```

## Backend Setup

1. Navigate to the backend directory:
```bash
cd backend
```

2. Create a virtual environment (recommended):
```bash
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

3. Install dependencies:
```bash
pip install -r requirements.txt
```

4. Run the server:
```bash
python main.py
```

The API will be available at `http://0.0.0.0:8000`

## Frontend Setup

1. Navigate to the frontend directory:
```bash
cd frontend
```

2. Install dependencies:
```bash
npm install
```

3. Start the development server:
```bash
npm run dev
```

## API Endpoints

- `POST /upload` - Upload and process a single file
- `POST /batch-ocr` - Process multiple files in batch
- `GET /ocr-folders` - List available OCR output folders

## Technologies

- **Backend**: FastAPI, Uvicorn, Pytesseract, pdf2image
- **Frontend**: React, Vite, ESLint

## License

MIT

