# BMC & Pitch Deck Evaluator (Prototype)

Prototipe awal sistem evaluasi & ranking proposal pitch deck berbasis PDF visual, rubrik atomik (0-3), dan Rule Engine deterministik.

## 1. Cara Menjalankan di Lokal

1. Pastikan Python 3.10+ sudah terpasang.
2. Buat virtual environment & install library:
   ```bash
   python3 -m venv venv
   source venv/bin/activate  # Windows: venv\Scripts\activate
   pip install -r requirements.txt
   ```
3. Salin `.env.example` menjadi `.env`, lalu masukkan `GEMINI_API_KEY` kamu di file `.env`:
   ```bash
   cp .env.example .env
   ```
   *(Jangan pernah commit file `.env` ke GitHub. File ini sudah otomatis diblokir di `.gitignore`.)*
4. Jalankan server Web App:
   ```bash
   uvicorn app.main:app --reload
   ```
5. Buka browser ke `http://127.0.0.1:8000`, lalu unggah 1 atau beberapa file PDF proposal untuk mulai testing.

## 2. Mengubah Bobot & Kriteria Rubrik

Buka `config/rubric.json` untuk mengubah bobot penilaian, syarat wajib (`mandatory_elements`), batas skor knockout (`knockout_max_score`), atau poin nilai tambah (A, B, C) tanpa perlu mengubah kode Python.

## 3. Cara Push ke GitHub

```bash
git init
git add .
git commit -m "Initial prototype BMC evaluator"
git branch -M main
git remote add origin https://github.com/USERNAME/NAMA-REPO.git
git push -u origin main
```
