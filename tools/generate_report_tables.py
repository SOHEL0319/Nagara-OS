import pandas as pd

df_m = pd.read_csv('dataset/CivicFix_EXP07_Challenge_Staging_Phase2/metadata/candidate_acquisition_manifest.csv')
screened = df_m[df_m['screening_result'] == 'CANDIDATE_SCREENED']

print("=== SCREENED CANDIDATES TABLE ===")
for idx, r in screened.iterrows():
    c_id = r['candidate_id']
    cat = r['category']
    orig = r['original_filename']
    dims = r['image_dimensions']
    lic = r['exact_license_name_version']
    creator = r['creator']
    sha = r['sha256']
    hamm = r['nearest_exclusion_hamming_distance']
    url = r['original_source_url']
    print(f"| `{c_id}` | `{cat}` | [{orig[:25]}...]({url}) | `{dims}` | `{lic}` | `{creator[:18]}` | `{sha}` | {hamm} |")

print("\n=== REJECTED CANDIDATES TABLE ===")
rejected = df_m[df_m['screening_result'] == 'REJECT']
for idx, r in rejected.iterrows():
    c_id = r['candidate_id']
    cat = r['category']
    orig = r['original_filename']
    reason = r['rejection_reason']
    print(f"| `{c_id}` | `{cat}` | `{orig[:35]}` | {reason} |")

