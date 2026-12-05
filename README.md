# ASSYAREF.DEV | GITHUB RECON v2.0.0

**GLOBAL GITHUB REPOSITORY INTELLIGENCE & DISCOVERY TERMINAL**
*THINK • SEARCH • ANALYZE • DISCOVER*

Aplikasi CLI interaktif (Python + Rich) untuk mencari, menjelajah, dan menganalisis
repository GitHub milik siapa pun melalui **GitHub REST API dan Search API resmi**,
dengan tampilan *Tactical Intelligence Terminal*.

> Repository publik bisa dicari tanpa token. Repository private **hanya** terlihat
> bila token kamu memang sudah diberi akses oleh GitHub (milik sendiri, organisasi,
> collaborator, atau di-grant ke fine-grained token). Aplikasi ini tidak pernah
> mencoba melewati autentikasi, izin, SSO, atau batasan organisasi. Semua request
> bersifat read-only (`GET`).

---

## Fitur

| Menu | Modul | Isi |
|------|-------|-----|
| 01 | **Global Repository Search** | Pencarian utama: keyword, nama, deskripsi, README, topic, bahasa, user, org, URL repo, min stars/forks, tanggal dibuat/diupdate, lisensi, visibilitas. Mode *advanced query* menerima qualifier GitHub langsung (`stars:>100 language:Python topic:ai`). |
| 02 | Public Repository Search | Mesin yang sama, dikunci ke `is:public`, jalan tanpa token. |
| 03 | Private Repository Search | Repo private yang bisa diakses token: milik sendiri / organisasi / collaborator, lengkap dengan level permission (admin/maintain/push/triage/pull). |
| 04 | GitHub User Intelligence | Profil publik (nama, avatar URL, bio, lokasi, company, followers, following, tanggal bergabung, organisasi publik), language footprint, dan daftar repo publik yang bisa dibuka. |
| 05 | Organization Explorer | Profil org, semua repo yang boleh kamu lihat, distribusi bahasa, aktivitas, public members, dan daftar "my organizations". |
| 06 | Repository Intelligence | Dossier lengkap: owner, deskripsi, visibilitas, bahasa, stars, forks, watchers, issues, branch default, tanggal dibuat/diupdate, lisensi, topik, URL. |
| 07 | Source Code Explorer | Navigasi folder, tree penuh, README (markdown), file config, source dengan syntax highlight, metadata file, deteksi framework dan bahasa. Ada batas ukuran file. **Tidak ada kode yang dieksekusi.** |
| 08 | Branch Intelligence | Semua branch, default branch, status protected, commit SHA terbaru, dan perbandingan dua branch (ahead/behind, jumlah file, +/-). |
| 09 | Contributor Analysis | Ranking (ties berbagi peringkat), jumlah kontribusi, share %, URL profil, dan lookup profil publik. |
| 10 | Repository Analytics | Umur repo, aktivitas terakhir, status aktivitas, rasio fork:star, stars/tahun, distribusi bahasa (bytes), branch, contributor, dan aktivitas commit 30/90/365 hari. Hanya metadata, bukan penilaian keamanan. |
| 11 | Export Center | JSON, CSV (UTF-8 BOM untuk Excel), TXT, dan HTML report bertema gelap. File diberi timestamp di `exports/`. |
| 12 | Authentication Center | Tambah/validasi token, probe permission, multi-profile, ganti akun, sign out. Token disimpan terenkripsi. |
| 13 | API Monitor | Rate limit core/search/graphql, latency (avg/min/max/p95), error rate, error terakhir, status pagination, matriks penanganan HTTP 401/403/404/422/429/timeout, dan *live watch*. |
| 14 | Search History | Riwayat SQLite: filter per modul atau teks, ekspor, dan hapus. |
| 15 | System Configuration | Batas hasil, batas preview file, animasi, folder export, info sesi dan storage, reset cache/statistik. |

**Dashboard** menampilkan status sistem (API, autentikasi, akun, rate limit, sesi,
versi) dan statistik repository. Semua angka berasal dari respons API nyata atau
riwayat lokal (tabel `discovered_repos`) dan tidak pernah dikarang. Saat baru dipasang,
semua angka bernilai 0 sampai kamu melakukan pencarian.

### Cari cukup dengan keyword
- **Langsung dari terminal, tanpa menu:**
  ```powershell
  python main.py fastapi
  python main.py "react admin dashboard" -n 50 --sort stars
  python main.py zimbra --public --json
  ```
  Opsi: `-n` jumlah hasil, `--sort best|stars|forks|updated|created`, `--public` / `--private`, `--json`.
- **Di dalam aplikasi:** pilih menu `01` atau `02`, ketik keyword, lalu tekan ENTER, dan hasilnya langsung muncul.
  Ketik keyword berikutnya untuk mencari lagi. Ketik `+` untuk filter lanjutan, atau tekan ENTER kosong untuk kembali ke menu.
  Kamu juga bisa menempelkan URL repo (`https://github.com/owner/repo`) untuk langsung membuka detailnya.

### Navigasi keyboard
- `↑/↓` (atau `W/S`, `K/J`) untuk pindah, `ENTER` untuk memilih, ketik 2 digit kode untuk langsung lompat, `ESC` untuk kembali.
- Di daftar hasil: ketik nomor untuk membuka detail repo, `n`/`p` untuk ganti halaman, `e` untuk export, `b` untuk kembali.
  Di halaman terakhir, `n` **memuat hasil berikutnya dari GitHub** (sejumlah *Max results*, bawaan 30) sampai semua
  hasil terambil atau mencapai batas 1.000 hasil dari Search API. Judul tabel menunjukkan misalnya `60 loaded of 2,972`.
- **Kembali (back):** ketik `b` (atau `back`) di prompt mana pun untuk naik satu level. Di submenu, tombol `b` atau `ESC` kembali ke menu sebelumnya.
  - `b` di prompt *Keyword* → kembali ke menu utama; `b` di daftar hasil → kembali ke prompt *Keyword*.
  - `b` di kartu repo → kembali ke daftar hasil.
  - `b` di Source Code Explorer → naik satu folder (di root: keluar dari explorer).
- `Ctrl+C` membatalkan operasi yang sedang berjalan tanpa menutup aplikasi.
- Pakai `python main.py --simple` untuk menu bernomor biasa jika terminal tidak mendukung arrow key.

---

## Instalasi (Windows 10 / 11)

**Cara cepat:** klik dua kali `run.bat`. Skrip ini otomatis membuat `.venv`,
menginstal dependency, menyalin `.env.example` ke `.env`, lalu menjalankan aplikasi.

**Cara manual:**
```powershell
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python main.py
```

Opsi baris perintah: `python main.py --no-anim` (tanpa animasi boot), `--simple`, `--version`.

Kebutuhan: **Python 3.11+**. Gunakan **Windows Terminal** agar warna dan karakter
box-drawing tampil sempurna. Layout terbaik didapat pada jendela yang dimaksimalkan
(lebar ≥ 150 kolom); terminal yang lebih sempit tetap didukung.

> Jika `pip` gagal dengan error *Long Path*, ekstrak proyek ke folder dengan path pendek,
> misalnya `C:\github-recon`.

## Instalasi (Linux / macOS)

Sudah diuji di Ubuntu (WSL2) dengan Python 3.14: seluruh test lulus, pencarian live,
navigasi panah, `ESC`, dan `b` berjalan normal.

**Cara cepat:**
```bash
git clone https://github.com/assyaref/github-recon.git
cd github-recon
./run.sh
```
`run.sh` mencari Python 3.11+, membuat `.venv`, menginstal dependency sekali saja,
menyalin `.env.example` ke `.env` (dengan izin `600`), lalu menjalankan aplikasi.
Argumen diteruskan apa adanya, misalnya `./run.sh fastapi -n 10 --sort stars`.

**Perintah `github-recon` (opsional):**
```bash
./install.sh            # membuat link ~/.local/bin/github-recon -> run.sh
github-recon            # terminal interaktif, dari folder mana pun
github-recon fastapi    # pencarian langsung
./install.sh --uninstall
```
Tidak ada file yang disalin dan tidak perlu `sudo`. Perintah ini selalu menjalankan kode
di folder proyek, jadi `git pull` langsung memperbaruinya. Jika `~/.local/bin` belum ada
di `PATH`, `install.sh` menampilkan satu baris perintah untuk menambahkannya (atau buka
terminal baru, karena Ubuntu otomatis menambahkan `~/.local/bin` ke `PATH` saat login).

**Cara manual:**
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env && chmod 600 .env
python main.py
```

Catatan Linux:
- Python minimal **3.11**. Cek dengan `python3 --version`. Di Debian/Ubuntu mungkin perlu
  `sudo apt install python3-venv` (atau `python3.11-venv`).
- **Penyimpanan token lebih lemah daripada di Windows.** DPAPI hanya ada di Windows, jadi
  profil di Authentication Center disimpan dalam base64 (tidak dienkripsi). Perlindungannya
  hanya izin file `data/recon.db` (`600`, hanya akunmu yang bisa membaca). Untuk Linux,
  lebih disarankan memakai `GITHUB_TOKEN` di `.env` (izin `600`) atau tidak menyimpan token.
- Jika `./run.sh` ditolak (*permission denied*), jalankan `chmod +x run.sh` atau `bash run.sh`.

## Konfigurasi token

Pilih salah satu cara:
1. **Authentication Center (disarankan):** menu `12` → `01`, lalu tempel token. Input
   disembunyikan, token divalidasi ke `GET /user`, lalu disimpan terenkripsi dengan
   **Windows DPAPI** (terikat ke akun Windows kamu; di Linux/macOS hanya base64 + izin file `600`, lihat catatan Linux). Bisa menyimpan beberapa profil
   dan berganti akun kapan saja.
2. **`.env`:** isi `GITHUB_TOKEN=...`. Cara ini mengalahkan profil tersimpan.

Membuat token di https://github.com/settings/tokens:
- **Classic PAT:** scope `repo` (repo private) dan `read:org` (organisasi).
- **Fine-grained PAT:** pilih repository/organisasi, lalu beri permission `Metadata: Read-only` dan `Contents: Read-only`.

Token tidak pernah ditampilkan utuh (contoh: `ghp_**********abcd`), dan disensor
otomatis dari log maupun file export.

## Batasan GitHub API (dijelaskan apa adanya)
- **Private repo milik orang lain tidak bisa ditemukan** kecuali GitHub sudah memberi akses ke token kamu.
- Search API maksimal **1.000 hasil per query**. Tambahkan filter untuk mempersempit.
- Search API tidak mendukung sort berdasarkan *tanggal dibuat*. Opsi "Recently Created" mengurutkan hasil yang sudah diambil secara lokal, dan aplikasi memberi tahu hal ini saat dipakai.
- Rate limit: tanpa token 60 request/jam dan 10 search/menit; dengan token 5.000/jam dan 30 search/menit. Memantau `/rate_limit` tidak memakan kuota.
- File di atas batas preview (bawaan 512 KB, bisa diubah) atau file biner tidak ditampilkan; aplikasi memberi link GitHub-nya.
- Textual tidak dipakai. Seluruh UI dibangun dengan Rich supaya ringan dan stabil di Windows Console.

## Keamanan
- Hanya API resmi, hanya `GET` (unit test memastikan ini).
- Token tidak pernah di-hardcode. `.env`, `data/`, dan export di-*ignore* oleh git.
- Token terenkripsi DPAPI saat disimpan di Windows (di Linux/macOS: base64 + izin file `600`), ditampilkan dalam bentuk masked, dan disensor dari log/export.
- Penanganan error: 401, 403 (permission/SSO/rate limit), 404, 422, 429 (retry otomatis sekali), timeout, dan jaringan putus. Aplikasi tetap berjalan setelah error.
- Kode dari repository hanya ditampilkan, tidak pernah ditulis ke disk atau dieksekusi.

## Struktur proyek
```
github-recon/
├── main.py                 entry point (--no-anim, --simple, --version)
├── run.bat                 launcher Windows
├── run.sh                  launcher Linux / macOS
├── install.sh              pasang perintah `github-recon` (Linux / macOS)
├── config/                 settings.py (konstanta, AppSettings), theme.py (palet)
├── core/                   github_client.py, authentication.py, api_monitor.py,
│                           security.py (DPAPI, masking, redaksi), database.py,
│                           models.py (Pydantic), context.py (state sesi)
├── modules/                global_search, public_search, private_search, user_intelligence,
│                           organization, repository, code_explorer, branches, contributors,
│                           analytics, export, auth_center, api_monitor, search_history,
│                           system_config
├── ui/                     banner, dashboard, menu, tables, panels, animations, components
├── utils/                  logger (redaksi), validators, helpers
├── database/schema.sql     skema SQLite
├── exports/                hasil export
└── tests/                  pytest (API di-mock, tanpa jaringan)
```
Data lokal (`data/recon.db`, `data/logs/recon.log`) dibuat otomatis saat pertama kali dijalankan.

## Testing
```powershell
.venv\Scripts\python -m pytest -q      # Windows
```
```bash
.venv/bin/python -m pytest -q          # Linux / macOS
```
Test memakai respons API tiruan (mock) dan tidak membutuhkan jaringan. Mock hanya
dipakai di test, tidak pernah untuk hasil pencarian live.

---
**SYSTEM DEVELOPED BY ASSYAREF.DEV**
