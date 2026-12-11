import streamlit as st
import pandas as pd
from io import BytesIO
from backend.db import init_db, get_counts, search_articles, search_journals, recent_runs

st.set_page_config(page_title="JurnalScope V12",page_icon="📚",layout="wide")
st.title("📚 JurnalScope V12")
st.caption("Database metadata jurnal dan artikel Indonesia — pencarian, pemantauan, dan ekspor.")

try:
    init_db()
    article_count,journal_count=get_counts()
except Exception as e:
    st.error(f"Koneksi database belum siap: {e}")
    st.info("Atur DATABASE_URL Neon di Streamlit Secrets sebelum menggunakan dashboard.")
    st.stop()

c1,c2,c3=st.columns(3)
c1.metric("Total artikel",f"{article_count:,}")
c2.metric("Total jurnal",f"{journal_count:,}")
c3.metric("Target awal","15.000 artikel / 8.000 jurnal")

tab1,tab2,tab3=st.tabs(["🔎 Cari Artikel","📖 Cari Jurnal","⚙️ Status Pengumpulan"])
with tab1:
    st.subheader("Pencarian artikel")
    q=st.text_input("Kata kunci / judul / penulis / DOI",key="article_q")
    f1,f2=st.columns(2)
    year=f1.number_input("Tahun (0 = semua)",min_value=0,max_value=2100,value=0)
    journal=f2.text_input("Nama jurnal (opsional)")
    if st.button("Cari artikel",type="primary"):
        rows=search_articles(q,None if year==0 else int(year),journal)
        df=pd.DataFrame(rows)
        st.write(f"Menampilkan {len(df):,} hasil (maksimal 5.000).")
        st.dataframe(df,use_container_width=True,hide_index=True)
        if not df.empty:
            st.download_button("⬇️ Download CSV",df.to_csv(index=False).encode("utf-8-sig"),
                               "jurnalscope_articles.csv","text/csv")
            buf=BytesIO()
            with pd.ExcelWriter(buf,engine="openpyxl") as writer: df.to_excel(writer,index=False,sheet_name="Articles")
            st.download_button("⬇️ Download Excel",buf.getvalue(),"jurnalscope_articles.xlsx",
                               "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
with tab2:
    st.subheader("Pencarian jurnal")
    jq=st.text_input("Nama jurnal atau ISSN",key="journal_q")
    if st.button("Cari jurnal"):
        df=pd.DataFrame(search_journals(jq))
        st.write(f"Menampilkan {len(df):,} hasil (maksimal 5.000).")
        st.dataframe(df,use_container_width=True,hide_index=True)
        if not df.empty:
            st.download_button("⬇️ Download CSV jurnal",df.to_csv(index=False).encode("utf-8-sig"),
                               "jurnalscope_journals.csv","text/csv")
            buf=BytesIO()
            with pd.ExcelWriter(buf,engine="openpyxl") as writer: df.to_excel(writer,index=False,sheet_name="Journals")
            st.download_button("⬇️ Download Excel jurnal",buf.getvalue(),"jurnalscope_journals.xlsx",
                               "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
with tab3:
    st.subheader("Riwayat pengumpulan")
    st.caption("Dashboard menampilkan hasil impor yang sudah tercatat di database. Refresh halaman untuk melihat perubahan terbaru.")
    st.dataframe(pd.DataFrame(recent_runs()),use_container_width=True,hide_index=True)
    st.warning("GitHub Actions berjalan sesuai jadwal dan batas kuota; bukan proses 24/7 nonstop.")
