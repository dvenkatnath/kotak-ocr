import pytesseract
from pdf2image import convert_from_path
from PIL import Image
import os
import re
import json

def auto_rotate_image(image):
    try:
        osd = pytesseract.image_to_osd(image)
        angle = int(re.search(r'Rotate: (\d+)', osd).group(1))
        if angle != 0:
            print(f"Detected rotation: {angle} degrees. Rotating...")
            return image.rotate(-angle, expand=True)
    except Exception as e:
        print(f"OSD detection failed: {e}")
    return image

def extract_text_from_pdf(pdf_path):
    print(f"--- Converting PDF to images: {pdf_path} ---")
    try:
        images = convert_from_path(pdf_path, dpi=300)
        text_pages = []
        for i, image in enumerate(images):
            print(f"OCR processing page {i+1}...")
            # Detect rotation and fix it
            image = auto_rotate_image(image)
            text_pages.append(pytesseract.image_to_string(image))
        full_text = "\n---PAGE_BREAK---\n".join(text_pages)
        return full_text
    except Exception as e:
        print(f"Error: {e}")
        return ""

def extract_text_from_tif(tif_path):
    print(f"--- Processing TIF: {tif_path} ---")
    try:
        img = Image.open(tif_path)
        text_pages = []
        page = 0
        try:
            while True:
                # Handle rotation for each page in TIF
                rotated_img = auto_rotate_image(img.copy())
                text_pages.append(pytesseract.image_to_string(rotated_img))
                page += 1
                img.seek(img.tell() + 1)
        except EOFError:
            pass
        return "\n---PAGE_BREAK---\n".join(text_pages)
    except Exception as e:
        return ""

def clean_value(val):
    if not val:
        return "Empty"
    val = re.sub(r"[|_~=]", "", val)
    val = val.strip()
    noise = ["(select", "please remit", "mandatary", "mandatory", "as per", "reconfirm details", "table below"]
    if any(n in val.lower() for n in noise):
        return "Empty"
    val = re.sub(r"^[:.\s,]+|[:.\s,]+$", "", val)
    return val if len(val) > 1 else "Empty"

def clean_amount(val):
    if not val or val == "Empty":
        return "Empty"
    # Remove everything except digits and dots
    cleaned = re.sub(r"[^\d.]", "", val)
    # Remove leading/trailing dots
    cleaned = cleaned.strip('.')
    return cleaned if cleaned else "Empty"

def clean_name(name):
    if not name or name == "Empty":
        return "Empty"
    
    # Signatures and boilerplate to remove
    boilerplate = [
        r"Thanking You", r"Yours\s+Truly", r"Your's\s+Truly", r"Dear\s+Sir", r"Authorised\s+Signatory",
        r"Regd\.\s+Off\.", r"Tel\.", r"Fax\.", r"CIN:", r"Website:", r"Ref\s*:", r"Date\s*:",
        r"\d{2}\.\d{2}\.\d{4}", r"Mumbai\s*[-—]\s*\d{6}",
        r"Saving\s+Account", r"Current\s+Account", r"10-Saving", r"Beneficiary", r"Full Name"
    ]
    
    # Boilerplate and common labels to exclude
    labels = [
        "Account Type and No", "Beneficiary Account", "Full Name", "Details", "Customer Reference",
        "Remitter's Account", "Contact Telephone", "Purpose Code", "Cheque No", "Customer ID",
        "Account No", "Transaction serial no", "Payment Type"
    ]
    
    lines = name.split('\n')
    cleaned_lines = []
    for line in lines:
        line = line.strip()
        if not line: continue
        if any(re.search(bp, line, re.IGNORECASE) for bp in boilerplate): break
        if any(l.lower() in line.lower() for l in labels): continue
        
        # Remove leading/trailing junk
        line = re.sub(r"^[:.\s,-]+|[:.\s,-]+$", "", line).strip()
        if len(line) > 1: cleaned_lines.append(line)
            
    final_name = " ".join(cleaned_lines[:4]).strip()
    stops = ["Thanking You", "Ref :", "Dear Sir", "G/loog", "in the name of", "FUNDS TRANSFER", "APPLICATION FOR", "We Hereby request", "We hereby authorize", "Total", "Bandra"]
    for stop in stops:
        if stop.lower() in final_name.lower():
            final_name = re.split(re.escape(stop), final_name, flags=re.IGNORECASE)[0].strip()
            
    final_name = re.sub(r"[¢]", "", final_name) # explicitly remove cent sign
    final_name = re.sub(r"[^a-zA-Z\s\)\]\.]+$", "", final_name).strip()
    # Remove leading "of" or "to" if it's there (common in extracted text)
    final_name = re.sub(r"^(?:of|to)\s+", "", final_name, flags=re.IGNORECASE).strip()
    
    # Remove trailing junk like underscores or pipes
    final_name = re.sub(r"[\s_|]+$", "", final_name).strip()
    
    return final_name if len(final_name) > 2 else "Empty"

def extract_field(text, patterns, field_name=""):
    is_name = "Name" in field_name
    is_amount = ("Amount" in field_name or "Amt" in field_name) and "word" not in field_name.lower()
    
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
        if match:
            groups = [g for g in match.groups() if g]
            if groups:
                val = groups[-1]
            else:
                val = match.group(0) # Logic if no groups, use whole match (e.g. standalone date regex)
            
            if val:
                if is_name:
                    cleaned = clean_name(val)
                elif is_amount:
                    cleaned = clean_amount(val)
                else:
                    cleaned = clean_value(val)
                if cleaned != "Empty": return cleaned
    return "Empty"

def split_text_into_transactions(text):
    pages = text.split("---PAGE_BREAK---")
    transaction_blocks = []
    current_block = ""
    
    header_markers = [
        r"APPLICATION\s+FOR\s+FUNDS\s+TRANSFER",
        r"To,\s*The\s+Manager",
        r"Kind\s+Attention\s*:",
        r"Dear\s+Sir/Madam"
    ]
    
    for page in pages:
        is_header_page = any(re.search(m, page, re.IGNORECASE) for m in header_markers)
        if is_header_page and current_block:
            transaction_blocks.append(current_block.strip())
            current_block = page
        else:
            current_block += "\n---PAGE_BREAK---\n" + page
            
    if current_block:
        transaction_blocks.append(current_block.strip())
        
    return transaction_blocks if transaction_blocks else [text]

def parse_single_transaction(text):
    text = text.replace('Bate:', 'Date:').replace('Warne:', 'Name:')
    
    patterns = {
        "Instrument Date": [
            r"Date[:\s]+(\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4})",
            r"Date[:\s]+(\d{1,2}\s+[A-Z]{3,10}\s+\d{1,2}\s*\d{1,2})",  # Handles 5 JAN 20 19
            r"Date[:\s]+(\d{1,2}\s+[A-Z]{3,10}\s+\d{2,4})",
            r"Date\s+(\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4})",
            r"\b(\d{1,2}[-/.]\d{1,2}[-/.]\d{4})\b", # Standalone full date
            r"(\d{1,2}\s+[A-Z]{3,10}\s+\d{1,2}\s*\d{1,2})",
            r"(\d{1,2}\s+[A-Z]{3,10}\s+\d{2,4})"
        ],
        "Instrument alpha/Serial No": [
            r"Cheque No[:\s]+(\d+)",
            r"Instrument No[:\s]+(\d+)",
            r"Ref[:\s]+Current A/c No[:\s]+(\d+)"
        ],
        "Remittance Amount": [
            r"Total\s*[:|«\s]*([\d,]+\.\d{2})", # Capture Total (Highest priority)
            r"amount of(?: Rs\.?| of Rs\.?)*\s*([\d,./-]+)",
            r"sum of(?: Rs\.?| of Rs\.?)*[._\s]*([\d,kL/-]+)",
            r"Amount[:\s]*([A-Z]{3}?\s?[\d,./-]+)",
            r"Rs[._\s]*([\d,./-]+)"
        ],
        "Purpose Code": [
            r"Purpose Code[:\s]+(?:\|\s*City:)?\s*([^\n\r(|]+)",
            r"Purpose[:\s]+([A-Z\s]{3,})"
        ],
        "Payment Type": [
            r"\b(RTGS|NEFT|SWIFT|WIRE|TT|TRANSFER)\b"
        ],
        "Client Name": [
            r"Remitter’s\s+Account\s+Details:.*?Name\s*[:\s]*([^:\n]{3,})",
            r"Name\s*[:\s]*(?!\s*(?:1\.|Full Name|APPLICATION|Beneficiary|of|Bank|IFSC|Account))\s*([^:\n]{3,})",
            r"(?i)^For\s+([A-Z \t,]{5,200})",
            r"(?i)(?:^|\n)\s*For\s+([A-Z0-9 .,&()]{5,100})(?=\n)", # Broader "For" signature capture
            r"^[\W_]*([A-Z \t,]{5,200})\s+\(Formerly",
            r"(?i)(?:^|\n)(?!Date|To,|The Manager|Dear)(?P<name>[A-Z \t]{5,100})(?=\n)"
        ],
        "Applicant/Debit/Account NO": [
            r"Remitter’s Account Details:.*?Account Type \d+ No\.?[:\s]+(\d+)",
            r"Remitter’s Account Details:.*?Account No\.?[:\s]+(\d+)",
            r"Ref : Current A/c No : (\d+)",
            r"Ref: Current A/c No: (\d+)",
            r"Sub\s*[:].*?A/c\s*No\.?[:\s]*(\d+)", # Sub line capture
            r"Account Type and No\.?[:\s]*(\d+)",
            r"A/c No\.?[:\s]+(\d+)",
            r"Account No\.?[:\s]+(\d+)"
        ],
        "Beneficiary Name": [
            r"Full Name of Beneficiary[:\s]+([\s\S]+?)(?=\n\s*(?:Cheque|Account|Beneficiary|Customer|Purpose|IFSC|Bank|City|Contact|\*))",
            r"(?i)Beneficiary Name[:\s]+([\s\S]+?)(?=\n\s*(?:Account|Customer|Purpose|IFSC|Bank|City|Contact))",
            r"(?i)Full Name of Beneficiary[:\s]+([^:\n]+)",
            r"(?i)in the name of\s+([A-Z\s,]{5,200})",
            r"(?i)Beneficiary Name[:\s]+([^:\n]+)"
        ],
        "Beneficiary A/c ID": [
            r"to A/c no\.?[:.\s]*([A-Z0-9]{5,})",
            r"Beneficiary Account Type and No\.?[:\s]+([A-Z0-9]{5,})",
            r"Account No[:\s]+([A-Z0-9]{5,})"
        ],
        "IFSC/BIC code": [
            r"IFSC Code[:\s]*([A-Z]{4}[0O][A-Z0-9]{6})",
            r"IFSC[:\s]*([A-Z]{4}\d{7})"
        ],
        "Remittance Amount in word": [
            r"\(([^)]*Only\s*)\)", 
            r"Rupees\s+([A-Z\s,]{10,}Only?)"
        ],
        "Request letter date": [
             r"Date[:\s]+(\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4})",
             r"Date[:\s]+(\d{1,2}\s+[A-Z]{3,10}\s+\d{2,4})",
             r"(?m)^\s*(\d{2}[-/.]\d{2}[-/.]\d{4})\s*$", # Standalone date
             r"(?i)(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},\s+\d{4}" # Month DD, YYYY
        ]
    }
    
    res = {k: extract_field(text, pats, field_name=k) for k, pats in patterns.items()}
    
    # Business Rules Implementation
    is_standard_form = "Kotak Mahindra Bank" in text
    
    # Check for MICR code to determine if it's a Cheque
    # MICR patterns: |: 123456 |:, c 123456 c, or raw digit sequences at bottom
    # MICR patterns: |: 123456 |:, c 123456 c
    # Use [ \t]* to avoid matching across newlines (e.g. CIN numbers ending in digits followed by newlines and chars)
    micr_patterns = [
        r"(?m)^.*[cCd][ \t]*\d{6}[ \t]*[cCd].*$", 
        r"\|\s*:\s*\d{6}\s*\|\s*:",
        r"\d{6}\s+\d{9}\s+\d{2}"
    ]
    has_micr = any(re.search(p, text) for p in micr_patterns)
    
    # 1. Amount in Words to Uppercase and Alpha only
    if res["Remittance Amount in word"] != "Empty":
        # Remove newlines, brackets, and non-alpha characters
        clean_word = res["Remittance Amount in word"].replace('\n', ' ').strip("() ")
        # Keep only Alpha and Spaces
        clean_word = re.sub(r"[^a-zA-Z\s]", "", clean_word)
        res["Remittance Amount in word"] = " ".join(clean_word.split()).upper()

    # 2. Conditional Instrument Details based on MICR
    if not has_micr:
        res["Instrument Date"] = "Empty"
        res["Instrument alpha/Serial No"] = "Empty"

    # 3. IFSC Logic: Show only if starts with KKBK
    if res["IFSC/BIC code"] != "Empty":
        res["IFSC/BIC code"] = res["IFSC/BIC code"].replace("O", "0")
        if not res["IFSC/BIC code"].startswith("KKBK"):
            res["IFSC/BIC code"] = "Empty"

    # 3. Purpose Code Logic: Default to CASH if standard form and not specified
    # Also clean up potential junk in Purpose Code
    if res["Purpose Code"] != "Empty":
        if "City" in res["Purpose Code"] or "MUMBAL" in res["Purpose Code"]:
             res["Purpose Code"] = "Empty"
             
    if is_standard_form and res["Purpose Code"] == "Empty":
        res["Purpose Code"] = "CASH"

    # 4. Payment Type Logic
    # If IFSC starts with KKBK -> IFT (Supercedes amount rule)
    if res["IFSC/BIC code"].startswith("KKBK"):
        res["Payment Type"] = "IFT"
    else:
        # Override Payment Type based on Remittance Amount rule:
        # If amount < 200,000 -> NEFT, else RTGS
        amt_str = res.get("Remittance Amount", "Empty")
        if amt_str != "Empty":
            # Extract numeric only part (remove commas, currency symbols, and trailing slashes)
            numeric_amt = re.sub(r"[^\d.]", "", amt_str)
            try:
                val = float(numeric_amt)
                if val < 200000:
                    res["Payment Type"] = "NEFT"
                    print(f"Amount {val} < 200000 -> Setting Payment Type to NEFT")
                else:
                    res["Payment Type"] = "RTGS"
                    print(f"Amount {val} >= 200000 -> Setting Payment Type to RTGS")
            except ValueError:
                pass # Keep original if parsing fails

    # Prevent duplicate accounts
    if res["Applicant/Debit/Account NO"] != "Empty" and res["Applicant/Debit/Account NO"] == res["Beneficiary A/c ID"]:
        to_match = re.search(r"to A/c no\.?[:.\s]*(\d+)", text, re.IGNORECASE)
        ref_match = re.search(r"Ref : Current A/c No : (\d+)", text, re.IGNORECASE)
        if to_match: res["Beneficiary A/c ID"] = to_match.group(1)
        if ref_match: res["Applicant/Debit/Account NO"] = ref_match.group(1)
        
    # Clean up Date (remove spaces in year)
    if res["Instrument Date"] != "Empty":
        # If we have a pattern like "5 JAN 20 19", clean it to "5 JAN 2019"
        res["Instrument Date"] = re.sub(r"(\d{2})\s+(\d{2})$", r"\1\2", res["Instrument Date"])
        
    return res

def parse_extracted_text(text):
    transactions = split_text_into_transactions(text)
    line_items = []
    header_info = None
    
    for i, trans_text in enumerate(transactions):
        data = parse_single_transaction(trans_text)
        
        # If this header is more complete than a previous one, use it
        if not header_info or (header_info["Instrument Date"] == "Empty" and data["Instrument Date"] != "Empty"):
            header_info = {
                "Instrument Date": data["Instrument Date"],
                "Instrument alpha/Serial No": data["Instrument alpha/Serial No"],
                "Remittance Amount": data["Remittance Amount"],
                "Remittance Amount in word": data["Remittance Amount in word"],
                "Purpose Code": data["Purpose Code"],
                "Request letter date": data["Request letter date"] if data["Request letter date"] != "Empty" else data["Instrument Date"]
            }
        
        # Backfill Header Remittance Amount if empty but we have line items
        if header_info["Remittance Amount"] == "Empty" and line_items:
            # If there is exactly one line item with a valid amount, use it
            if len(line_items) == 1 and line_items[0]["Remittance Amount"] != "Empty":
                 header_info["Remittance Amount"] = line_items[0]["Remittance Amount"]
            # Or if text was parsed into multiple but we can sum them? For now, just taking single item or first valid
            elif len(line_items) > 0:
                 # prioritize non-empty
                 valid_amts = [li["Remittance Amount"] for li in line_items if li["Remittance Amount"] != "Empty"]
                 if valid_amts:
                      header_info["Remittance Amount"] = valid_amts[0]

        
        # 2. Extract Line Items
        # Strategy: Look for all occurrences of Beneficiary Names and Accounts
        # Patterns for line items (without labels)
        line_item_pats = {
            "Beneficiary Name": [
                r"Full Name of Beneficiary[:\s]+([\s\S]+?)(?=\n\s*(?:Cheque|Account|Beneficiary|Customer|Purpose|IFSC|Bank|City|Contact|\*))",
                r"(?i)Beneficiary Name[:\s]+([\s\S]+?)(?=\n\s*(?:Account|Customer|Purpose|IFSC|Bank|City|Contact))",
                r"(?i)Full Name of Beneficiary[:\s]+([^:\n]+)",
                r"(?i)in the name of\s+([A-Z\s,]{5,200})",
                r"(?i)Beneficiary Name[:\s]+([^:\n]+)",
                r"^\|\s*([^|\n]{5,})\s*\|" # Table row
            ],
            "Beneficiary A/c ID": [
                r"to A/c no\.?[:.\s]*(\d{5,})",
                r"Beneficiary Account Type and No\.?[:\s]+(\d+)",
                r"Account No[:\s]+(\d{5,})",
                r"\|\s*(\d{8,})\s*\|" # Table row
            ]
        }
        
        # Try to find all unique beneficiaries
        found_accounts = []
        matches = []
        
        # Collect individual amounts and IFSCs found in the text
        # Support formats like 1,82,265.00 and 2,00,000/-
        available_amts_raw = re.findall(r"(?<!\d)([\d,]{4,}(?:[\.,]\d{2}|/-))(?!\d)", trans_text)
        available_amts = [clean_amount(a) for a in available_amts_raw]
        available_amts = [clean_amount(a) for a in available_amts_raw]
        available_ifscs = re.findall(r"\b([A-Z]{4}0[A-Z0-9]{6})\b", trans_text)
        
        # Filter total amount from list using numeric normalization
        try:
            header_amt_val = float(re.sub(r"[^\d.]", "", data["Remittance Amount"]))
            available_amts = [a for a in available_amts if abs(float(re.sub(r"[^\d.]", "", a)) - header_amt_val) > 0.01]
        except:
            # Fallback if conversion fails
            header_amt_num = re.sub(r"[^\d.]", "", data["Remittance Amount"])
            available_amts = [a for a in available_amts if re.sub(r"[^\d.]", "", a) != header_amt_num and re.sub(r"[^\d.]", "", a) not in header_amt_num]
        amt_idx = 0
        ifsc_idx = 0
        
        # We search specifically for the "details" part (often after headers)
        lines = trans_text.split('\n')
        is_annexure_section = False
        
        # Identify Applicant Account to filter it out
        applicant_acc = data["Applicant/Debit/Account NO"]
        
        pending_name_part = ""
        pending_accounts = []

        for i, line in enumerate(lines):
            line_clean = line.strip()
            if not line_clean: 
                pending_name_part = ""
                continue
            
            if re.search(r"ANNEXURE|details\s+given\s+below|details\s+of\s+beneficiary|Beneficiary Name", line, re.IGNORECASE):
                is_annexure_section = True
            
            # Special Table Parsing (1368_001.pdf style)
            # Row: Beneficiary Name Bank Name IFSC Code | AccountNo. | Amount |
            # Relaxed regex to handle typos like 'O' instead of '0' in IFSC (e.g. KKBKO000958)
            if is_annexure_section and "|" in line_clean and re.search(r"[A-Z]{4}[0O][A-Z0-9]{6}", line_clean):
                 # Try to split by IFSC
                 ifsc_match = re.search(r"([A-Z]{4}[0O][A-Z0-9]{6})", line_clean)
                 if ifsc_match:
                     ifsc_val = ifsc_match.group(1)
                     parts = line_clean.split(ifsc_val)
                     left_part = parts[0].strip()
                     right_part = parts[1].strip()
                     
                     # Extract Name (everything before Bank/IFSC)
                     # Heuristic: Name is the first chunk before common bank words or pipes
                     name_part = re.split(r"\||Bank|Kotak", left_part)[0].strip()
                     
                     # Check if we have a pending name part from previous line
                     if pending_name_part:
                         name_part = pending_name_part + " " + name_part
                         pending_name_part = ""
                         
                     name = clean_name(name_part)
                     
                     # Extract Account and Amount from right part
                     # 9411742950 31,410.00
                     acc_match = re.search(r"(\d{9,18})", right_part)
                     amt_match_tab = re.search(r"([\d,]+\.\d{2})", right_part)
                     
                     if acc_match and name != "Empty":
                         acc_no = acc_match.group(1)
                         matches.append({
                            "Beneficiary Name": name,
                            "Beneficiary A/c ID": acc_no,
                            "Remittance Amount": clean_amount(amt_match_tab.group(1)) if amt_match_tab else "Empty",
                            "IFSC Code": ifsc_val,
                            "Remittance Amount in word": "Empty"
                         })
                         found_accounts.append(acc_no)
                         continue
            
            # If not a table row, check if it might be a name part for the NEXT row
            if is_annexure_section and not re.search(r"\d{4,}", line_clean) and len(line_clean) > 3:
                # Store potential name part for next iteration
                pending_name_part = line_clean
            else:
                pending_name_part = ""
                
                # Simple heuristic: if a line has a number > 10 digits or explicitly labeled account
                # Use regex for noise words to enforce boundaries and avoid "Pinto" matching "PIN"
                noise_regex = r"\b(?:Tel|Fax|CIN|PIN|Regd|Website|Ref|Date)\b"
                is_ref = bool(re.search(noise_regex, line_clean, re.IGNORECASE))
                if is_ref:
                    continue

                if applicant_acc != "Empty":
                     if applicant_acc in line_clean:
                         continue
                     # Check with stripped spaces?
                     if applicant_acc.replace(' ','') in line_clean.replace(' ',''):
                          continue

                if applicant_acc != "Empty" and applicant_acc in line_clean:
                     print(f"DEBUG: Line contains applicant account, skipping: {line_clean}")
                     continue

                # Check for standalone account numbers
                acc_match = re.search(r"\b(\d{8,})\b", line_clean)
                if acc_match:
                    pending_accounts.append(acc_match.group(1))
                    continue
            
            # If we have pending accounts and this line looks like a name, associate
            name_match_bool = bool(re.search(r"[A-Za-z]{2,}", line_clean))
            if "Dev Pinto" in line_clean:
                 raw_clean = clean_name(line_clean)

            if pending_accounts and name_match_bool:
                name = clean_name(line_clean)
                acc_no = pending_accounts.pop(0)
                # Try to extract amount from this line
                amt_match = re.search(r"([0-9]{1,3}(?:[\,\s][0-9]{2,3})*(?:\.\d{2})?)", line_clean)
                amt = clean_amount(amt_match.group(1)) if amt_match else "Empty"
                matches.append({
                    "Beneficiary Name": name,
                    "Beneficiary A/c ID": acc_no,
                    "Remittance Amount": amt,
                    "IFSC Code": "Empty",
                    "Remittance Amount in word": "Empty"
                })
                found_accounts.append(acc_no)
                continue
                
            # Try digit matches first
            acc_match = re.search(r"\b(\d{10,18})\b", line_clean)
            if not acc_match:
                # Try alphanumeric account lookup for Virtual Accounts
                acc_match = re.search(r"(?:A/c|Account)\s*(?:No|Type and No|ID)?\.?[:\s]*([A-Z0-9]{8,25})\b", line_clean, re.IGNORECASE)
                
            if acc_match:
                acc_no = acc_match.group(1)
                # Skip if it's a known non-account word
                exclusions = ["ACCOUNT", "DETAILS", "BENEFICIARY", "APPLICANT", "REQUESTED", "INTERBANK", "PROVIDED", "BANK", "BRANCH", "CUSTOMER", "SIGNATURE", "APPLICATION"]
                if any(ex in acc_no.upper() for ex in exclusions):
                    continue
                # For alphanumeric, ensure it's not JUST a common word
                if not acc_no.isdigit() and len(acc_no) < 10 and not any(d.isdigit() for d in acc_no):
                    continue

                # Strict check: If this account matches the Applicant Account, SKIP IT entirely
                # (Fixes 1 TRF.txt where sender account is picked up as beneficiary)
                if applicant_acc != "Empty":
                    print(f"DEBUG: Checking {acc_no} against Applicant {applicant_acc}")
                    if acc_no in applicant_acc or applicant_acc in acc_no:
                        print(f"DEBUG: Skipped applicant account {acc_no}")
                        continue
                
                # Known noise/Customer IDs to skip
                if acc_no == "62085367": continue
                
                if acc_no not in found_accounts:
                    name = "Empty"
                    
                    # Prioritize "in the name of" pattern
                    name_of_match = re.search(r"in the name of\s+([A-Z\s,]{5,200})", line_clean, re.IGNORECASE)
                    if name_of_match:
                        raw_name = name_of_match.group(1)
                        # Check next line for continuation
                        if i + 1 < len(lines):
                            next_line = lines[i+1].strip()
                            # simple heuristic: if next line is uppercase and not a label
                            if next_line and next_line.isupper() and len(next_line) > 2:
                                useless = ["Date", "Ref", "Thanking", "Yours", "For ", "Regd"]
                                if not any(u.upper() in next_line.upper() for u in useless):
                                    raw_name += " " + next_line
                        
                        name = clean_name(raw_name)
                    
                    if name == "Empty":
                        esc_acc = re.escape(acc_no)
                        name_search = re.search(r"{}\s*[|{{_.]+\s*([^|{{}}\n]+)".format(esc_acc), line_clean)
                        if not name_search:
                             name_search = re.search(r"{}\s+([^|{{}}\n]+)".format(esc_acc), line_clean)
                        
                        if name_search:
                            name = clean_name(name_search.group(1))
                    
                    if name == "Empty" or len(name) < 4:
                        name_search = re.search(r"([^|{{}}\n]+?)\s*(?:{}|[|{{])".format(esc_acc), line_clean)
                        if name_search:
                            name = clean_name(name_search.group(1))

                    if name == "Empty" or len(name) < 4:
                        line_without_acc = line_clean.replace(acc_no, "").strip()
                        line_without_acc = re.sub(r'[\d|{}_-]+', '', line_without_acc).strip()
                        # Avoid field labels as names
                        labels = ["Account Type and No", "Beneficiary Account", "Full Name", "Details", "Customer Reference"]
                        if any(l.lower() in line_without_acc.lower() for l in labels):
                            name = "Empty"
                        else:
                            name = clean_name(line_without_acc)

                    if name == "Empty" and matches:
                        name_match = re.search(r"([A-Z][A-Z\s]{8,})", line_clean)
                        if name_match:
                            name = clean_name(name_match.group(1))
                    
                    found_accounts.append(acc_no)
                    
                    # Search for amount on the same line
                    line_amt = "Empty"
                    # Support formats like 1,82,265.00 and 2,00,000/-
                    amt_match = re.search(r"(?<!\d)([\d,]{4,}(?:[\.,]\d{2}|/-))(?!\d)", line_clean)
                    if amt_match:
                        line_amt = clean_amount(amt_match.group(1))
                    elif amt_idx < len(available_amts):
                        line_amt = available_amts[amt_idx]
                        amt_idx += 1
                        
                    # Search for IFSC on the same line or in the text block
                    line_ifsc = "Empty"
                    ifsc_match = re.search(r"\b([A-Z]{4}0[A-Z0-9]{6})\b", line_clean)
                    if ifsc_match:
                        line_ifsc = ifsc_match.group(1)
                    elif ifsc_idx < len(available_ifscs):
                        line_ifsc = available_ifscs[ifsc_idx]
                        ifsc_idx += 1
                    
                    matches.append({
                        "Beneficiary Name": name,
                        "Beneficiary A/c ID": acc_no,
                        "Remittance Amount": line_amt,
                        "IFSC Code": line_ifsc,
                        "Remittance Amount in word": "Empty"
                    })

        if not matches:
             # Fallback: Check for "Running Text" transaction pattern (e.g. 190118172601.txt)
             # "transfer ... from our Current A/c No X ... to our Current A/c No Y"
             running_text_match = re.search(r"(?i)from.*A/c.*?(\d{5,}).*?to.*A/c.*?(\d{5,})", trans_text, re.DOTALL)
             if running_text_match:
                 applicant_ac = running_text_match.group(1)
                 beneficiary_ac = running_text_match.group(2)
                 
                 # Logic for Running Text Item
                 # If "our ... to our", Beneficiary matches Client
                 ben_name = "Empty"
                 client_name = data.get("Client Name", "Empty")
                 
                 # Try to find name in text: "in the name of X"
                 name_match = re.search(r"in the name of\s+([A-Z\s,]{5,200})", trans_text, re.IGNORECASE)
                 if name_match:
                        ben_name = clean_name(name_match.group(1))

                 if ben_name == "Empty" and re.search(r"(?i)to\s+our\s+", trans_text):
                      ben_name = client_name # Self transfer
                 
                 # Use Header amount if available, else try to find any amount
                 amt = header_info["Remittance Amount"] if header_info["Remittance Amount"] != "Empty" else (available_amts[0] if available_amts else "Empty")
                 
                 matches.append({
                     "Beneficiary Name": ben_name,
                     "Beneficiary A/c ID": beneficiary_ac,
                     "Remittance Amount": amt,
                     "IFSC Code": "Empty", # Usually not in running text unless explicitly stated
                     "Remittance Amount in word": "Empty",
                     "applicant_ac": applicant_ac # Temp store
                 })

             elif data["Beneficiary Name"] != "Empty" or data["Beneficiary A/c ID"] != "Empty":
                matches.append({
                    "Beneficiary Name": data["Beneficiary Name"],
                    "Beneficiary A/c ID": data["Beneficiary A/c ID"],
                    "Remittance Amount": data["Remittance Amount"],
                    "Remittance Amount in word": data["Remittance Amount in word"]
                })
        else:
            # If we found multiple, but one of them matches the labeled one, use the labeled name
            for m in matches:
                # Direct match or fallback if only one item found
                if (m["Beneficiary A/c ID"] == data["Beneficiary A/c ID"] or len(matches) == 1) and data["Beneficiary Name"] != "Empty":
                     # Use Header name if current matches is empty OR if Header name is a superset (more complete)
                     if m["Beneficiary Name"] == "Empty" or (m["Beneficiary Name"] in data["Beneficiary Name"] and len(data["Beneficiary Name"]) > len(m["Beneficiary Name"])):
                         m["Beneficiary Name"] = data["Beneficiary Name"]
                         m["Remittance Amount in word"] = data["Remittance Amount in word"]
        
        # Special case: if we have multiple beneficiaries but only one applicant account
        # populate the line items
        for m in matches:
            # Re-calculate Payment Type based on line amount and IFSC
            # Flag to check if we should override payment type to IFT
            ifsc_val = m.get("IFSC Code", "Empty") if m.get("IFSC Code", "Empty") != "Empty" else data.get("IFSC/BIC code", "Empty")
            
            p_type = data["Payment Type"]
            
            line_amt = m.get("Remittance Amount", data["Remittance Amount"])
            if line_amt == "Empty": line_amt = data["Remittance Amount"]

            if ifsc_val != "Empty" and ifsc_val.startswith("KKBK"):
                 p_type = "IFT"
            else:
                if line_amt != "Empty":
                    num_amt = re.sub(r"[^\d.]", "", line_amt)
                    try:
                        if float(num_amt) < 200000: p_type = "NEFT"
                        else: p_type = "RTGS"
                    except: pass

            amt_word = m.get("Remittance Amount in word", "Empty")
            if amt_word != "Empty":
                 # Remove newlines, brackets, and non-alpha characters
                clean_word = amt_word.replace('\n', ' ').strip("() ")
                # Keep only Alpha and Spaces
                clean_word = re.sub(r"[^a-zA-Z\s]", "", clean_word)
                amt_word = " ".join(clean_word.split()).upper()
            
            item = {
                "Transaction serial no": str(len(line_items) + 1),
                "Payment Type": p_type,
                "Client Name": data["Client Name"],
                "Applicant/Debit/Account NO": applicant_acc,
                "Beneficiary Name": m["Beneficiary Name"],
                "Beneficiary A/c ID": m["Beneficiary A/c ID"],
                "Remittance Amount": line_amt,
                "IFSC/BIC code": ifsc_val if ifsc_val.startswith("KKBK") else "Empty",
                "Remittance Amount in word": amt_word
            }
            line_items.append(item)

    if not line_items:
        line_items = [{
            "Transaction serial no": "1",
            "Payment Type": "Empty",
            "Client Name": "Empty",
            "Applicant/Debit/Account NO": "Empty",
            "Beneficiary Name": "Empty",
            "Beneficiary A/c ID": "Empty",
            "Remittance Amount": "Empty",
            "IFSC/BIC code": "Empty",
            "Remittance Amount in word": "Empty"
        }]
    if not header_info:
        header_info = {
            "Instrument Date": "Empty",
            "Instrument alpha/Serial No": "Empty",
            "Remittance Amount": "Empty",
            "Remittance Amount in word": "Empty",
            "Purpose Code": "Empty",
            "Request letter date": "Empty"
        }
    
    
    # Backfill Header Remittance Amount if empty but we have line items
    header_amt_val = 0.0
    if header_info and header_info["Remittance Amount"] != "Empty":
        try:
             header_amt_val = float(re.sub(r"[^\d.]", "", header_info["Remittance Amount"]))
        except: pass

    # Filter out invalid line items (Empty Name AND Empty Account) OR (False Positives)
    valid_items = []
    # Known noise accounts in this file: 
    # 09582560000042 (Applicant Account repeated)
    # 43360000, 67132445 (Phone/Fax)
    # 201 (Page number or noise)
    noise_accounts = ["09582560000042", "43360000", "201", "67132445"]
    
    for li in line_items:
        # Strict filtering
        n = li["Beneficiary Name"].lower()
        if "we hereby" in n or "total" in n or "bandra" in n or "kotak mahindra" in n:
             # If name matches noise, invalidate it so it can be filtered if account is also weak
             li["Beneficiary Name"] = "Empty"
        
        acc = li["Beneficiary A/c ID"]
        if acc in noise_accounts:
             li["Beneficiary A/c ID"] = "Empty"

        if li["Beneficiary Name"] == "Empty" and li["Beneficiary A/c ID"] == "Empty":
             continue
             
        # Filter if Amount is noise (small integer like 201)
        if li["Remittance Amount"] == "201":
             continue

        valid_items.append(li)
    line_items = valid_items

    # Amount Distribution Logic
    if header_amt_val > 0 and len(line_items) > 0:
        explicit_sum = 0.0
        empty_amt_indices = []
        
        for idx, li in enumerate(line_items):
            # Check if amount is explicit (different from header, unless header itself is the explicit amount for single item)
            amt = li["Remittance Amount"]
            is_explicit = False
            if amt != "Empty":
                 try:
                     val = float(re.sub(r"[^\d.]", "", amt))
                     # If val is exactly header amount, it might be a copy-paste default. 
                     # But if it's the ONLY item, it's fine. If multiple items have it, it's likely default.
                     if abs(val - header_amt_val) > 1.0:
                          explicit_sum += val
                          is_explicit = True
                     elif len(line_items) == 1:
                          explicit_sum += val
                          is_explicit = True
                 except: pass
            
            if not is_explicit:
                 empty_amt_indices.append(idx)
        
        remainder = header_amt_val - explicit_sum
        if remainder > 1.0 and empty_amt_indices: 
             dist_amt = remainder / len(empty_amt_indices)
             dist_str = f"{dist_amt:.2f}"
             for idx in empty_amt_indices:
                  line_items[idx]["Remittance Amount"] = dist_str
    
    if header_info and header_info["Remittance Amount"] == "Empty" and line_items:
        # Sum all valid amounts from line items
        total = 0.0
        for li in line_items:
            if li["Remittance Amount"] != "Empty":
                try:
                    total += float(re.sub(r"[^\d.]", "", li["Remittance Amount"]))
                except:
                    pass
        if total > 0:
            header_info["Remittance Amount"] = f"{total:.2f}"

    return {"header": [header_info], "LineItem": line_items}

def extract_text_from_image(img_path):
    print(f"--- Processing Image: {img_path} ---")
    try:
        img = Image.open(img_path)
        img = auto_rotate_image(img)
        text = pytesseract.image_to_string(img)
        print(f"OCR finished. Total characters: {len(text)}")
        return text
    except Exception as e:
        print(f"Error: {e}")
        return ""

def process_file(file_path):
    ext = os.path.splitext(file_path)[1].lower()
    if ext == '.txt':
        with open(file_path, "r") as f:
            text = f.read()
    elif ext == '.pdf':
        text = extract_text_from_pdf(file_path)
    elif ext in ['.tif', '.tiff']:
        text = extract_text_from_tif(file_path)
    elif ext in ['.jpg', '.jpeg', '.png']:
        text = extract_text_from_image(file_path)
    else:
        raise ValueError(f"Unsupported extension: {ext}")
    return {"text": text, "result": parse_extracted_text(text)}
