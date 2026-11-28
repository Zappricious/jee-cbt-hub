---
title: JEE CBT Studio
emoji: 📝
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: 7860
pinned: false
---

# JEE CBT Studio — PDF to NTA Computer-Based Test Platform

Convert any Class 11 or 12 JEE PDF worksheet, DPP, or coaching mock paper into an authentic **NTA JEE Main & JEE Advanced Computer-Based Test (CBT)**, complete with high-DPI diagram cropping, KaTeX equation rendering, 3-tier answer key resolution, post-test analytics, and a shared **Public CBT Test Library**.

---

## Key Features

- **Intelligent PDF-to-CBT Pipeline (`PyMuPDF` + `SymPy` + optional `Gemini 2.5 Flash`)**:
  - **1-Column & 2-Column Layout Aware**: Reads multi-column coaching sheets (ALLEN, FIITJEE, PW, Sri Chaitanya, BYJU'S, MathonGo, etc.) in true question order.
  - **2D Spatial Math & KaTeX Reconstruction**: Converts stacked fractions, roots (`\sqrt[n]{...}`), subscripts/superscripts, matrices, and legacy SymbolMT/PUA encodings into clean KaTeX.
  - **Raster & Vector Diagram Cropping**: Extracts circuits, pulley FBDs, optics ray diagrams, geometric figures, and organic structures into crisp PNGs, plus per-question original PDF snapshots.
  - **Automatic Time & Marking Extraction + Smart Defaults**: Reads paper time/marking rules directly from the PDF or defaults to **3.5 minutes/question** and standard JEE Main (`+4/-1`, Numerical `+4/0`) / JEE Advanced (`+3/-1`, Multi-Correct `+4/+3/+2/+1/-2` partial marking, Numerical `+4/0`) schemes.
  - **3-Tier Answer Key & Solutions**:
    1. Embedded Answer Key / Solutions inside the uploaded PDF (including `PART # 01 / PART # 02` & multi-section keys)
    2. Separate Answer Key PDF upload (`POST /api/tests/{id}/answer-key-pdf`)
    3. Built-in SymPy + formula solver (or Gemini multimodal vision when `GEMINI_API_KEY` is provided)
- **Authentic NTA CBT Interface**:
  - Subject tabs (`Physics`, `Chemistry`, `Mathematics`), countdown timer with `<15m` / `<5m` alerts, Light & Dark theme toggle.
  - SCQ radio options, MCQ multi-select checkboxes with partial-marking indicator, Numerical **NTA Virtual On-Screen Keypad**.
  - Authentic NTA Question Palette shapes & live counts (`Not Visited`, `Not Answered`, `Answered`, `Marked for Review`, `Answered & Marked for Review`).
  - **View PDF Split Drawer** synced to the current question's PDF page with zoom & page controls, plus Question Paper & Instructions modals.
- **Post-Test Analysis Dashboard**:
  - Scorecard, Physics/Chemistry/Mathematics breakdown charts & table, **Weak Topics Diagnostic**, Time-Per-Question chart with Ideal Pace reference line, Step-by-Step KaTeX Solutions, and **Personalized Mistake Analysis** (*Rushed Mistake*, *Time Trap*, *Incomplete Partial Evaluation*, *Conceptual Gap*).
- **Public Student Test Library & Persistent Cloud Sync**:
  - Every uploaded PDF automatically joins the searchable, filterable SQLite-backed library with live attempt counts & average scores.
  - Optional zero-cost **Hugging Face Dataset Sync** (`HF_DATASET_REPO` + `HF_TOKEN`) persists all uploaded PDFs, cropped diagrams, tests, and student attempts across container restarts.

---

## Local Quick Start

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

cd frontend
npm install
npm run build
cd ..

uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

Open `http://127.0.0.1:8000`.

### Optional Gemini Multimodal Key
PDF parsing, diagram extraction, and SymPy symbolic solving work out of the box without any API key. To enable Gemini 2.5 Flash vision refinement & solutions, either:
- Set `GEMINI_API_KEY` in the environment (or Space/Render secrets), or
- Click **AI Key** in the top navigation bar and paste your key in the browser.

---

## Deploy Free on Hugging Face Spaces (Recommended — 16 GB RAM + Persistent Library)

Hugging Face Spaces provides **free Docker hosting with 16 GB RAM, 2 vCPUs, and 48-hour sleep timeout**, plus free persistent storage via a Hugging Face Dataset repository:

1. Create a **Dataset** repo on Hugging Face (e.g. `<your-username>/jee-cbt-library-data`) and generate a **Write** Access Token at `https://huggingface.co/settings/tokens`.
2. *(Optional)* Seed the dataset with your local curated library:
   ```bash
   export HF_DATASET_REPO="<your-username>/jee-cbt-library-data"
   export HF_TOKEN="hf_..."
   python scripts/sync_library_to_hf.py
   ```
3. Create a **Docker Space** on Hugging Face (`sdk: docker`, port `7860`) linked to this GitHub repository (or push directly to the Space's Git remote).
4. In Space **Settings -> Variables and secrets**, add:
   - `HF_DATASET_REPO` = `<your-username>/jee-cbt-library-data`
   - `HF_TOKEN` = `hf_...` *(Secret)*
   - *(Optional)* `GEMINI_API_KEY` = `...` *(Secret)*
5. Share your public Space URL (`https://huggingface.co/spaces/<your-username>/<space-name>` or `https://<your-username>-<space-name>.hf.space`).

---

## Alternative: Deploy Free on Render (`render.yaml` Blueprint)

This repository also includes a single-service **`render.yaml`** + **`Dockerfile`** configured for **Render's Free Web Service** tier (`healthCheckPath: /api/health`):

1. Push this repository (`jee-cbt-hub`) to GitHub.
2. Go to [Render Dashboard](https://dashboard.render.com/) -> **New +** -> **Blueprint** -> connect your GitHub repository.
3. Render reads `render.yaml`, builds the React frontend (`frontend/dist`) and Python FastAPI backend inside Docker, and exposes your live URL on the **Free** plan.
4. Add `HF_DATASET_REPO` and `HF_TOKEN` in Render Environment Variables if you want the uploaded library to persist across Render restarts.
