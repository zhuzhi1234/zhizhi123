import streamlit as st
import fitz  # PyMuPDF
from PIL import Image
import io
import zipfile
import os

# --- 兼容性处理 ---
if hasattr(Image, 'Resampling'):
    RESAMPLE_MODE = Image.Resampling.LANCZOS
else:
    RESAMPLE_MODE = Image.LANCZOS

# ==========================================
# 🛠️ 通用工具函数
# ==========================================
def load_page_image(doc, page_num):
    """读取指定页码并转为图片"""
    if page_num < 0 or page_num >= len(doc):
        return None
    try:
        page = doc.load_page(page_num)
        pix = page.get_pixmap(matrix=fitz.Matrix(2, 2)) 
        return Image.open(io.BytesIO(pix.tobytes("png")))
    except Exception as e:
        return None

# ==========================================
# 模式 A：固定封面拼图
# ==========================================
def create_header_grid_layout(header_img, body_imgs, padding=20, bg_color=(240, 242, 245)):
    if not header_img: return None
    base_width = header_img.width
    grid_target_width = (base_width - 3 * padding) // 2
    if grid_target_width < 1: grid_target_width = 100

    resized_body = []
    for img in body_imgs:
        ratio = grid_target_width / float(img.width)
        h = int(img.height * ratio)
        resized_body.append(img.resize((grid_target_width, h), RESAMPLE_MODE))

    total_height = padding + header_img.height + padding
    row_heights = []
    for i in range(0, len(resized_body), 2):
        row_imgs = resized_body[i : i+2]
        h = max(img.height for img in row_imgs)
        row_heights.append(h)
        total_height += h + padding

    canvas_width = max(base_width, grid_target_width * 2 + 3 * padding)
    canvas = Image.new('RGB', (canvas_width, total_height), bg_color)
    
    header_x = (canvas_width - header_img.width) // 2
    canvas.paste(header_img, (header_x, padding))
    
    cy = padding + header_img.height + padding
    for i in range(0, len(resized_body), 2):
        canvas.paste(resized_body[i], (padding, cy))
        if i+1 < len(resized_body):
            canvas.paste(resized_body[i+1], (padding + grid_target_width + padding, cy))
        cy += row_heights[i//2] + padding
    return canvas

def process_mode_fixed_header(doc, filename, padding, bg_color):
    results = []
    total_pages = len(doc)
    page0 = load_page_image(doc, 0)
    if not page0: return []
    
    if total_pages == 1:
        img = create_header_grid_layout(page0, [], padding, bg_color)
        buf = io.BytesIO()
        img.save(buf, format='JPEG', quality=90)
        return [(f"{os.path.splitext(filename)[0]}_A模式_封面.jpg", buf.getvalue())]

    group_idx = 1
    for i in range(1, total_pages, 4):
        chunk = []
        for p in range(i, min(i+4, total_pages)):
            p_img = load_page_image(doc, p)
            if p_img: chunk.append(p_img)
        
        final_img = create_header_grid_layout(page0, chunk, padding, bg_color)
        buf = io.BytesIO()
        final_img.save(buf, format='JPEG', quality=90)
        results.append((f"{os.path.splitext(filename)[0]}_A模式_封面组_{group_idx:02d}.jpg", buf.getvalue()))
        group_idx += 1
    return results

# ==========================================
# 模式 B：垂直长图拼接
# ==========================================
def process_mode_vertical_stitch(doc, filename, pages_per_image, quality):
    total_pages = len(doc)
    generated_images = []
    for i in range(0, total_pages, pages_per_image):
        chunk_pages = []
        for j in range(i, min(i + pages_per_image, total_pages)):
            p_img = load_page_image(doc, j)
            if p_img: chunk_pages.append(p_img)
        if not chunk_pages: continue
            
        max_width = max(img.width for img in chunk_pages)
        total_height = sum(img.height for img in chunk_pages)
        stitched_img = Image.new('RGB', (max_width, total_height), (255, 255, 255))
        current_y = 0
        for img in chunk_pages:
            stitched_img.paste(img, (0, current_y))
            current_y += img.height
        img_byte_arr = io.BytesIO()
        stitched_img.save(img_byte_arr, format='JPEG', quality=quality)
        generated_images.append((f"{os.path.splitext(filename)[0]}_B模式_长图_{i+1}.jpg", img_byte_arr.getvalue()))
    return generated_images

# ==========================================
# 模式 C：左3右10 (左大右小)
# ==========================================
def process_mode_c(doc, filename, padding, bg_color):
    total_pages = len(doc)
    if total_pages < 1: return []
    left_imgs = [load_page_image(doc, i) for i in range(min(3, total_pages)) if load_page_image(doc, i)]
    right_imgs = [load_page_image(doc, i) for i in range(min(10, total_pages)) if load_page_image(doc, i)]
    if not left_imgs: return []

    left_target_width = 1000
    left_total_height = padding
    resized_left = []
    for img in left_imgs:
        ratio = left_target_width / float(img.width)
        h = int(img.height * ratio)
        resized_left.append(img.resize((left_target_width, h), RESAMPLE_MODE))
        left_total_height += h + padding

    left_strip = Image.new('RGB', (left_target_width, left_total_height), bg_color)
    cy = padding
    for img in resized_left:
        left_strip.paste(img, (0, cy))
        cy += img.height + padding

    if not right_imgs:
        buf = io.BytesIO()
        left_strip.save(buf, format='JPEG', quality=90)
        return [(f"{os.path.splitext(filename)[0]}_C模式.jpg", buf.getvalue())]

    temp_right_width = 500
    temp_right_height = padding
    resized_temp_right = []
    for img in right_imgs:
        ratio = temp_right_width / float(img.width)
        h = int(img.height * ratio)
        resized_temp_right.append(img.resize((temp_right_width, h), RESAMPLE_MODE))
        temp_right_height += h + padding

    temp_right_strip = Image.new('RGB', (temp_right_width, temp_right_height), bg_color)
    cy = padding
    for img in resized_temp_right:
        temp_right_strip.paste(img, (0, cy))
        cy += img.height + padding

    scale = left_total_height / float(temp_right_height)
    final_right_width = int(temp_right_width * scale)
    if final_right_width < 1: final_right_width = 10
    final_right_strip = temp_right_strip.resize((final_right_width, left_total_height), RESAMPLE_MODE)

    canvas = Image.new('RGB', (left_target_width + final_right_width + 3*padding, left_total_height), bg_color)
    canvas.paste(left_strip, (padding, 0))
    canvas.paste(final_right_strip, (padding + left_target_width + padding, 0))

    buf = io.BytesIO()
    canvas.save(buf, format='JPEG', quality=90)
    return [(f"{os.path.splitext(filename)[0]}_C模式_左大右小.jpg", buf.getvalue())]

# ==========================================
# 模式 D：左10右3 (左小右大)
# ==========================================
def process_mode_d(doc, filename, padding, bg_color):
    total_pages = len(doc)
    if total_pages < 1: return []
    right_imgs = [load_page_image(doc, i) for i in range(min(3, total_pages)) if load_page_image(doc, i)]
    left_imgs = [load_page_image(doc, i) for i in range(min(10, total_pages)) if load_page_image(doc, i)]
    if not right_imgs: return []

    right_target_width = 1000 
    right_total_height = padding
    resized_right = []
    for img in right_imgs:
        ratio = right_target_width / float(img.width)
        h = int(img.height * ratio)
        resized_right.append(img.resize((right_target_width, h), RESAMPLE_MODE))
        right_total_height += h + padding
        
    right_strip = Image.new('RGB', (right_target_width, right_total_height), bg_color)
    cy = padding
    for img in resized_right:
        right_strip.paste(img, (0, cy))
        cy += img.height + padding
        
    if not left_imgs:
        buf = io.BytesIO()
        right_strip.save(buf, format='JPEG', quality=90)
        return [(f"{os.path.splitext(filename)[0]}_D模式.jpg", buf.getvalue())]

    temp_left_width = 500
    temp_left_height = padding
    resized_temp_left = []
    for img in left_imgs:
        ratio = temp_left_width / float(img.width)
        h = int(img.height * ratio)
        resized_temp_left.append(img.resize((temp_left_width, h), RESAMPLE_MODE))
        temp_left_height += h + padding
        
    temp_left_strip = Image.new('RGB', (temp_left_width, temp_left_height), bg_color)
    cy = padding
    for img in resized_temp_left:
        temp_left_strip.paste(img, (0, cy))
        cy += img.height + padding
        
    scale = right_total_height / float(temp_left_height)
    final_left_width = int(temp_left_width * scale)
    if final_left_width < 1: final_left_width = 10
    final_left_strip = temp_left_strip.resize((final_left_width, right_total_height), RESAMPLE_MODE)
    
    final_w = final_left_width + right_target_width + 3 * padding
    final_h = right_total_height
    canvas = Image.new('RGB', (final_w, final_h), bg_color)
    canvas.paste(final_left_strip, (padding, 0))
    canvas.paste(right_strip, (padding + final_left_width + padding, 0))
    
    buf = io.BytesIO()
    canvas.save(buf, format='JPEG', quality=90)
    return [(f"{os.path.splitext(filename)[0]}_D模式_左小右大.jpg", buf.getvalue())]


# ==========================================
# 主界面逻辑
# ==========================================
st.set_page_config(page_title="PDF 自由组合拼图", page_icon="🧩", layout="wide")
st.title("🧩 PDF 自由组合拼图")

# --- 侧边栏 ---
with st.sidebar:
    st.header("☑️ 模式选择 (可多选)")
    
    # 改为 Checkbox (复选框)
    check_a = st.checkbox("A. 固定封面拼图 (小红书)", value=True)
    check_b = st.checkbox("B. 垂直长图拼接 (阅读版)", value=False)
    check_c = st.checkbox("C. 左3右10 (左大右小)", value=False)
    check_d = st.checkbox("D. 左10右3 (左小右大)", value=False)
    
    st.divider()
    st.header("⚙️ 参数设置")
    
    # 默认值
    bg_color_rgb = (240, 242, 245)
    padding_val = 20
    pages_n = 3
    img_q = 85

    # 智能显示设置：如果选中了 A, C, 或 D，就显示背景色设置
    if check_a or check_c or check_d:
        st.subheader("🎨 视觉设置 (适用于 A, C, D)")
        bg_hex = st.color_picker("背景颜色", "#f0f2f5")
        padding_val = st.slider("图片间距", 10, 60, 20)
        bg_color_rgb = tuple(int(bg_hex.lstrip('#')[i:i+2], 16) for i in (0, 2, 4))
    
    # 智能显示设置：如果选中了 B，就显示B的设置
    if check_b:
        st.subheader("📏 拼接设置 (适用于 B)")
        pages_n = st.number_input("B模式: 每几页拼一张?", 1, 20, 3)
        img_q = st.slider("B模式: 图片质量", 50, 100, 85)

# --- 主体区域 ---
uploaded_files = st.file_uploader("批量上传 PDF 文件", type=["pdf"], accept_multiple_files=True)

if uploaded_files:
    # 检查是否至少选择了一种模式
    if not (check_a or check_b or check_c or check_d):
        st.warning("⚠️ 请在左侧侧边栏至少勾选一种模式！")
    else:
        if st.button(f"🚀 开始生成 ({len(uploaded_files)} 个文件)", type="primary"):
            progress_bar = st.progress(0)
            status_text = st.empty()
            zip_buffer = io.BytesIO()
            total_count = 0
            
            with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
                total_files = len(uploaded_files)
                
                for idx, file in enumerate(uploaded_files):
                    status_text.text(f"正在处理 ({idx+1}/{total_files}): {file.name}")
                    
                    try:
                        doc = fitz.open(stream=file.read(), filetype="pdf")
                        images = []

                        # --- 核心自由组合逻辑 ---
                        # 只要勾选了哪个，就执行哪个，结果追加到列表里
                        if check_a:
                            images += process_mode_fixed_header(doc, file.name, padding_val, bg_color_rgb)
                        
                        if check_b:
                            images += process_mode_vertical_stitch(doc, file.name, pages_n, img_q)
                        
                        if check_c:
                            images += process_mode_c(doc, file.name, padding_val, bg_color_rgb)
                            
                        if check_d:
                            images += process_mode_d(doc, file.name, padding_val, bg_color_rgb)
                        
                        # 写入 ZIP
                        if images:
                            folder = os.path.splitext(file.name)[0]
                            for name, data in images:
                                zf.writestr(f"{folder}/{name}", data)
                            total_count += len(images)
                        
                    except Exception as e:
                        st.error(f"{file.name} 处理出错: {e}")
                    
                    progress_bar.progress((idx + 1) / total_files)
            
            status_text.success(f"✅ 全部搞定！共生成 {total_count} 张图片。")
            
            if total_count > 0:
                st.download_button(
                    "⬇️ 下载结果 (ZIP)",
                    data=zip_buffer.getvalue(),
                    file_name="Selected_Modes_Images.zip",
                    mime="application/zip",
                    type="primary"
                )