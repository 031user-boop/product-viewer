import os
import io
import requests
import pandas as pd
from PIL import Image
from bs4 import BeautifulSoup

import streamlit as st
from streamlit.runtime.uploaded_file_manager import UploadedFile

# ===================== CONFIG =====================
st.set_page_config(
    page_title="Product Search with Image (Web)",
    page_icon="🔎",
    layout="centered",
)

# ===================== THEME & GLOBAL CSS =====================
BLACKPINK_CSS = """
<style>
/* พื้นหลังหลัก */
.stApp { background: #000000; color: #e6e6e6; }

/* ซ่อนแถบด้านบน/ล่างของ Streamlit */
header, footer { visibility: hidden; }

/* ซ่อนปุ่ม fullscreen ที่ Streamlit แปะบนรูป */
button[title="View fullscreen"],
button[aria-label="View fullscreen"] { display: none !important; }

/* หัวข้อ */
h1, h2, h3, h4, h5, h6 { color: #ff69b4 !important; }

/* ปุ่ม */
.stButton>button {
  background: #FE819A !important;
  color: #262626 !important;
  border: 0 !important;
  border-radius: 12px !important;
  padding: 0.6rem 1rem !important;
}
.stButton>button:hover { background: #ffb6c1 !important; }

/* กล่อง input */
.stTextInput>div>div>input, .stTextArea textarea {
  background: #fff0f5 !important;
  color: #111111 !important;
  border: 2px solid #ff69b4 !important;
  border-radius: 10px !important;
}

/* ระยะขอบภายใน */
.block-container { padding-top: 1.2rem; }
</style>
"""
st.markdown(BLACKPINK_CSS, unsafe_allow_html=True)

# ===================== UTILITIES =====================
REQUIRED_COLS = {"Item code", "Barcode", "Product name", "Price", "Link"}

@st.cache_data(show_spinner=False)
def load_dataframe(default_path: str | None = None) -> pd.DataFrame | None:
    """
    พยายามโหลด DataFrame จาก dataphoto.xlsx ถ้ามี
    default_path: โฟลเดอร์เดียวกับ app.py หรือ assets/dataphoto.xlsx
    """
    candidates = []
    if default_path:
        candidates.append(default_path)
    candidates.append(os.path.abspath("dataphoto.xlsx"))
    candidates.append(os.path.abspath(os.path.join("assets", "dataphoto.xlsx")))

    for p in candidates:
        if p and os.path.exists(p):
            try:
                df = pd.read_excel(p)
                return df
            except Exception:
                pass
    return None

def validate_df(df: pd.DataFrame) -> tuple[bool, str]:
    cols = set(df.columns)
    if not REQUIRED_COLS.issubset(cols):
        return False, f"ไฟล์ไม่มีคอลัมน์ที่จำเป็น: {sorted(REQUIRED_COLS)} (คอลัมน์ที่พบ: {sorted(cols)})"
    return True, ""

def convert_google_photos_link(url: str) -> str:
    """แปลงลิงก์ Google Photos → รูปตรงจาก og:image"""
    try:
        headers = {"User-Agent": "Mozilla/5.0"}
        r = requests.get(url, headers=headers, timeout=15)
        r.raise_for_status()
        soup = BeautifulSoup(r.text, "html.parser")
        og_image = soup.find("meta", property="og:image")
        if og_image and og_image.get("content"):
            img_url = og_image["content"]
            if "=" in img_url:
                img_url = img_url.split("=")[0]
            return img_url
    except Exception:
        pass
    return url

def coerce_link(link: str) -> str:
    if not link:
        return link
    if "photos.app.goo.gl" in link:
        return convert_google_photos_link(link)
    return link

def fetch_image_bytes(url: str) -> bytes:
    r = requests.get(url, timeout=20)
    r.raise_for_status()
    return r.content

def search_first(df: pd.DataFrame, keyword: str) -> pd.Series | None:
    if not keyword:
        return None
    key = keyword.strip().lower()
    sub = df[
        df["Item code"].astype(str).str.lower().str.contains(key, na=False) |
        df["Barcode"].astype(str).str.lower().str.contains(key, na=False) |
        df["Product name"].astype(str).str.lower().str.contains(key, na=False)
    ]
    if sub.empty:
        return None
    return sub.iloc[0]

# ===================== UI =====================
st.markdown("## Product Search with Image (Web)")

# Data source (ย่อไว้ตลอด)
df_default = load_dataframe()
with st.expander("แหล่งข้อมูล (Data source)", expanded=False):
    if df_default is not None:
        st.success("โหลด `dataphoto.xlsx` สำเร็จ")
    else:
        st.warning("ไม่พบ `dataphoto.xlsx` ในโฟลเดอร์เดียวกับแอป หรือ `assets/dataphoto.xlsx` — โปรดอัปโหลดไฟล์")

    uploaded: UploadedFile | None = st.file_uploader("อัปโหลด Excel/CSV (ถ้าต้องการแทนไฟล์เดิม)", type=["xlsx","xls","csv"])
    btn_reload = st.button("Reload dataphoto.xlsx")

# เลือก DataFrame
df_in_use = None
error_msg = ""

if uploaded is not None:
    try:
        if uploaded.name.lower().endswith((".xlsx",".xls")):
            df_in_use = pd.read_excel(uploaded)
        else:
            df_in_use = pd.read_csv(uploaded)
    except Exception as e:
        error_msg = f"อ่านไฟล์ที่อัปโหลดไม่สำเร็จ: {e}"
elif df_default is not None:
    df_in_use = df_default

if btn_reload:
    load_dataframe.clear()
    df_default = load_dataframe()
    if df_default is not None:
        df_in_use = df_default
    else:
        error_msg = "ยังไม่พบ `dataphoto.xlsx` หลังจาก Reload"

if df_in_use is None:
    if error_msg:
        st.error(error_msg)
    st.stop()

ok, msg = validate_df(df_in_use)
if not ok:
    st.error(msg)
    st.stop()

# ======= ค้นหา (ปุ่มข้างช่อง, จัดระดับบรรทัดเดียวกัน) =======
st.markdown("### 🔍 ค้นหาสินค้า")
col_search, col_btn = st.columns([5, 1], vertical_alignment="bottom")
with col_search:
    q = st.text_input(
        "ค้นหาจาก Item code / Barcode / Product name",
        value="",
        placeholder="พิมพ์คำค้นแล้วกด Enter หรือกดปุ่ม ค้นหา"
    )
with col_btn:
    go = st.button("ค้นหา", use_container_width=True)

if go or q.strip():
    with st.spinner("กำลังค้นหา..."):
        row = search_first(df_in_use, q)

    if row is None:
        st.info("ไม่พบสินค้าตามคำค้นหา")
    else:
        # ดึงข้อมูล
        name = str(row.get("Product name",""))
        item_code = str(row.get("Item code",""))
        barcode = str(row.get("Barcode",""))
        price = row.get("Price","")
        mc01 = str(row.get("MC01",""))
        mc03 = str(row.get("MC03",""))
        link_raw = str(row.get("Link","")).strip()
        link = coerce_link(link_raw)

        # ======= Layout: ซ้ายรายละเอียด / ขวาพรีวิว =======
        left, right = st.columns([2, 1])

        with left:
            st.markdown("### รายละเอียดสินค้า")
            st.write(f"**Name:** {name}")  # แถว 1

            c1, c2 = st.columns(2)         # แถว 2
            with c1: st.write(f"**Barcode:** {barcode}")
            with c2: st.write(f"**Item code:** {item_code}")

            c3, c4 = st.columns(2)         # แถว 3
            with c3: st.write(f"**Category:** {mc01} / {mc03}")
            with c4: st.write(f"**Price:** {price} Baht")

        with right:
            if link:
                try:
                    with st.spinner("กำลังโหลดรูป..."):
                        img_bytes = fetch_image_bytes(link)

                        # เปิดรูปด้วย PIL และย่อโดยรักษาอัตราส่วน (ไม่ครอป)
                        pil_img = Image.open(io.BytesIO(img_bytes))
                        pil_img.thumbnail((800, 800))  # ลด resolution เพื่อแสดงผลเร็วขึ้น

                        # แสดงด้วย st.image (ไม่ครอป) ขนาดคงที่
                        st.image(pil_img, caption="Preview", width=250)

                        # JS: ดับเบิลคลิกที่ "รูป Preview" → fullscreen
                        st.markdown(
                            """
                            <script>
                            (function() {
                              // หา <img> ที่อยู่ใน figure ที่มี caption "Preview"
                              var targetImg = null;
                              var figs = document.querySelectorAll('figure');
                              figs.forEach(function(fig){
                                var cap = fig.querySelector('figcaption');
                                var img = fig.querySelector('img');
                                if (img && cap && /Preview/i.test(cap.innerText)) {
                                  targetImg = img;
                                }
                              });

                              function goFS(el){
                                if (!el) return;
                                if (el.requestFullscreen) el.requestFullscreen();
                                else if (el.webkitRequestFullscreen) el.webkitRequestFullscreen();
                              }

                              if (targetImg) {
                                targetImg.ondblclick = function(){ goFS(targetImg); };
                              }
                            })();
                            </script>
                            """,
                            unsafe_allow_html=True
                        )

                    # ปุ่มดาวน์โหลดรูปต้นฉบับ
                    st.download_button(
                        "ดาวน์โหลดรูปภาพ",
                        data=img_bytes,
                        file_name=f"{item_code or 'image'}.png",
                        mime="image/png"
                    )
                except Exception as e:
                    st.warning(f"ไม่สามารถโหลดรูปภาพได้: {e}")
            else:
                st.info("ไม่มีลิงก์รูปภาพในแถวนี้")































