import sys
import os
import json

# Add backend to path
sys.path.append(os.path.abspath("backend"))

from extractor import process_file

file_path = "OCR/Default_Batch/201810311225.txt"
if not os.path.exists(file_path):
    print("File not found")
    sys.exit(1)

# Read content
with open(file_path, "r") as f:
    print(f"--- File Content Start ---\n{f.read()}\n--- File Content End ---")

# Run extraction
output = process_file(file_path)
print("\n--- Extraction Result ---")
# Print header and line items
print(json.dumps(output["result"], indent=2))
