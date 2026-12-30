import streamlit as st
import pandas as pd
import plotly.express as px
import matplotlib.pyplot as plt
from wordcloud import WordCloud
from google_play_scraper import search, reviews, Sort
from datetime import datetime, timedelta

from utils.sentiment_engine import (
    get_kamus_aktif,
    tambah_kata,
    reset_kamus,
    analisis_sentimen,
    deteksi_keluhan,
    bersihkan_teks,
    _load_json,
    FILE_NEGASI,
)

# --- KONFIGURASI HALAMAN ---
st.set_page_config(
    page_title="Review App Analyzer",
    page_icon="📱",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# CSS minimal agar rapi dan nyaman dilihat
st.markdown(
    """
    <style>
    footer {visibility: hidden;}
    div.block-container {
        padding-top: 2rem;
        padding-bottom: 2rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# --- HEADER UTAMA ---
st.title("📱 Review App Analyzer")
st.caption(
    "Ketik nama aplikasi Google Play Store di bawah ini untuk menganalisis ulasan dengan kamus bahasa orisinalmu."
)

# --- AREA PENCARIAN ATAS ---
with st.container(border=True):
    col_app, col_jml, col_waktu, col_btn = st.columns([4, 2, 2.5, 2], vertical_alignment="bottom")

    with col_app:
        nama_app = st.text_input(
            "Nama Aplikasi",
            placeholder="Contoh: Gojek, Shopee, WhatsApp...",
        )
    with col_jml:
        jumlah_ulasan = st.selectbox(
            "Jumlah Ulasan",
            options=[50, 100, 200, 300, 500],
            index=2,
        )
    with col_waktu:
        filter_waktu = st.selectbox(
            "Rentang Waktu",
            options=["Keseluruhan", "1 Bulan Terakhir", "1 Minggu Terakhir"],
        )
    with col_btn:
        tombol_analisis = st.button(
            "🚀 Analisis",
            type="primary",
            use_container_width=True,
        )

# --- KAMUS PINTAR (EXPANDER) ---
kamus_aktif = get_kamus_aktif()
with st.expander(
    f"📚 Kelola Kamus Pintar  •  Aktif: {len(kamus_aktif['baik'])} Baik | "
    f"{len(kamus_aktif['buruk'])} Buruk | {len(kamus_aktif['netral'])} Netral"
):
    c_form, c_reset = st.columns([4, 1], vertical_alignment="bottom")
    with c_form:
        with st.form("form_tambah_kata", clear_on_submit=True):
            fc1, fc2, fc3 = st.columns([3, 2, 1.5], vertical_alignment="bottom")
            with fc1:
                kata_baru = st.text_input("Tambah Kata / Frasa Baru", placeholder="misal: satset")
            with fc2:
                kategori_baru = st.selectbox("Kategori", ["baik", "buruk", "netral"])
            with fc3:
                submit_kata = st.form_submit_button("➕ Tambah", use_container_width=True)
            if submit_kata:
                sukses, pesan = tambah_kata(kata_baru, kategori_baru)
                if sukses:
                    st.success(pesan)
                    st.rerun()
                else:
                    st.warning(pesan)
    with c_reset:
        if st.button(
            "🔄 Reset Kamus",
            use_container_width=True,
            help="Hapus semua kata tambahan dan kembali ke kamus bawaan",
        ):
            sukses, pesan = reset_kamus()
            st.info(pesan)
            st.rerun()


# --- FUNGSI TARIK DATA ---
@st.cache_data(ttl=600, show_spinner=False)
def ambil_data_app(query, count):
    hasil_cari = search(query, lang="id", country="id", n_hits=1)
    if not hasil_cari:
        return None, None
    info_app = hasil_cari[0]
    app_id = info_app["appId"]

    ulasan, _ = reviews(
        app_id,
        lang="id",
        country="id",
        sort=Sort.NEWEST,
        count=count,
    )
    return info_app, ulasan


# --- PROSES UTAMA ---
if tombol_analisis:
    if not nama_app.strip():
        st.warning("Silakan masukkan nama aplikasi terlebih dahulu.")
    else:
        with st.spinner(f"Mencari & menarik ulasan '{nama_app}' dari Play Store..."):
            info_app, data_ulasan = ambil_data_app(nama_app, jumlah_ulasan)

        if not info_app or not data_ulasan:
            st.error("Aplikasi tidak ditemukan atau tidak memiliki ulasan dalam Bahasa Indonesia.")
        else:
            st.session_state["info_app"] = info_app
            st.session_state["data_ulasan"] = data_ulasan

# --- TAMPILKAN HASIL ---
if "data_ulasan" in st.session_state and "info_app" in st.session_state:
    info_app = st.session_state["info_app"]
    raw_ulasan = st.session_state["data_ulasan"]

    df = pd.DataFrame(raw_ulasan)[["userName", "score", "content", "at"]]
    df.rename(
        columns={
            "userName": "Pengguna",
            "score": "Bintang",
            "content": "Ulasan",
            "at": "Tanggal",
        },
        inplace=True,
    )
    df["Tanggal"] = pd.to_datetime(df["Tanggal"])

    # Filter rentang waktu
    sekarang = datetime.now()
    if filter_waktu == "1 Minggu Terakhir":
        df = df[df["Tanggal"] >= sekarang - timedelta(days=7)]
    elif filter_waktu == "1 Bulan Terakhir":
        df = df[df["Tanggal"] >= sekarang - timedelta(days=30)]

    if df.empty:
        st.warning(
            f"Tidak ada ulasan yang ditemukan pada rentang waktu '{filter_waktu}'. Coba pilih 'Keseluruhan'."
        )
    else:
        # Jalankan analisis sentimen dengan kamus aktif terbaru
        kamus_aktif = get_kamus_aktif()
        negasi_set = set(_load_json(FILE_NEGASI, {"kata_negasi": []})["kata_negasi"])

        hasil_analisis = df["Ulasan"].apply(
            lambda t: analisis_sentimen(t, kamus_aktif, negasi_set)
        )
        df["Sentimen"] = hasil_analisis.apply(lambda x: x[0])
        df["Skor"] = hasil_analisis.apply(lambda x: x[1])

        st.write("")

        # Header Info Aplikasi
        with st.container(border=True):
            col_icon, col_title = st.columns([0.8, 11.2], vertical_alignment="center")
            with col_icon:
                if info_app.get("icon"):
                    st.image(info_app["icon"], width=58)
            with col_title:
                st.subheader(f"{info_app['title']} (`{info_app['appId']}`)")
                st.caption(
                    f"Developer: {info_app.get('developer', '-')}  •  Total dianalisis: **{len(df)} ulasan** ({filter_waktu})"
                )

        # --- SISTEM 3 TAB UTAMA (BENTO GRID) ---
        tab1, tab2, tab3 = st.tabs([
            "📊 Ringkasan",
            "☁️ Insight & Masalah",
            "📋 Data Ulasan",
        ])

        # ==================== TAB 1: RINGKASAN ====================
        with tab1:
            jumlah_baik = (df["Sentimen"] == "Baik").sum()
            jumlah_buruk = (df["Sentimen"] == "Buruk").sum()
            jumlah_netral = (df["Sentimen"] == "Netral").sum()
            rata_bintang = df["Bintang"].mean()
            persen_positif = (jumlah_baik / len(df)) * 100

            m1, m2, m3, m4, m5 = st.columns(5)
            with m1:
                with st.container(border=True):
                    st.metric("Baik (Positif)", f"{jumlah_baik}", f"{persen_positif:.1f}%")
            with m2:
                with st.container(border=True):
                    st.metric("Buruk (Negatif)", f"{jumlah_buruk}", f"{(jumlah_buruk/len(df))*100:.1f}%", delta_color="inverse")
            with m3:
                with st.container(border=True):
                    st.metric("Netral", f"{jumlah_netral}", f"{(jumlah_netral/len(df))*100:.1f}%", delta_color="off")
            with m4:
                with st.container(border=True):
                    st.metric("Rata-rata Bintang", f"⭐ {rata_bintang:.2f}", "dari 5.00", delta_color="off")
            with m5:
                with st.container(border=True):
                    st.metric("Realita Teks Positif", f"{persen_positif:.1f}%", "skor kamus", delta_color="off")

            c1, c2 = st.columns(2)
            with c1:
                with st.container(border=True):
                    st.markdown("#### Distribusi Sentimen")
                    counts = df["Sentimen"].value_counts().reset_index()
                    counts.columns = ["Sentimen", "Jumlah"]
                    fig_pie = px.pie(
                        counts,
                        names="Sentimen",
                        values="Jumlah",
                        color="Sentimen",
                        color_discrete_map={
                            "Baik": "#2ecc71",
                            "Buruk": "#e74c3c",
                            "Netral": "#f1c40f",
                        },
                        hole=0.45,
                    )
                    fig_pie.update_layout(margin=dict(t=10, b=10, l=10, r=10))
                    st.plotly_chart(fig_pie, use_container_width=True)

            with c2:
                with st.container(border=True):
                    st.markdown("#### Tren Sentimen Harian")
                    df["Hari"] = df["Tanggal"].dt.date
                    tren = df.groupby(["Hari", "Sentimen"]).size().reset_index(name="Jumlah")
                    fig_line = px.line(
                        tren,
                        x="Hari",
                        y="Jumlah",
                        color="Sentimen",
                        color_discrete_map={
                            "Baik": "#2ecc71",
                            "Buruk": "#e74c3c",
                            "Netral": "#f1c40f",
                        },
                        markers=True,
                    )
                    fig_line.update_layout(margin=dict(t=10, b=10, l=10, r=10))
                    st.plotly_chart(fig_line, use_container_width=True)

        # ==================== TAB 2: INSIGHT & MASALAH ====================
        with tab2:
            w1, w2 = st.columns(2)
            with w1:
                with st.container(border=True):
                    st.markdown("#### ☁️ Word Cloud Ulasan")
                    wc_baik_tab, wc_buruk_tab = st.tabs(["Ulasan Baik", "Ulasan Buruk"])

                    with wc_baik_tab:
                        teks_baik = " ".join(
                            df[df["Sentimen"] == "Baik"]["Ulasan"].apply(bersihkan_teks)
                        )
                        if teks_baik.strip():
                            wc_baik = WordCloud(
                                width=600,
                                height=320,
                                background_color="white",
                                colormap="Greens",
                            ).generate(teks_baik)
                            fig, ax = plt.subplots()
                            ax.imshow(wc_baik, interpolation="bilinear")
                            ax.axis("off")
                            st.pyplot(fig)
                        else:
                            st.info("Belum ada teks ulasan Baik untuk ditampilkan.")

                    with wc_buruk_tab:
                        teks_buruk = " ".join(
                            df[df["Sentimen"] == "Buruk"]["Ulasan"].apply(bersihkan_teks)
                        )
                        if teks_buruk.strip():
                            wc_buruk = WordCloud(
                                width=600,
                                height=320,
                                background_color="white",
                                colormap="Reds",
                            ).generate(teks_buruk)
                            fig, ax = plt.subplots()
                            ax.imshow(wc_buruk, interpolation="bilinear")
                            ax.axis("off")
                            st.pyplot(fig)
                        else:
                            st.info("Belum ada teks ulasan Buruk untuk ditampilkan.")

            with w2:
                with st.container(border=True):
                    st.markdown("#### 🎯 Radar Keluhan Utama")
                    df_buruk = df[df["Sentimen"] == "Buruk"].copy()
                    if not df_buruk.empty:
                        df_buruk["Kategori"] = df_buruk["Ulasan"].apply(deteksi_keluhan)
                        keluhan_counts = df_buruk["Kategori"].value_counts().reset_index()
                        keluhan_counts.columns = ["Kategori Masalah", "Jumlah"]
                        fig_bar = px.bar(
                            keluhan_counts,
                            x="Jumlah",
                            y="Kategori Masalah",
                            orientation="h",
                            color="Jumlah",
                            color_continuous_scale="Reds",
                        )
                        fig_bar.update_layout(
                            yaxis={"categoryorder": "total ascending"},
                            margin=dict(t=10, b=10, l=10, r=10),
                        )
                        st.plotly_chart(fig_bar, use_container_width=True)
                    else:
                        st.success("Tidak ada ulasan buruk yang terdeteksi!")

        # ==================== TAB 3: DATA ULASAN ====================
        with tab3:
            with st.container(border=True):
                c_filter, c_dl = st.columns([4, 1], vertical_alignment="bottom")
                with c_filter:
                    pilihan_filter = st.multiselect(
                        "Filter Sentimen:",
                        options=["Baik", "Buruk", "Netral"],
                        default=["Baik", "Buruk", "Netral"],
                    )
                df_tampil = df[df["Sentimen"].isin(pilihan_filter)][
                    ["Tanggal", "Pengguna", "Bintang", "Sentimen", "Skor", "Ulasan"]
                ]
                with c_dl:
                    csv_data = df_tampil.to_csv(index=False).encode("utf-8")
                    st.download_button(
                        label="📥 Download CSV",
                        data=csv_data,
                        file_name=f"analisis_{info_app['appId']}.csv",
                        mime="text/csv",
                        use_container_width=True,
                    )

                st.dataframe(df_tampil, use_container_width=True, height=450)
else:
    st.info(
        "Masukkan nama aplikasi pada kolom pencarian di atas, lalu klik **Analisis** untuk mulai."
    )