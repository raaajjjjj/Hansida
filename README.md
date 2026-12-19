# 📚 Hansida — WhatsApp AI Study Assistant

An always-ready **WhatsApp AI study mentor** built with **FastAPI**, **Groq (`openai/gpt-oss-120b` + Whisper voice transcription)**, **Gemini (`gemini-3.5-flash-lite` / `gemini-3.1-flash-lite` fallback & image vision)**, and **ChromaDB (ONNX `all-MiniLM-L6-v2`)**.

## Features

- **Document RAG:** Upload `PDF` (with Tesseract OCR fallback), `DOCX`, `PPTX`, `CSV`, `XLSX`, `TXT`, `JSON`, or images and ask grounded questions with excerpt citations (`[Excerpt #N]`).
- **Voice Notes:** Send WhatsApp voice messages—automatically transcribed via Groq Whisper (`whisper-large-v3-turbo`) and routed into active study modes.
- **Live Academic Research (`/research`):** Searches **arXiv**, **OpenAlex**, and **Wikipedia** in real time for verified papers, citations, and clickable links with interactive follow-up buttons.
- **Build & Debug Assistant (`/build`):** Scaffolds clean architectures, starter code, and test plans, or debugs pasted tracebacks with 1-tap *Starter Code* / *Test Plan* buttons.
- **Planner & Persistent Checklist (`/plan`, `/tasks`, `/done N`):** Builds realistic study/project roadmaps and saves interactive milestone checklists in SQLite.
- **Safe Math Evaluator (`/calc`):** Exact AST-validated calculator (`sqrt`, `comb`, `perm`, `log`, trigonometry) without arbitrary code execution.
- **Interactive Study Modes:**
  - 📝 **Quiz Me:** 5 conceptual MCQs with interactive option selector, instant explanations, and score tracking.
  - 🃏 **Flashcards:** 8 active-recall cards with memory hooks and button navigation.
  - ⚡ **Quick Revision:** High-yield exam cheat sheet (takeaways, formulas, exam traps, 30-second recall checklist).
  - 🎓 **Teach Me:** Intuition-first explanation, concrete example, exam trap, and self-check prompt.
  - 🚀 **Project Ideas:** Practical, resume-ready build ideas.
- **Production Reliability:** Immediate `200 OK` webhook acknowledgment with background task execution, SQLite-backed `msg_id` deduplication, persistent multi-turn chat memory, Meta `X-Hub-Signature-256` verification, and WhatsApp-native Markdown formatting + message chunking.

## Cloud Deployment (Not on Your PC)

### Option 1: Render (Free Cloud Web Service, No Credit Card)
1. Fork/push this repository to GitHub (includes `Dockerfile` and `render.yaml`).
2. In **Render**, choose **New → Blueprint** (or **New → Web Service → Docker**) and connect `raaajjjjj/Hansida`.
3. Add environment variables from `.env.example` (`GROQ_API_KEY`, `GEMINI_API_KEY`, `WHATSAPP_TOKEN`, `PHONE_NUMBER_ID`, `VERIFY_TOKEN`, `APP_SECRET`).
4. In **Meta Developer Dashboard → WhatsApp → Configuration**, set Callback URL to `https://<your-service>.onrender.com/webhook` and Verify Token to `VERIFY_TOKEN`.
5. Use a **Meta System User Permanent Token** (so the WhatsApp token does not expire after 24 hours).

### Option 2: Always-On Cloud VM (Oracle Cloud Always Free / VPS)
```bash
git clone https://github.com/raaajjjjj/Hansida.git
cd Hansida
cp .env.example .env  # fill in keys
docker compose up -d --build
```

## Local Development & Tests

```bash
python -m venv .venv
.venv/Scripts/activate
pip install -r requirements.txt
pytest tests/ -v
uvicorn main:app --host 0.0.0.0 --port 8000
```
