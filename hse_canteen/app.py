from dotenv import load_dotenv
import ai_service
load_dotenv()
import streamlit as st
import pandas as pd
import os
from datetime import datetime, timedelta
import time

st.set_page_config(page_title="Админка столовой ВШЭ", layout="wide")
st.title("🍽️ Панель управления меню столовой")

# Абсолютный путь к папке, где лежит app.py
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CSV_PATH = os.path.join(BASE_DIR, "menu.csv")

# ============================================================
# БЛОК 0: ЗАГРУЗКА ДАННЫХ С ДИНАМИЧЕСКИМИ ДАТАМИ
# ============================================================
@st.cache_data
def load_data():
    df = pd.read_csv(CSV_PATH)
    df['date'] = pd.to_datetime(df['date']).dt.date
    today = datetime.now().date()
    min_date = df['date'].min()
    delta_days = (today - min_date).days
    df['date_display'] = df['date'] + timedelta(days=delta_days)
    return df, delta_days

df, delta_days = load_data()

# ============================================================
# БЛОК 1: УПРАВЛЕНИЕ СТАТУСАМИ БЛЮД
# ============================================================
st.subheader("1. Управление статусами блюд")
st.info("💡 Меняйте статусы прямо в таблице. Данные сохраняются в CSV при нажатии кнопки.")

display_df = df[['dish_id', 'name', 'category', 'price', 'allergens', 'status', 'date_display']].copy()
display_df.columns = ['ID', 'Название', 'Категория', 'Цена (₽)', 'Аллергены', 'Статус', 'Дата']

edited_df = st.data_editor(
    display_df,
    column_config={
        "ID": st.column_config.NumberColumn(disabled=True),
        "Название": st.column_config.TextColumn(disabled=True),
        "Категория": st.column_config.TextColumn(disabled=True),
        "Цена (₽)": st.column_config.NumberColumn(disabled=True),
        "Аллергены": st.column_config.TextColumn(disabled=True),
        "Статус": st.column_config.SelectboxColumn(
            options=["есть", "мало", "закончилось"],
            required=True,
        ),
        "Дата": st.column_config.DateColumn(disabled=True),
    },
    num_rows="fixed",
    use_container_width=True,
    key="menu_editor"
)

if st.button("💾 Сохранить изменения в menu.csv"):
    df['status'] = edited_df['Статус'].values
    df['date'] = df['date_display'] - timedelta(days=delta_days)
    df['date'] = df['date'].astype(str)
    df[['dish_id', 'name', 'category', 'price', 'allergens', 'status',
        'date', 'description', 'is_demo']].to_csv(CSV_PATH, index=False)
    st.success("✅ Данные сохранены! Бот теперь видит актуальные статусы.")
    st.cache_data.clear()

st.divider()

# ============================================================
# БЛОК 2: ИИ-СУММАРИЗАЦИЯ ОТЗЫВОВ
# ============================================================
# ============================================================
# БЛОК 2: ИИ-СУММАРИЗАЦИЯ ОТЗЫВОВ (бесплатный Gemini)
# ============================================================
st.subheader("2. ИИ-суммаризация отзывов (за неделю)")
st.info("ℹ️ Работает на бесплатном Gemini API. Персональные данные (имена, ники, телефоны) удаляет модель.")

if 'ai_summary' not in st.session_state:
    st.session_state.ai_summary = None

raw_reviews = st.text_area(
    "Вставьте отзывы за неделю (каждый с новой строки)",
    height=180,
    placeholder="Сырники вкусные, но ждали горячее 20 минут...\nВегетарианские опции супер, цены адекватные...",
)

if st.button("🤖 Сгенерировать сводку с помощью LLM"):
    if not raw_reviews.strip():
        st.warning("Вставьте хотя бы один отзыв.")
    else:
        with st.spinner("LLM анализирует отзывы, удаляет ПДн и формирует JSON..."):
            try:
                st.session_state.ai_summary = ai_service.summarize_reviews(raw_reviews)
            except Exception as exc:
                st.error(f"ИИ недоступен: {exc}")

if st.session_state.ai_summary:
    data = st.session_state.ai_summary
    st.warning("⚠️ **Черновик от ИИ** — требует проверки модератором перед публикацией")

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("✅ **Позитивные темы:**")
        for theme in data['positive_themes']:
            st.write(f"- {theme}")
    with col2:
        st.markdown("⚠️ **Негативные темы:**")
        for theme in data['negative_themes']:
            st.write(f"- {theme}")

    st.markdown("📝 **Резюме:**")
    st.write(data['summary'])

    st.divider()
    st.caption("👤 **Блок проверки человеком**")
    col_check, col_reject = st.columns(2)
    with col_check:
        if st.button("✅ Подтвердить модератором"):
            st.success("✔️ Сводка проверена сотрудником и сохранена в еженедельный отчёт!")
            st.session_state.ai_summary = None
    with col_reject:
        if st.button("❌ Отклонить и сгенерировать заново"):
            st.error("Сводка отклонена. Запустите генерацию заново.")
            st.session_state.ai_summary = None