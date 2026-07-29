# 📚 Hansida — WhatsApp Study Bot

An AI-powered WhatsApp study assistant that helps students learn through quizzes, flashcards, revision notes, and interactive document analysis.

## ✨ Features

| Feature | Description |
|---------|-------------|
| 📝 **Quiz** | Auto-generated MCQ quizzes from documents or any topic |
| 🃏 **Flashcards** | Front/back study cards for key concepts |
| ⚡ **Revision** | Exam-focused last-minute revision notes |
| 🎓 **Teach** | Clear topic explanations with examples |
| 🚀 **Projects** | Creative project ideas for any subject |
| 💬 **Chat** | Free-form Q&A with RAG-powered document context |
| 📄 **Document Upload** | Upload PDF, DOCX, PPTX, images, CSV, Excel |

## 🏗️ Architecture

```
User → WhatsApp → Meta API → FastAPI Webhook → Handler Router
                                                    ↓
                                            Feature Modules
                                          (quiz, flashcard, etc.)
                                                    ↓
                                        LLM (Groq → Gemini fallback)
                                                    ↓
                                            ChromaDB (RAG)
```

## 🚀 Quick Start

### 1. Clone & Setup
```bash
git clone <repo-url>
cd Hansida
python -m venv .venv
.venv\Scripts\activate        # Windows
pip install -r requirements.txt
```

### 2. Configure Environment
Create a `.env` file in the project root:
```env
GEMINI_API_KEY=your_gemini_key
WHATSAPP_TOKEN=your_whatsapp_token
PHONE_NUMBER_ID=your_phone_number_id
VERIFY_TOKEN=your_verify_token
APP_SECRET=your_app_secret
GROQ_API_KEY=your_groq_key
CHROMA_DB_PATH=./chromadb
```

### 3. Run the Server
```bash
python main.py
```
The server starts at `http://localhost:8000`.

### 4. Expose via ngrok (for development)
```bash
ngrok http 8000
```
Set the ngrok URL as your WhatsApp webhook: `https://<id>.ngrok.io/webhook`

## 📁 Project Structure

```
Hansida/
├── main.py                  # FastAPI server & webhook
├── config.py                # Settings & constants
├── requirements.txt         # Dependencies
├── core/
│   ├── llm.py              # LLM handler (Groq + Gemini fallback)
│   ├── document.py          # Multi-format document processor
│   ├── embeddings.py        # ChromaDB vector store & RAG
│   └── session.py           # SQLite-backed session manager
├── features/
│   ├── quiz.py              # MCQ quiz generation & scoring
│   ├── flashcard.py         # Flashcard generation & navigation
│   ├── revision.py          # Revision notes generator
│   ├── teach.py             # Teaching mode
│   ├── project.py           # Project idea generator
│   └── chat.py              # Free chat & topic routing
├── whatsapp/
│   ├── handler.py           # Message router (thin dispatcher)
│   ├── sender.py            # WhatsApp API message sender
│   └── parser.py            # Webhook payload parser
├── utils/
│   └── cleaner.py           # Text cleaning utilities
└── tests/
    ├── test_parsers.py      # Quiz/flashcard parser tests
    └── test_session.py      # Session management tests
```

## 🧪 Running Tests
```bash
pytest tests/ -v
```

## RAG PIPELINE 
```
Embed query → search ChromaDB using cosine similarity 
→ retrieve top-k chunks → send (query + chunks) to LLM → get answer
```

## 📜 License
MIT
