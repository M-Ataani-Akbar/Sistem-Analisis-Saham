# Sistem Analisis Saham BEI — Hybrid AHP-TOPSIS

Sistem Pendukung Keputusan untuk pemeringkatan saham perusahaan yang terdaftar di Bursa Efek Indonesia (BEI) menggunakan metode Hybrid AHP-TOPSIS.

## Fitur
- Upload data emiten, Market Cap, dan daftar saham suspend.
- Nama file input bebas; pembacaan berdasarkan struktur kolom.
- Penggabungan data berdasarkan kode saham.
- Pemisahan saham suspend dan tidak suspend.
- Filter Market Cap > Rp500 miliar.
- Filter ROE, EPS, NPM, PER, dan DER yang kosong, tidak valid, nol, atau negatif.
- Pembobotan menggunakan AHP.
- Seluruh tahapan perhitungan TOPSIS ditampilkan.
- Ekspor hasil ke Excel multi-sheet.

## Bobot AHP Final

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

5. Jalankan aplikasi:

   ```powershell
   streamlit run app.py
   ```

## Input

Upload tiga file:

1. Data keuangan emiten (Excel dengan header bertingkat seperti file Financial Data and Ratio).
2. Data Market Cap (Excel atau CSV; kolom kode dan market_cap).
3. Daftar saham suspend (Excel atau CSV; idealnya memiliki kolom kode/ticker).

Nama file boleh berbeda dari nama file sebelumnya.

## Catatan Metodologi

- Nilai Market Cap numerik dari sumber dianggap dalam rupiah.
- Nilai teks dengan akhiran T/B/M/K dikonversi ke rupiah.
- Ambang Market Cap yang digunakan adalah > Rp500.000.000.000.
- Kriteria benefit: ROE, EPS, NPM, Market_Cap.
- Kriteria cost: PER, DER.
- Bobot AHP menggunakan bobot final penelitian dan dinormalisasi kembali agar total bobot tepat 1.
- Daftar suspensi dibaca dari seluruh sheet Excel. Untuk mengurangi kesalahan deteksi, disarankan menggunakan kolom khusus Kode/Ticker/Saham.

## Sheet Hasil Excel

1. Ringkasan
2. Bobot_AHP
3. Semua_Emiten
4. Tidak_Suspend
5. Suspend
6. Lolos_Filter
7. Tidak_Lolos
8. Matriks_Keputusan
9. Pembagi_Normalisasi
10. Normalisasi
11. Normalisasi_Terbobot
12. Solusi_Ideal
13. Jarak_dan_Vi
14. Ranking