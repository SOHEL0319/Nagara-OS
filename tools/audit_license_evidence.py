import os
import re
from pathlib import Path

def audit_license_files():
    root = Path("c:/CivicFix_AI")
    ev_dir = root / "dataset" / "CivicFix_EXP07_Challenge_Staging_Phase2" / "license_evidence"
    files = sorted(list(ev_dir.glob("*.md")))
    print(f"Auditing {len(files)} license evidence files...")
    
    findings = []
    
    required_fields = [
        ('Candidate ID', r'\*\*Candidate ID:\*\*\s*`?([^`\n]+)`?'),
        ('Category', r'\*\*Category:\*\*\s*`?([^`\n]+)`?'),
        ('Original Filename', r'\*\*Original Filename:\*\*\s*`?([^`\n]+)`?'),
        ('Staged Filename', r'\*\*Staged Filename:\*\*\s*`?([^`\n]+)`?'),
        ('Repository', r'\*\*Repository:\*\*\s*([^\n]+)'),
        ('Original Source Page', r'\*\*Original Source Page:\*\*\s*(\S+)'),
        ('Direct Download URL', r'\*\*Direct Download URL:\*\*\s*(\S+)'),
        ('Creator / Photographer', r'\*\*Creator / Photographer:\*\*\s*([^\n]+)'),
        ('Credit Attribution', r'\*\*Credit Attribution:\*\*\s*([^\n]+)'),
        ('License Title', r'\*\*License Title:\*\*\s*([^\n]+)'),
        ('License Deed URL', r'\*\*License Deed URL:\*\*\s*(\S+)'),
        ('Access & Download Date', r'\*\*Access & Download Date:\*\*\s*([^\n]+)'),
        ('Image Dimensions', r'\*\*Image Dimensions:\*\*\s*([^\n]+)'),
        ('Raw File Size', r'\*\*Raw File Size:\*\*\s*([^\n]+)'),
        ('SHA-256 Hash', r'\*\*SHA-256 Hash:\*\*\s*`?([A-Fa-f0-9]{64})`?'),
        ('64-bit dHash', r'\*\*64-bit dHash:\*\*\s*`?([A-Fa-f0-9]{16})`?'),
        ('Nearest Exclusion Hamming Distance', r'\*\*Nearest Exclusion Hamming Distance:\*\*\s*(\d+)'),
        ('Screening Result', r'\*\*Screening Result:\*\*\s*`?([^`\n]+)`?')
    ]
    
    for f in files:
        cid = f.stem.replace("_license", "")
        text = f.read_text(encoding='utf-8')
        file_issues = []
        parsed = {}
        
        for field_name, pattern in required_fields:
            m = re.search(pattern, text)
            if not m:
                file_issues.append(f"MISSING_FIELD: {field_name}")
            else:
                val = m.group(1).strip()
                parsed[field_name] = val
                if val in ["", "UNKNOWN", "NONE", "null", "N/A"]:
                    if field_name not in ['Nearest Exclusion Hamming Distance']:
                        file_issues.append(f"INCOMPLETE_VALUE: {field_name} is '{val}'")
                        
        # Specific checks
        creator = parsed.get('Creator / Photographer', '')
        if "No machine-readable author" in creator:
            file_issues.append(f"WEAK_AUTHOR_PROVENANCE: {creator}")
            
        lic = parsed.get('License Title', '')
        if not any(k in lic for k in ['CC', 'Public domain', 'Public Domain', 'CC0']):
            file_issues.append(f"QUESTIONABLE_LICENSE: {lic}")
            
        source_url = parsed.get('Original Source Page', '')
        if not source_url.startswith('http'):
            file_issues.append(f"INVALID_SOURCE_URL: {source_url}")
            
        raw_url = parsed.get('Direct Download URL', '')
        if not raw_url.startswith('http'):
            file_issues.append(f"INVALID_DIRECT_URL: {raw_url}")
            
        findings.append((cid, f.name, parsed.get('License Title', ''), parsed.get('Creator / Photographer', ''), file_issues))
        
    print("\n--- LICENSE EVIDENCE AUDIT SUMMARY ---")
    issues_count = 0
    for cid, fname, lic, author, issues in findings:
        status = "PASS" if not issues else "FLAGGED"
        if issues:
            issues_count += 1
            print(f"[{status}] {cid} ({fname}) | Lic: {lic} | Author: {author[:30]}")
            for iss in issues:
                print(f"   -> {iss}")
        else:
            print(f"[{status}] {cid} | Lic: {lic} | Author: {author[:30]}")
            
    print(f"\nTotal files with flags/issues: {issues_count} / {len(findings)}")

if __name__ == '__main__':
    audit_license_files()

