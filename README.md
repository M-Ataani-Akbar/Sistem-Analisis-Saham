# Sistem Analisis Saham BEI — Hybrid AHP-TOPSIS

## Fitur
- Upload data emiten, Market Cap, dan daftar saham suspend.
- Nama file input bebas; pembacaan berdasarkan struktur kolom.
- Merge berdasarkan kode saham.
- Pemisahan saham suspend dan tidak suspend.
- Filter Market Cap > Rp500 miliar.
- Filter ROE, EPS, NPM, PER, dan DER yang kosong/tidak valid/nol/negatif.
- Bobot AHP final enam kriteria.
- Seluruh tahapan TOPSIS ditampilkan.
- Ekspor hasil ke Excel multi-sheet.

## Bobot AHP final
| Kriteria | Bobot | Jenis |
|---|---:|---|
| ROE | 0.1649 | Benefit |
| EPS | 0.1970 | Benefit |
| NPM | 0.1464 | Benefit |
| PER | 0.1552 | Cost |
| DER | 0.1531 | Cost |
| Market_Cap | 0.1834 | Benefit |

## Persiapan
1. Pastikan Python sudah terpasang.
2. Buka terminal pada folder proyek.
3. Buat virtual environment (disarankan):
   ```powershell
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
4. Instal dependensi:
   ```powershell
   pip install -r requirements.txt
   ```
5. Jalankan:
   ```powershell
   streamlit run app.py
   ```

## Input
Upload tiga file:
1. Data keuangan emiten (Excel dengan header bertingkat seperti file Financial Data and Ratio).
2. Data Market Cap (Excel atau CSV; kolom kode dan market_cap).
3. Daftar saham suspend (Excel atau CSV; idealnya memiliki kolom kode/ticker).

Nama file boleh berbeda dari nama file sebelumnya.

## Catatan metodologi
- Nilai Market Cap numerik dari sumber dianggap dalam rupiah. Nilai teks dengan akhiran T/B/M/K dikonversi ke rupiah.
- Ambang yang digunakan adalah Market Cap > Rp500.000.000.000.
- Kriteria benefit: ROE, EPS, NPM, Market_Cap.
- Kriteria cost: PER, DER.
- Bobot AHP dimasukkan sesuai bobot final penelitian dan dinormalisasi kembali untuk memastikan total bobot tepat 1.
- Daftar suspensi dibaca dari seluruh sheet Excel. Untuk mengurangi salah deteksi, sebaiknya file suspend memiliki kolom khusus Kode/Ticker/Saham.

## Sheet hasil Excel
Ringkasan, Bobot_AHP, Semua_Emiten, Tidak_Suspend, Suspend, Lolos_Filter, Tidak_Lolos, Matriks_Keputusan, Pembagi_Normalisasi, Normalisasi, Normalisasi_Terbobot, Solusi_Ideal, Jarak_dan_Vi, Ranking.
