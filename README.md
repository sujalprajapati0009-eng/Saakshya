# Saakshya: AI Evidence Q&A Assistant (Problem FOR06 — ForensicQuery: Ask Questions Across Evidence)

HACKDAY 2.0 · Problem statement **FOR06 (ForensicTech)**

Saakshya is a retrieval-based AI assistant for investigators. You upload case files such as FIRs, witness statements, chat exports, call records, bank records, server logs, email exports and PDF lab reports. Then you ask questions in plain English. Every answer is built only from the evidence, each sentence cites the exact file and location it came from, and when the evidence is not enough the system says so instead of guessing.

All data in this project is fictional. The demo case CR-2026-0417 (a customer data leak and UPI fraud at a made-up company) was created for this hackathon.

## What it does

1. **Cited answers.** Every sentence carries clickable citations such as S1 or S3. Each citation shows the source file, its precise location (row 14, lines 10-12, page 2 part 1, record 3) and the excerpt itself with the question's terms highlighted.
2. **Abstention.** Before answering, the system measures how much of the question the evidence actually covers. If coverage is too low, or the LLM finds the excerpts insufficient, it refuses and names the missing information (for example: *not found in the evidence: "blood", "group"*).
3. **Citation verification.** After the LLM answers, code checks every sentence. The citation must point to a real excerpt, every number and identifier in the sentence must appear in the cited text, and most key words must be supported. Each sentence is marked verified, weak, uncited or invalid, so hallucinations become visible.
4. **Evidence integrity.** A SHA-256 hash is recorded for every file at intake and the stored copy is made read-only. Re-verification runs on demand and automatically on every answer, so an excerpt from a tampered file is flagged. Exact duplicate uploads are detected and rejected.
5. **Tamper-evident audit log.** Every upload, integrity check and question is written to a hash-chained log in MySQL. Editing or deleting any row (for example in MySQL Workbench) is detected by "Verify audit chain".
6. **Hybrid search for forensic identifiers.** Keyword search (BM25) and vector search are combined with an identifier boost. Phone numbers, IPs, UPI IDs, emails, UTR numbers, account numbers and dates are normalised, so "9000011223" matches "+91 90000 11223".
7. **Entity cross-reference.** All identifiers in the case are listed with the files and locations they appear in. Identifiers that appear in two or more files are the links between pieces of evidence.
8. **Unified timeline.** Timestamps in six different formats across the files are normalised into one chronology, each linked back to its source.
9. **Evaluation script.** 15 test questions (10 answerable, 5 deliberately unanswerable) produce metrics you can put on your slides.

## Showcase features (v1.5)

**Overview dashboard.** The first tab shows the case at a glance: evidence files, identifiers, people identified, money moved and possible mule accounts, contradictions and integrity status, a list of key findings generated automatically from the evidence (each with buttons to ask about it or jump to the right tab), evidence by type and an activity-by-day chart.

**Ask by voice.** A microphone button next to the question box uses the browser's built-in speech recognition (Microsoft Edge or Google Chrome, internet needed). Speak in English (EN) or Hindi (HI); the words appear as you talk and the question is asked when you stop.

**Verifiable reports.** Every PDF report carries a QR code and a verification code (for example FQ-ABCD-2345) on its first page, and its SHA-256 is registered when it is issued. The public page /verify (no login needed) checks an uploaded PDF and answers GENUINE, MODIFIED or NOT RECOGNISED. Every check is written to the audit log.

## Accounts and privacy (v1.4)

Nobody can see the dashboard without logging in. The register page asks for first and last name, email, password, confirm password, country, state and city. Passwords must have at least 8 characters with a letter and a number, and are stored only as salted PBKDF2-SHA256 hashes (240,000 iterations), never as plain text. Logging in creates a 12-hour session; only a SHA-256 of the session token is stored. Five wrong passwords lock that email for 15 minutes. Every case belongs to the account that created it, and the backend returns "not found" for anyone else's cases, files, reports and audit entries. Registrations, logins, failed logins and logouts are written to the hash-chained audit log, and the audit actor always comes from the logged-in account. Cases that existed before accounts were added are given to the first account that registers.

## Automated features (v1.3)

**Automatic contradiction detector.** After every upload, a background job compares each statement paragraph with the most related records from other files and lists direct conflicts in the Contradictions tab, side by side. Both quotes are checked against the original text and anything the AI cannot back with real text is discarded. Needs a working AI key.

**One-click investigation report.** The "Generate report" button produces a PDF with the integrity status, a case summary, key people and identifiers with detected owners, the money trail, contradictions, a key timeline, every question asked, shield findings, an evidence register with full SHA-256 values and the audit-chain result. The PDF's own SHA-256 is recorded in the audit log. If "Mask identifiers" is on, the report is masked too.

**Automatic integrity monitor.** Every 20 seconds (INTEGRITY_INTERVAL) a background thread re-hashes all stored evidence and re-verifies the audit chain. A red alert banner appears in the app on its own, and "Integrity alert" / "Integrity restored" entries are written to the audit log. Demo: run `python tamper_demo.py tamper 7` and watch the banner appear without clicking anything.

**Prompt-injection shield.** Every uploaded file is scanned for text that tries to instruct the AI (for example "ignore previous instructions", "say the suspect is innocent", hidden base64 or zero-width characters). Flagged passages are marked in the Evidence vault, removed before anything is sent to the AI, and logged. Demo file: `sample_data/shield_test/13_office_note_INJECTION_TEST.txt`.

**Link graph.** Phones, UPI IDs, bank accounts, IPs and emails become an interactive network. Calls and money transfers have arrows, amounts are shown, and owners such as "Arjun Mehta" are detected automatically from phrases like "belongs to" or a statement header.

**Auto-suggested questions.** Each case gets investigative questions generated from its own data (most-linked phone, shared IP, possible mule account, statements to check, busiest day).

**Privacy mask.** One switch hides most of every phone number, account, UPI ID, email and IP on screen (for example +91 90••• •••23) for safe screen-sharing. Stored evidence is never changed.

**AI key checker.** Run `python check_llm.py` in the backend folder. It tells you exactly what is wrong with the key (missing, placeholder, quotes, cut off, rejected by Groq, no internet).

## Technology

The frontend is React 18 with Vite, in plain CSS. The backend is Python with FastAPI and SQLAlchemy. The database is MySQL, reached through PyMySQL. Retrieval uses rank-bm25 together with TF-IDF vectors from scikit-learn, or sentence-transformers if you install it. Answers come from any OpenAI-compatible LLM. The default is Groq's free API; Ollama works for fully offline use. PDF text is read with pypdf.

## Folder structure

```
forensicquery/
├── backend/
│   ├── app/
│   │   ├── main.py         API routes
│   │   ├── config.py       settings from .env
│   │   ├── database.py     MySQL connection, auto-creates the database
│   │   ├── models.py       tables: cases, documents, chunks, audit_log
│   │   ├── parsers.py      TXT/LOG/CSV/JSON/PDF -> citable chunks
│   │   ├── extract.py      identifiers, dates, tokenising
│   │   ├── retrieval.py    hybrid search + coverage scoring
│   │   ├── qa.py           answer, abstain, verify citations
│   │   ├── llm.py          Groq / Ollama client
│   │   ├── services.py     ingestion, SHA-256, entities, timeline
│   │   └── audit.py        hash-chained audit log
│   ├── seed_demo.py        loads the demo case
│   ├── eval.py             prints accuracy / abstention metrics
│   ├── tamper_demo.py      simulates evidence tampering for the demo
│   ├── requirements.txt
│   └── .env.example
├── frontend/               React app (src/components/*.jsx); dist/ is a ready-built copy
├── database/schema.sql     MySQL schema (created automatically, provided for reference)
├── sample_data/            the fictional case files
└── eval/questions.json     evaluation questions
```

## How to run it (Windows)

You need **Python 3.10 or newer**, **Node.js 18 or newer** and your **MySQL server running** (the one MySQL Workbench connects to). Check with `python --version` and `node --version`.

**Step 1: Backend setup (first time only).** Open a terminal in the `forensicquery\backend` folder:

```
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Open `.env` in Notepad and set `MYSQL_PASSWORD` to your MySQL root password. For Groq, also paste your key into `GROQ_API_KEY`. You can get a free key at https://console.groq.com/keys. If you have no key yet, set `LLM_PROVIDER=none`: the app still works and answers with exact cited evidence lines.

**Step 2: Load the demo case and start the backend.**

```
python seed_demo.py
uvicorn app.main:app --reload --port 8000
```

The first command creates the `forensicquery` database and its tables, then ingests the 12 demo files. Leave the second command running. You can check http://localhost:8000/api/health and see all endpoints at http://localhost:8000/docs.

**Step 3: Frontend.** Open a second terminal in `forensicquery\frontend`:

```
npm install
npm run dev
```

Then open **http://localhost:5173**. If npm gives you trouble, the backend also serves the ready-built frontend at http://localhost:8000.

**Every time after that**, you only need `venv\Scripts\activate` plus the `uvicorn` command in the backend folder, and `npm run dev` in the frontend folder.

On macOS or Linux, use `python3`, `source venv/bin/activate` and `cp .env.example .env` instead.

## Optional upgrades

**Semantic embeddings.** Run `pip install -r requirements-semantic.txt`. This downloads about 1-2 GB including PyTorch. The app detects it automatically, and the header pill changes to "Vectors: sentence-transformers".

**Fully offline LLM.** Install Ollama, run `ollama pull llama3.1:8b`, and set `LLM_PROVIDER=ollama` in `.env`. This makes a strong pitch point, because evidence never leaves the lab machine.

**Retired model.** If the Groq default model is retired, the app automatically switches to another available model. You can also set `LLM_MODEL` yourself.

## Demo script (about 4 minutes)

1. Open the Evidence vault. Show the 12 files, their types, chunk counts and SHA-256 hashes, then click **Verify integrity of all files**.
2. In Ask the evidence, click *"Who logged in to the database server from 203.0.113.45 on 14 March 2026?"*. Click a citation chip to jump to the exact log line, and point out the green verified ticks.
3. Ask *"Did Arjun Mehta talk to Kabir Sethi after January 2026?"* (needs the LLM). Arjun's statement says they met only once, but the WhatsApp chat and the call records show contact on 13-14 March. The assistant cites both sides of the contradiction.
4. Ask *"What is Arjun Mehta's blood group?"*. It abstains and names the missing terms, and that refusal is the feature.
5. Open Entities. +91 90000 11223 and 203.0.113.45 each appear in four files. Click **Ask about this**.
6. Open Timeline and filter by `arjun`. Logs, chats, bank records and statements written in different formats appear in one chronology.
7. **Tamper demo.** In a third terminal (venv active, backend folder), run `python tamper_demo.py list`, then `python tamper_demo.py tamper 7`. Click Verify in the Evidence vault and the file shows **TAMPERED**. Any answer citing it shows a warning. Run `python tamper_demo.py restore 7` afterwards.
8. **Audit tamper demo.** In MySQL Workbench run `UPDATE forensicquery.audit_log SET actor='someone' WHERE id=3;`. Then click **Verify audit chain** in the Audit log tab and the chain shows as broken at entry #3.

## Evaluation for your slides

With the backend venv active, run `python eval.py`. In extractive mode (no LLM) the current results on the demo case are 100% retrieval hit rate (10/10), 90% answer accuracy (9/10), 100% correct abstentions on unanswerable questions (5/5) and 0% false abstentions. Run it again with your Groq key and put both sets of numbers on the slide.

## Troubleshooting

"Access denied for user root": the password in `.env` is wrong. "Can't connect to MySQL server": start the MySQL service (Windows: Services → MySQL80 → Start). "cryptography is required": run `pip install cryptography`. If the frontend says it cannot reach the backend, make sure uvicorn is running on port 8000. If an answer shows "LLM unavailable", check the Groq key or your internet; the app falls back to extractive answers automatically. To start fresh, run `DROP DATABASE forensicquery;` in Workbench, delete `backend/storage`, and run `python seed_demo.py` again.

## Responsible use

This is a prototype for fictional or properly authorised, non-sensitive data. A flagged sentence or a contradiction found by the system is a lead for a human investigator to check against the original evidence. It is never proof of wrongdoing. Dates written as dd/mm are read day-first and all times are treated as IST.

## If we had more time

OCR for scanned documents and images, role-based access with digital signatures on the audit chain, a contradiction finder across statements (FOR07), perceptual hashing for near-duplicate images (FOR05), Hindi and regional-language questions, and a proper chain-of-custody transfer workflow (FOR03).
