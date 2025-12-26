import sys
import os
import json
from extractor import process_file

# Add parent directory to path to import extractor
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

samples_dir = "../samples"
output_dir = "test_results"
os.makedirs(output_dir, exist_ok=True)

for filename in os.listdir(samples_dir):
    if filename.lower().endswith(('.pdf', '.tif', '.tiff')):
        print(f"Processing {filename}...")
        try:
            file_path = os.path.join(samples_dir, filename)
            result = process_file(file_path)
            
            output_path = os.path.join(output_dir, f"{filename}.json")
            with open(output_path, 'w') as f:
                json.dump(result, f, indent=2)
            print(f"Successfully processed {filename}")
        except Exception as e:
            print(f"Error processing {filename}: {e}")

print("Verfication complete. Results in backend/test_results/")
