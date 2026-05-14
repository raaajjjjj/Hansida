import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from core.document import process_document

text = process_document("test.pdf")  # or .docx, .csv etc
print(text[:500])  # print first 500 chars
print(f"\n✅ Total characters: {len(text)}")
