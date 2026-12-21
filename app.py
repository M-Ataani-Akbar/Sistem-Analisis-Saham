from __future__ import annotations

import io
import re
from typing import Optional

import numpy as np
import pandas as pd
import streamlit as st

# ============================================================
# KONFIGURASI PENELITIAN
# ============================================================
KRITERIA = ["ROE", "EPS", "NPM", "PER", "DER", "Market_Cap"]
JENIS = ["benefit", "benefit", "benefit", "cost", "cost", "benefit"]
BOBOT = np.array([0.1649, 0.1970, 0.1464, 0.1552, 0.1531, 0.1834], dtype=float)
BATAS_MARKET_CAP = 500 * 1e9  # Rp500 miliar; sumber market_cap menggunakan rupiah
BOBOT = BOBOT / BOBOT.sum()


# ============================================================
# FUNGSI UMUM
# ============================================================
def norm_col(value) -> str:
    return re.sub(r"\s+", " ", str(value).strip().lower())


def cari_kolom(columns, kandidat) -> Optional[str]:
    cols = list(columns)
    normalized = {c: norm_col(c) for c in cols}

    # Prioritas: sama persis
    for k in kandidat:
        target = norm_col(k)
        for c in cols:
            if normalized[c] == target:
                return c

    # Berikutnya: bagian dari header gabungan seperti "Trailing | EPS, IDR"
    for k in kandidat:
        target = norm_col(k)
        for c in cols:
            parts = [p.strip() for p in normalized[c].split("|")]
            if any(p == target or p.startswith(target + ",") or p.startswith(target + " ") for p in parts):
                return c

    # Terakhir: mengandung kata kunci, dengan kandidat terpanjang dahulu
    for k in sorted(kandidat, key=len, reverse=True):
        target = norm_col(k)
        for c in cols:
            if target in normalized[c]:
                return c
    return None


def ekstrak_ticker(value):
    if pd.isna(value):
        return np.nan
    text = str(value).strip().upper()
    if text in {"", "NAN", "NONE", "-", "--", "N/A", "NA", "NULL",
                "CODE", "KODE", "TICKER", "SYMBOL"}:
        return np.nan
    # Kode saham BEI umumnya empat huruf. Batas kata mencegah mengambil
    # potongan huruf dari nama perusahaan.
    match = re.search(r"(?<![A-Z])[A-Z]{4}(?![A-Z])", text)
    return match.group(0) if match else np.nan


def parse_market_cap(value):
    """Mengubah market cap menjadi rupiah. Angka numerik sumber dianggap rupiah."""
    if pd.isna(value):
        return np.nan
    if isinstance(value, (int, float, np.number)):
        return float(value)

    text = str(value).strip().lower().replace("rp", "").replace("idr", "").replace(" ", "")
    if text in {"", "-", "--", "n/a", "na", "nan", "none", "null", "#n/a"}:
        return np.nan

    match = re.search(r"([+-]?\d[\d.,]*)\s*([tbmk])?", text)
    if not match:
        return np.nan

    number_text = match.group(1)
    suffix = match.group(2)

    # Jika titik dan koma sama-sama ada, tanda terakhir dianggap desimal.
    if "." in number_text and "," in number_text:
        if number_text.rfind(",") > number_text.rfind("."):
            number_text = number_text.replace(".", "").replace(",", ".")
        else:
            number_text = number_text.replace(",", "")
    elif "," in number_text:
        # Satu koma diikuti 1-2 digit dianggap desimal; selain itu pemisah ribuan.
        tail = number_text.split(",")[-1]
        number_text = number_text.replace(",", ".") if len(tail) <= 2 else number_text.replace(",", "")
    elif number_text.count(".") > 1:
        number_text = number_text.replace(".", "")

    try:
        number = float(number_text)
    except ValueError:
        return np.nan

    multiplier = {"t": 1e12, "b": 1e9, "m": 1e6, "k": 1e3, None: 1.0}[suffix]
    return number * multiplier


def parse_numeric_series(series: pd.Series) -> pd.Series:
    text = series.astype(str).str.strip()
    text = text.str.replace("%", "", regex=False).str.replace("x", "", case=False, regex=False)
    text = text.str.replace(",", "", regex=False)
    text = text.where(~text.str.lower().isin(
        {"", "-", "--", "n/a", "na", "nan", "none", "null", "#n/a", "#value!", "#div/0!"}
    ), other=np.nan)
    return pd.to_numeric(text, errors="coerce")


def read_uploaded_table(uploaded_file, sheet_name=None, header=0):
    name = uploaded_file.name.lower()
    uploaded_file.seek(0)

    if name.endswith(".csv"):
        return pd.read_csv(uploaded_file, header=header)

    excel = pd.ExcelFile(uploaded_file)

    selected_sheet = (
        sheet_name
        if sheet_name in excel.sheet_names
        else excel.sheet_names[0]
    )

    uploaded_file.seek(0)

    return pd.read_excel(
        uploaded_file,
        sheet_name=selected_sheet,
        header=header
    )


# ============================================================
# MEMBACA DATA EMITEN (HEADER BERTINGKAT)
# ============================================================
def proses_file_emiten(file):
    file.seek(0)
    xls = pd.ExcelFile(file)
    sheet = "Financial Data and Ratio" if "Financial Data and Ratio" in xls.sheet_names else xls.sheet_names[0]
    file.seek(0)
    raw = pd.read_excel(file, sheet_name=sheet, header=None)

    header_row = None
    for idx in range(min(25, len(raw))):
        vals = [norm_col(v) for v in raw.iloc[idx].tolist() if pd.notna(v)]
        if any(v in {"code", "kode", "ticker", "symbol"} for v in vals):
            header_row = idx
            break

    if header_row is None:
        raise ValueError("Baris header kode saham (Code/Kode/Ticker/Symbol) tidak ditemukan pada file emiten.")

    sub_row = header_row + 1 if header_row + 1 < len(raw) else None
    headers = []
    for col_idx in range(raw.shape[1]):
        top = str(raw.iloc[header_row, col_idx]).strip() if pd.notna(raw.iloc[header_row, col_idx]) else ""
        bottom = str(raw.iloc[sub_row, col_idx]).strip() if sub_row is not None and pd.notna(raw.iloc[sub_row, col_idx]) else ""
        if top and bottom and top.lower() != bottom.lower():
            headers.append(f"{top} | {bottom}")
        elif bottom:
            headers.append(bottom)
        elif top:
            headers.append(top)
        else:
            headers.append(f"Kolom_{col_idx}")

    start = sub_row + 1 if sub_row is not None else header_row + 1
    data = raw.iloc[start:].copy()
    data.columns = headers
    data = data.dropna(how="all")

    col_code = cari_kolom(data.columns, ["code", "ticker", "symbol", "kode"])
    col_name = cari_kolom(data.columns, ["stock name", "nama emiten", "company name", "nama"])
    col_sector = cari_kolom(data.columns, ["sector", "sektor"])
    col_roe = cari_kolom(data.columns, ["roe, %", "roe", "return on equity"])
    col_eps = cari_kolom(data.columns, ["trailing | eps, idr", "eps, idr", "eps", "earnings per share"])
    col_npm = cari_kolom(data.columns, ["npm, %", "npm", "net profit margin"])
    col_per = cari_kolom(data.columns, ["p/e ratio, x", "per", "p/e ratio", "pe ratio"])
    col_der = cari_kolom(data.columns, ["d/e ratio, x", "der", "d/e ratio", "debt to equity"])

    required = {
        "Kode": col_code, "ROE": col_roe, "EPS": col_eps, "NPM": col_npm,
        "PER": col_per, "DER": col_der
    }
    missing = [key for key, value in required.items() if value is None]
    if missing:
        raise ValueError(f"Kolom berikut tidak ditemukan pada file emiten: {', '.join(missing)}. Header terbaca: {list(data.columns)}")

    result = pd.DataFrame({
        "Kode": data[col_code].apply(ekstrak_ticker),
        "Nama": data[col_name].astype(str).str.strip() if col_name else "",
        "Sektor": data[col_sector].astype(str).str.strip() if col_sector else "",
        "ROE": parse_numeric_series(data[col_roe]),
        "EPS": parse_numeric_series(data[col_eps]),
        "NPM": parse_numeric_series(data[col_npm]),
        "PER": parse_numeric_series(data[col_per]),
        "DER": parse_numeric_series(data[col_der]),
    })
    result = result.dropna(subset=["Kode"])
    duplicate_count = int(result.duplicated("Kode").sum())
    result = result.drop_duplicates("Kode", keep="first").reset_index(drop=True)
    return result, {"sheet": sheet, "duplikat_dihapus": duplicate_count, "baris_awal": len(data)}


# ============================================================
# MEMBACA MARKET CAP DAN DATA SUSPENSI
# ============================================================
def proses_file_market_cap(file):
    raw = read_uploaded_table(file)
    raw.columns = [str(c).strip() for c in raw.columns]
    col_code = cari_kolom(raw.columns, ["kode", "code", "ticker", "symbol", "stock code"])
    col_mc = cari_kolom(raw.columns, ["market_cap", "market cap", "mkt cap", "kapitalisasi pasar"])
    if col_code is None or col_mc is None:
        raise ValueError(f"Kolom Kode atau Market Cap tidak ditemukan. Kolom tersedia: {list(raw.columns)}")

    result = pd.DataFrame({
        "Kode": raw[col_code].apply(ekstrak_ticker),
        "Market_Cap": raw[col_mc].apply(parse_market_cap)
    }).dropna(subset=["Kode"])
    duplicate_count = int(result.duplicated("Kode").sum())
    result = result.drop_duplicates("Kode", keep="first").reset_index(drop=True)
    return result, {"duplikat_dihapus": duplicate_count, "baris_awal": len(raw)}


def proses_file_suspend(file):
    file.seek(0)
    name = file.name.lower()
    frames = []
    if name.endswith(".csv"):
        frames = [pd.read_csv(file)]
    else:
        xls = pd.ExcelFile(file)
        for sheet in xls.sheet_names:
            file.seek(0)
            frames.append(pd.read_excel(file, sheet_name=sheet))

    tickers = set()
    for frame in frames:
        if frame.empty:
            continue
        frame.columns = [str(c).strip() for c in frame.columns]
        code_col = cari_kolom(frame.columns, ["kode", "code", "ticker", "symbol", "saham", "emiten"])
        target_cols = [code_col] if code_col else list(frame.columns[:3])
        for col in target_cols:
            tickers.update(frame[col].apply(ekstrak_ticker).dropna().tolist())
    return tickers


# ============================================================
# MERGE, FILTER, DAN TOPSIS
# ============================================================
def olah_data(file_emiten, file_mc, file_suspend):
    emiten, info_emiten = proses_file_emiten(file_emiten)
    market, info_mc = proses_file_market_cap(file_mc)
    kode_suspend = proses_file_suspend(file_suspend)

    merged = emiten.merge(market, on="Kode", how="left", validate="one_to_one")
    merged["Status_Suspend"] = np.where(merged["Kode"].isin(kode_suspend), "Suspend", "Tidak Suspend")

    lengkap = merged[KRITERIA].notna().all(axis=1)
    positif = (merged[["ROE", "EPS", "NPM", "PER", "DER"]] > 0).all(axis=1)
    market_lolos = merged["Market_Cap"] > BATAS_MARKET_CAP
    non_suspend = merged["Status_Suspend"].eq("Tidak Suspend")
    lolos = non_suspend & lengkap & positif & market_lolos

    def alasan(row):
        reasons = []
        if row["Status_Suspend"] == "Suspend":
            reasons.append("Suspend")
        if pd.isna(row["Market_Cap"]):
            reasons.append("Market Cap kosong/tidak ditemukan")
        elif row["Market_Cap"] <= BATAS_MARKET_CAP:
            reasons.append("Market Cap tidak lebih dari Rp500 miliar")
        if row[KRITERIA].isna().any():
            reasons.append("Kriteria kosong/tidak valid")
        elif (row[["ROE", "EPS", "NPM", "PER", "DER"]] <= 0).any():
            reasons.append("ROE/EPS/NPM/PER/DER bernilai nol atau negatif")
        return "Lolos" if not reasons else " | ".join(reasons)

    merged["Status_Peringkat"] = np.where(lolos, "Lolos", "Tidak Lolos")
    merged["Keterangan_Filter"] = merged.apply(alasan, axis=1)

    no_suspend_df = merged[non_suspend].copy().reset_index(drop=True)
    suspend_df = merged[~non_suspend].copy().reset_index(drop=True)
    eligible = merged[lolos].copy().reset_index(drop=True)
    ineligible = merged[~lolos].copy().reset_index(drop=True)

    info = {
        "emiten": info_emiten,
        "market_cap": info_mc,
        "jumlah_kode_suspend_dalam_daftar": len(kode_suspend),
        "jumlah_kode_cocok": int(merged["Market_Cap"].notna().sum()),
    }
    return merged, no_suspend_df, suspend_df, eligible, ineligible, info


def hitung_topsis(df_lolos):
    if df_lolos.empty:
        raise ValueError("Tidak ada emiten yang lolos filter sehingga TOPSIS tidak dapat dihitung.")

    X = df_lolos[KRITERIA].astype(float).to_numpy()
    pembagi = np.sqrt((X ** 2).sum(axis=0))
    if np.any(pembagi == 0):
        raise ValueError("Terdapat pembagi normalisasi bernilai nol.")
    R = X / pembagi
    Y = R * BOBOT

    benefit = np.array([j == "benefit" for j in JENIS])
    A_pos = np.where(benefit, Y.max(axis=0), Y.min(axis=0))
    A_neg = np.where(benefit, Y.min(axis=0), Y.max(axis=0))

    D_pos = np.sqrt(((Y - A_pos) ** 2).sum(axis=1))
    D_neg = np.sqrt(((Y - A_neg) ** 2).sum(axis=1))
    denominator = D_pos + D_neg
    V = np.divide(D_neg, denominator, out=np.zeros_like(D_neg), where=denominator != 0)

    identity = df_lolos[["Kode", "Nama"]].reset_index(drop=True)
    matrix_X = pd.concat([identity, pd.DataFrame(X, columns=KRITERIA)], axis=1)
    matrix_R = pd.concat([identity, pd.DataFrame(R, columns=KRITERIA)], axis=1)
    matrix_Y = pd.concat([identity, pd.DataFrame(Y, columns=KRITERIA)], axis=1)

    ideal = pd.DataFrame({
        "Kriteria": KRITERIA,
        "Jenis": JENIS,
        "Bobot AHP": BOBOT,
        "A+": A_pos,
        "A-": A_neg,
    })

    distances = identity.copy()
    distances["D+"] = D_pos
    distances["D-"] = D_neg
    distances["Vi"] = V
    distances["Peringkat"] = pd.Series(V).rank(ascending=False, method="min").astype(int)

    ranking = df_lolos.copy().reset_index(drop=True)
    ranking["D+"] = D_pos
    ranking["D-"] = D_neg
    ranking["Vi"] = V
    ranking["Peringkat"] = distances["Peringkat"].values
    ranking = ranking.sort_values(["Peringkat", "Vi"], ascending=[True, False]).reset_index(drop=True)

        # Detail perhitungan untuk simulasi satu emiten
    detail = identity.copy()

    for j, kriteria in enumerate(KRITERIA):
        detail[f"{kriteria}_X"] = X[:, j]
        detail[f"{kriteria}_Pembagi"] = pembagi[j]
        detail[f"{kriteria}_R"] = R[:, j]
        detail[f"{kriteria}_Bobot"] = BOBOT[j]
        detail[f"{kriteria}_Y"] = Y[:, j]
        detail[f"{kriteria}_Jenis"] = JENIS[j]
        detail[f"{kriteria}_A+"] = A_pos[j]
        detail[f"{kriteria}_A-"] = A_neg[j]
        detail[f"{kriteria}_Selisih_A+"] = (Y[:, j] - A_pos[j]) ** 2
        detail[f"{kriteria}_Selisih_A-"] = (Y[:, j] - A_neg[j]) ** 2

    detail["Jumlah_Selisih_A+"] = np.sum((Y - A_pos) ** 2, axis=1)
    detail["Jumlah_Selisih_A-"] = np.sum((Y - A_neg) ** 2, axis=1)

    return {
        "X": matrix_X,
        "R": matrix_R,
        "Y": matrix_Y,
        "ideal": ideal,
        "distances": distances,
        "ranking": ranking,
        "detail": detail,
        "pembagi": pd.DataFrame({
            "Kriteria": KRITERIA,
            "Pembagi": pembagi
        }),
    }

def buat_excel(merged, no_suspend, suspend, eligible, ineligible, topsis, info):
    output = io.BytesIO()
    bobot_df = pd.DataFrame({"Kriteria": KRITERIA, "Bobot": BOBOT, "Jenis": JENIS})
    ringkasan = pd.DataFrame([
        ["Total emiten hasil merge", len(merged)],
        ["Tidak suspend", len(no_suspend)],
        ["Suspend", len(suspend)],
        ["Lolos peringkat", len(eligible)],
        ["Tidak lolos peringkat", len(ineligible)],
        ["Kode dengan Market Cap ditemukan", info["jumlah_kode_cocok"]],
        ["Kode suspend dalam daftar", info["jumlah_kode_suspend_dalam_daftar"]],
    ], columns=["Keterangan", "Jumlah"])

    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        ringkasan.to_excel(writer, sheet_name="Ringkasan", index=False)
        bobot_df.to_excel(writer, sheet_name="Bobot_AHP", index=False)
        merged.to_excel(writer, sheet_name="Semua_Emiten", index=False)
        no_suspend.to_excel(writer, sheet_name="Tidak_Suspend", index=False)
        suspend.to_excel(writer, sheet_name="Suspend", index=False)
        eligible.to_excel(writer, sheet_name="Lolos_Filter", index=False)
        ineligible.to_excel(writer, sheet_name="Tidak_Lolos", index=False)
        if topsis:
            topsis["X"].to_excel(writer, sheet_name="Matriks_Keputusan", index=False)
            topsis["pembagi"].to_excel(writer, sheet_name="Pembagi_Normalisasi", index=False)
            topsis["R"].to_excel(writer, sheet_name="Normalisasi", index=False)
            topsis["Y"].to_excel(writer, sheet_name="Normalisasi_Terbobot", index=False)
            topsis["ideal"].to_excel(writer, sheet_name="Solusi_Ideal", index=False)
            topsis["distances"].to_excel(writer, sheet_name="Jarak_dan_Vi", index=False)
            topsis["ranking"].to_excel(writer, sheet_name="Ranking", index=False)
    output.seek(0)
    return output


# ============================================================
# TAMPILAN STREAMLIT
# ============================================================
st.set_page_config(page_title="Sistem Analisis Saham BEI", page_icon="📊", layout="wide")
st.title("Sistem Analisis Saham BEI")
st.caption("Hybrid AHP-TOPSIS | Pengolahan data emiten, Market Cap, suspensi, dan pemeringkatan saham")

with st.sidebar:
    st.header("Parameter Penelitian")
    st.metric("Batas Market Cap", "Rp500 miliar")
    st.write("Bobot AHP final")
    st.dataframe(pd.DataFrame({
        "Kriteria": KRITERIA, "Bobot": BOBOT, "Jenis": JENIS
    }), hide_index=True, use_container_width=True)
    st.caption("Bobot dinormalisasi kembali agar total tepat 1,0000.")

st.subheader("1. Upload Dataset")
c1, c2, c3 = st.columns(3)
with c1:
    file_emiten = st.file_uploader("Data keuangan emiten (.xlsx)", type=["xlsx", "xls"], key="emiten")
with c2:
    file_market = st.file_uploader("Data Market Cap (.xlsx/.csv)", type=["xlsx", "xls", "csv"], key="market")
with c3:
    file_suspend = st.file_uploader("Daftar saham suspend (.xlsx/.csv)", type=["xlsx", "xls", "csv"], key="suspend")

st.info("Nama file bebas. Sistem membaca struktur kolom dan isi file, bukan nama file.")

if st.button("Proses Data dan Hitung TOPSIS", type="primary", use_container_width=True,
             disabled=not (file_emiten and file_market and file_suspend)):
    try:
        with st.spinner("Membaca, menggabungkan, memfilter data, dan menghitung TOPSIS..."):
            merged, no_suspend, suspend, eligible, ineligible, info = olah_data(
                file_emiten, file_market, file_suspend
            )
            topsis = hitung_topsis(eligible) if not eligible.empty else None
            excel_bytes = buat_excel(merged, no_suspend, suspend, eligible, ineligible, topsis, info)

        st.session_state["hasil"] = {
            "merged": merged, "no_suspend": no_suspend, "suspend": suspend,
            "eligible": eligible, "ineligible": ineligible, "info": info,
            "topsis": topsis, "excel": excel_bytes
        }
        st.success("Pengolahan data selesai.")
    except Exception as exc:
        st.error(f"Proses gagal: {exc}")
        st.exception(exc)

hasil = st.session_state.get("hasil")
if hasil:
    merged = hasil["merged"]
    no_suspend = hasil["no_suspend"]
    suspend = hasil["suspend"]
    eligible = hasil["eligible"]
    ineligible = hasil["ineligible"]
    topsis = hasil["topsis"]
    info = hasil["info"]

    st.divider()
    st.subheader("2. Ringkasan Pengolahan Data")
    metrics = st.columns(5)
    metrics[0].metric("Total hasil merge", f"{len(merged):,}")
    metrics[1].metric("Tidak suspend", f"{len(no_suspend):,}")
    metrics[2].metric("Suspend", f"{len(suspend):,}")
    metrics[3].metric("Lolos filter", f"{len(eligible):,}")
    metrics[4].metric("Tidak lolos", f"{len(ineligible):,}")

    st.write("**Informasi validasi data**")
    st.json(info)

    tab_data, tab_filter, tab_ahp, tab_topsis, tab_rank = st.tabs([
        "Data Gabungan", "Hasil Filter", "Bobot AHP", "Tahapan TOPSIS", "Ranking"
    ])

    with tab_data:
        st.write("Seluruh emiten hasil merge berdasarkan kode saham.")
        st.dataframe(merged, use_container_width=True, hide_index=True)
        st.download_button("Unduh data gabungan CSV", merged.to_csv(index=False).encode("utf-8-sig"),
                           "semua_emiten.csv", "text/csv")

    with tab_filter:
        a, b = st.columns(2)
        with a:
            st.write("**Saham suspend**")
            st.dataframe(suspend, use_container_width=True, hide_index=True)
        with b:
            st.write("**Saham tidak suspend**")
            st.dataframe(no_suspend, use_container_width=True, hide_index=True)
        st.write("**Lolos filter penelitian**")
        st.dataframe(eligible, use_container_width=True, hide_index=True)
        st.write("**Tidak lolos dan alasannya**")
        st.dataframe(ineligible, use_container_width=True, hide_index=True)

    with tab_ahp:
        st.write("Bobot AHP final yang digunakan pada perhitungan TOPSIS.")
        ahp_view = pd.DataFrame({"Kriteria": KRITERIA, "Bobot": BOBOT, "Jenis": JENIS})
        st.dataframe(ahp_view, use_container_width=True, hide_index=True)
        st.metric("Total bobot", f"{BOBOT.sum():.4f}")


    with tab_topsis:
        if topsis is None:
            st.warning("Belum ada saham yang lolos filter. Tahapan TOPSIS belum dapat dihitung.")
        else:
            st.subheader("Proses Perhitungan TOPSIS")

            st.caption(
                "Perhitungan dilakukan terhadap seluruh emiten yang lolos filter. "
                "Pilih satu emiten untuk melihat contoh perhitungan secara rinci."
            )

            # ====================================================
            # GAMBARAN ALUR PERHITUNGAN
            # ====================================================
            st.markdown("### Alur Perhitungan")

            alur = [
                ("1", "Matriks X", "Nilai awal"),
                ("2", "Normalisasi R", "Penyamaan skala"),
                ("3", "Matriks Y", "Pembobotan AHP"),
                ("4", "Solusi ideal", "A+ dan A-"),
                ("5", "Jarak", "D+ dan D-"),
                ("6", "Preferensi", "Nilai Vi"),
                ("7", "Ranking", "Urutan saham"),
            ]

            cols = st.columns(7)
            for col, (nomor, judul, deskripsi) in zip(cols, alur):
                with col:
                    st.markdown(
                        f"""
                        <div style="
                            border:1px solid #888;
                            border-radius:8px;
                            padding:10px 5px;
                            text-align:center;
                            min-height:105px;
                        ">
                            <div style="font-size:22px;font-weight:bold">
                                {nomor}
                            </div>
                            <div style="font-weight:bold">{judul}</div>
                            <div style="font-size:11px">{deskripsi}</div>
                        </div>
                        """,
                        unsafe_allow_html=True
                    )

            st.divider()

            # ====================================================
            # BOBOT AHP
            # ====================================================
            st.markdown("### Bobot Kriteria AHP")

            bobot_view = pd.DataFrame({
                "Kriteria": KRITERIA,
                "Jenis": JENIS,
                "Bobot": BOBOT
            })

            st.dataframe(
                bobot_view,
                use_container_width=True,
                hide_index=True
            )

            st.divider()

            # ====================================================
            # TAHAPAN PERHITUNGAN SELURUH EMITEN
            # ====================================================
            st.markdown("### Tahapan Perhitungan Seluruh Emiten")

            with st.expander("Tahap 1 — Matriks Keputusan (X)", expanded=True):
                st.write(
                    "Matriks keputusan berisi nilai asli setiap emiten "
                    "berdasarkan enam kriteria penelitian."
                )
                st.dataframe(
                    topsis["X"],
                    use_container_width=True,
                    hide_index=True
                )

            with st.expander("Tahap 2 — Pembagi Normalisasi"):
                st.latex(
                    r"r_{ij}=\frac{x_{ij}}"
                    r"{\sqrt{\sum_{i=1}^{m}x_{ij}^{2}}}"
                )
                st.write(
                    "Setiap kriteria memiliki pembagi yang berbeda, "
                    "dihitung dari akar jumlah kuadrat seluruh nilai emiten."
                )
                st.dataframe(
                    topsis["pembagi"],
                    use_container_width=True,
                    hide_index=True
                )

            with st.expander("Tahap 3 — Matriks Normalisasi (R)"):
                st.write(
                    "Setiap nilai pada matriks X dibagi dengan pembagi "
                    "normalisasi kriterianya."
                )
                st.dataframe(
                    topsis["R"],
                    use_container_width=True,
                    hide_index=True
                )

            with st.expander("Tahap 4 — Matriks Normalisasi Terbobot (Y)"):
                st.latex(r"y_{ij}=w_j\times r_{ij}")
                st.write(
                    "Hasil normalisasi dikalikan dengan bobot AHP "
                    "masing-masing kriteria."
                )
                st.dataframe(
                    topsis["Y"],
                    use_container_width=True,
                    hide_index=True
                )

            with st.expander("Tahap 5 — Solusi Ideal Positif (A+) dan Negatif (A-)"):
                st.write(
                    "Kriteria benefit menggunakan nilai maksimum untuk A+ "
                    "dan minimum untuk A-. Kriteria cost menggunakan "
                    "nilai minimum untuk A+ dan maksimum untuk A-."
                )
                st.dataframe(
                    topsis["ideal"],
                    use_container_width=True,
                    hide_index=True
                )

            with st.expander("Tahap 6 — Jarak terhadap Solusi Ideal"):
                st.latex(
                    r"D_i^+=\sqrt{\sum_j(y_{ij}-A_j^+)^2}"
                )
                st.latex(
                    r"D_i^-=\sqrt{\sum_j(y_{ij}-A_j^-)^2}"
                )
                st.dataframe(
                    topsis["distances"],
                    use_container_width=True,
                    hide_index=True
                )

            with st.expander("Tahap 7 — Nilai Preferensi (Vi)"):
                st.latex(
                    r"V_i=\frac{D_i^-}{D_i^-+D_i^+}"
                )
                st.write(
                    "Nilai Vi yang lebih tinggi menunjukkan alternatif "
                    "lebih dekat dengan solusi ideal positif."
                )
                st.dataframe(
                    topsis["ranking"][
                        ["Peringkat", "Kode", "Nama", "D+", "D-", "Vi"]
                    ],
                    use_container_width=True,
                    hide_index=True
                )

            # ====================================================
            # SIMULASI PERHITUNGAN SATU EMITEN
            # ====================================================
            st.divider()
            st.markdown("## Simulasi Perhitungan Satu Emiten")

            ranking = topsis["ranking"]

            pilihan = st.selectbox(
                "Pilih emiten untuk melihat contoh perhitungan",
                options=ranking["Kode"].tolist(),
                index=0,
                format_func=lambda kode: (
                    f"{kode} - "
                    f"{ranking.loc[ranking['Kode'] == kode, 'Nama'].iloc[0]}"
                )
            )

            sample = topsis["detail"].loc[
                topsis["detail"]["Kode"] == pilihan
            ].iloc[0]

            sample_rank = ranking.loc[
                ranking["Kode"] == pilihan
            ].iloc[0]

            st.markdown(f"### Emiten {sample['Kode']} — {sample['Nama']}")

            m1, m2, m3 = st.columns(3)
            m1.metric("Peringkat", int(sample_rank["Peringkat"]))
            m2.metric("Nilai Vi", f"{sample_rank['Vi']:.6f}")
            m3.metric("Market Cap", f"Rp{sample_rank['Market_Cap']:,.0f}")

            # ----------------------------------------------------
            # Tabel detail enam kriteria
            # ----------------------------------------------------
            st.markdown("#### 1. Nilai awal dan normalisasi")

            detail_kriteria = []

            for k in KRITERIA:
                detail_kriteria.append({
                    "Kriteria": k,
                    "Jenis": sample[f"{k}_Jenis"],
                    "Nilai X": sample[f"{k}_X"],
                    "Pembagi": sample[f"{k}_Pembagi"],
                    "Nilai R": sample[f"{k}_R"],
                    "Bobot AHP": sample[f"{k}_Bobot"],
                    "Nilai Y": sample[f"{k}_Y"],
                })

            detail_df = pd.DataFrame(detail_kriteria)

            st.dataframe(
                detail_df,
                use_container_width=True,
                hide_index=True,
                column_config={
                    "Nilai X": st.column_config.NumberColumn(format="%.6f"),
                    "Pembagi": st.column_config.NumberColumn(format="%.6f"),
                    "Nilai R": st.column_config.NumberColumn(format="%.8f"),
                    "Bobot AHP": st.column_config.NumberColumn(format="%.4f"),
                    "Nilai Y": st.column_config.NumberColumn(format="%.8f"),
                }
            )

            st.caption(
                "Nilai R diperoleh dari X dibagi pembagi normalisasi. "
                "Nilai Y diperoleh dari R dikalikan bobot AHP."
            )

            # ----------------------------------------------------
            # Solusi ideal
            # ----------------------------------------------------
            st.markdown("#### 2. Perbandingan dengan solusi ideal")

            ideal_detail = []

            for k in KRITERIA:
                ideal_detail.append({
                    "Kriteria": k,
                    "Nilai Y": sample[f"{k}_Y"],
                    "A+": sample[f"{k}_A+"],
                    "A-": sample[f"{k}_A-"],
                    "(Y - A+)²": sample[f"{k}_Selisih_A+"],
                    "(Y - A-)²": sample[f"{k}_Selisih_A-"],
                })

            st.dataframe(
                pd.DataFrame(ideal_detail),
                use_container_width=True,
                hide_index=True
            )

            # ----------------------------------------------------
            # Jarak dan nilai preferensi
            # ----------------------------------------------------
            st.markdown("#### 3. Perhitungan jarak D+ dan D-")

            jumlah_pos = sample["Jumlah_Selisih_A+"]
            jumlah_neg = sample["Jumlah_Selisih_A-"]

            d_pos = np.sqrt(jumlah_pos)
            d_neg = np.sqrt(jumlah_neg)
            vi = d_neg / (d_pos + d_neg) if (d_pos + d_neg) != 0 else 0

            st.latex(
                r"D_i^+=\sqrt{\sum_j(y_{ij}-A_j^+)^2}"
            )
            st.code(
                f"D+ = √{jumlah_pos:.10f}\n"
                f"D+ = {d_pos:.10f}"
            )

            st.latex(
                r"D_i^-=\sqrt{\sum_j(y_{ij}-A_j^-)^2}"
            )
            st.code(
                f"D- = √{jumlah_neg:.10f}\n"
                f"D- = {d_neg:.10f}"
            )

            st.markdown("#### 4. Perhitungan nilai preferensi")

            st.latex(
                r"V_i=\frac{D_i^-}{D_i^-+D_i^+}"
            )

            st.code(
                f"Vi = {d_neg:.10f} / "
                f"({d_neg:.10f} + {d_pos:.10f})\n"
                f"Vi = {vi:.10f}"
            )

            st.success(
                f"Emiten {pilihan} memperoleh nilai preferensi "
                f"{vi:.6f} dan menempati peringkat "
                f"{int(sample_rank['Peringkat'])}."
            )

    with tab_rank:
        if topsis is None:
            st.warning("Tidak ada saham yang lolos filter.")
        else:
            ranking = topsis["ranking"]
            st.subheader("Peringkat Saham")
            st.dataframe(ranking[["Peringkat", "Kode", "Nama"] + KRITERIA + ["D+", "D-", "Vi"]],
                         use_container_width=True, hide_index=True)
            top_n = st.slider("Jumlah saham pada grafik", min_value=5,
                              max_value=max(5, min(30, len(ranking))), value=min(10, len(ranking)))
            chart_data = ranking.head(top_n).set_index("Kode")["Vi"].sort_values()
            st.bar_chart(chart_data, horizontal=True)

    st.divider()
    st.download_button(
        "Unduh seluruh hasil (Excel multi-sheet)",
        data=hasil["excel"],
        file_name="hasil_analisis_saham_AHP_TOPSIS.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        type="primary",
        use_container_width=True
    )
else:
    st.info("Upload ketiga dataset, lalu klik tombol Proses Data dan Hitung TOPSIS.")
