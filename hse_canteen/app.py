import streamlit as st
import pandas as pd
from datetime import datetime, timedelta
import time

st.set_page_config(page_title="Админка столовой ВШЭ", layout="wide")
st.title("🍽️ Панель управления меню столовой")

# ============================================================
# БЛОК 0: ЗАГРУЗКА ДАННЫХ С ДИНАМИЧЕСКИМИ ДАТАМИ
# ============================================================
@st.cache_data
def load_data():
    """Загружает CSV и пересчитывает даты относительно сегодняшнего дня."""
    df = pd.read_csv("menu.csv")
    df['date'] = pd.to_datetime(df['date']).dt.date
    
    today = datetime.now().date()
    min_date = df['date'].min()  # "день 1" нашего меню
    delta_days = (today - min_date).days
    
    # Создаём сдвинутую колонку для отображения
    df['date_display'] = df['date'] + timedelta(days=delta_days)
    return df, delta_days

df, delta_days = load_data()

# ============================================================
# БЛОК 1: УПРАВЛЕНИЕ СТАТУСАМИ БЛЮД
# ============================================================
st.subheader("1. Управление статусами блюд")
st.info("💡 Меняйте статусы прямо в таблице. Данные сохраняются в CSV при нажатии кнопки.")

# Готовим таблицу для отображения (только нужные колонки)
display_df = df[['dish_id', 'name', 'category', 'price', 'allergens', 'status', 'date_display']].copy()
display_df.columns = ['ID', 'Название', 'Категория', 'Цена (₽)', 'Аллергены', 'Статус', 'Дата']

# Интерактивный редактор таблицы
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
    num_rows="fixed",  # нельзя добавлять/удалять строки
    use_container_width=True,
    key="menu_editor"
)

# Кнопка сохранения
if st.button("💾 Сохранить изменения в menu.csv"):
    # Обновляем статусы в исходном DataFrame
    df['status'] = edited_df['Статус'].values
    
    # Возвращаем даты к исходным (вычитаем сдвиг)
    df['date'] = df['date_display'] - timedelta(days=delta_days)
    df['date'] = df['date'].astype(str)
    
    # Сохраняем в CSV в правильном порядке колонок
    df[['dish_id', 'name', 'category', 'price', 'allergens', 'status', 
        'date', 'description', 'is_demo']].to_csv("menu.csv", index=False)
    
    st.success("✅ Данные сохранены! Бот теперь видит актуальные статусы.")
    st.cache_data.clear()  # сбрасываем кэш, чтобы данные обновились

st.divider()

# ============================================================
# БЛОК 2: ИИ-СУММАРИЗАЦИЯ ОТЗЫВОВ
# ============================================================
st.subheader("2. ИИ-суммаризация отзывов (за неделю)")
st.info("ℹ️ Этот блок генерируется LLM. Персональные данные (имена, ники, телефоны) автоматически удаляются.")

# Инициализация состояния
if 'ai_summary' not in st.session_state:
    st.session_state.ai_summary = None

# Кнопка генерации
if st.button("🤖 Сгенерировать сводку с помощью LLM"):
    with st.spinner("LLM анализирует отзывы, удаляет ПДн и формирует JSON..."):
        time.sleep(2)  # имитация работы API
        
        # Это точный JSON, который вернёт наш Промпт №3 (Суммаризация)
        # В реальном проекте здесь будет requests.post к OpenRouter/GigaChat
        st.session_state.ai_summary = {
            "positive_themes": [
                "Вкусные вегетарианские опции",
                "Адекватные цены на завтраки"
            ],
            "negative_themes": [
                "Долгое ожидание горячего",
                "Нехватка информации о составе соусов",
                "Холодные гарниры после 15:00"
            ],
            "summary": "Студенты довольны выбором безлактозных блюд и ценами, но просят добавить больше горячих гарниров после 15:00 и улучшить информирование о составе."
        }

# Отображение результата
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
    
    # 🔴 БЛОК ПРОВЕРКИ ЧЕЛОВЕКОМ (Human-in-the-loop)
    st.markdown("---")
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