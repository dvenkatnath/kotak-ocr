import os
from extractor import extract_text_from_pdf, extract_text_from_tif

SAMPLES_DIR = "../samples"
OCR_DIR = "../OCR"

def run_batch_ocr():
    if not os.path.exists(OCR_DIR):
        os.makedirs(OCR_DIR)
        print(f"Created directory: {OCR_DIR}")

    files = os.listdir(SAMPLES_DIR)
    print(f"Found {len(files)} files in {SAMPLES_DIR}")

    for filename in files:
        file_path = os.path.join(SAMPLES_DIR, filename)
        ext = os.path.splitext(filename)[1].lower()
        
        target_txt = os.path.join(OCR_DIR, f"{os.path.splitext(filename)[0]}.txt")
        
        if os.path.exists(target_txt):
            print(f"Skipping {filename} (already OCR'd)")
            continue

        text = ""
        if ext == '.pdf':
            text = extract_text_from_pdf(file_path)
        elif ext in ['.tif', '.tiff']:
            text = extract_text_from_tif(file_path)
        else:
            continue

        if text:
            with open(target_txt, "w") as f:
                f.write(text)
            print(f"Successfully OCR'd {filename} -> {target_txt}")

if __name__ == "__main__":
    run_batch_ocr()
