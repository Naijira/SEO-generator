"""
SEO Генератор для TORUS.KZ
===========================
Промпт по правилам humanizer + torus-site-content:
- abstract = что делал TORUS технически, не достижения клиента
- keywords = только реальные услуги проекта, без синонимов
- конкретика вместо общих слов
"""

import os
import json
import re
import time
import requests
from groq import Groq

# ============================================================
# НАСТРОЙКИ
# ============================================================

def _load_gui_config():
    try:
        with open("config.json", "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {}

_cfg = _load_gui_config()

GROQ_MODEL    = _cfg.get("groq_model", "llama-3.3-70b-versatile")
YANDEX_REGION = "159"
DELAY         = _cfg.get("delay_seconds", 0.8)
INPUT_FILE    = "projects.json"
OUTPUT_FILE   = "seo-output.json"
SITE_BASE     = "https://torus.kz/projects"
TEST_MODE     = _cfg.get("test_mode", False)    # можно менять в пульте или в config.json
RESUME_MODE   = _cfg.get("resume_mode", False)

# ============================================================
# МАППИНГ: ключевое слово услуги → типы SEO-запросов
# Только эти типы допустимы для каждой услуги
# ============================================================

SERVICE_TO_QUERY_TYPES = {
    "виртуальный тур": [
        "виртуальный тур {тип} {город}",
        "заказать виртуальный тур Казахстан",
        "виртуальный тур на сайте Insta360 Pano2VR",
        "360 тур для {тип}",
    ],
    "3D-тур": [
        "3D тур по {тип}",
        "интерактивный 3D тур Казахстан",
        "3D тур онлайн для {тип}",
    ],
    "3D-модели": [
        "3D моделирование экспонатов",
        "оцифровка экспонатов 3D Казахстан",
        "создание 3D модели для музея",
    ],
    "сайт": [
        "разработка сайта {тип} Казахстан",
        "сайт для {тип} под ключ",
        "веб разработка {тип} {город}",
    ],
    "образовательный портал": [
        "образовательный портал для {тип}",
        "портал для педагогов Казахстан",
        "разработка учебного портала",
    ],
    "многоязычный сайт": [
        "многоязычный сайт на {N} языках Казахстан",
        "разработка сайта с {N} языками",
        "сайт на казахском русском английском",
    ],
    "интернет-ТВ": [
        "сайт с интернет ТВ каналом",
        "встроенное видео в школьном сайте",
        "школьный портал с медиа разделом",
    ],
    "интерактивная карта": [
        "интерактивная карта на сайте",
        "ГИС карта для государственного портала",
        "интерактивная карта учреждений региона",
    ],
    "QR-навигация": [
        "QR навигация для исторических объектов",
        "QR коды на памятниках культуры",
        "цифровая QR навигация Казахстан",
    ],
    "туристический портал": [
        "туристический портал для региона Казахстан",
        "разработка регионального туристического сайта",
        "цифровой гид по региону",
    ],
    "инвестиционный портал": [
        "инвестиционный портал с геокартой",
        "государственный инвестиционный сайт Казахстан",
        "геоинформационный портал для инвесторов",
    ],
    "система продажи билетов": [
        "онлайн продажа билетов Казахстан",
        "система тикетинга для мероприятий",
        "разработка платформы продажи билетов",
    ],
    "виртуальные выставки": [
        "виртуальные выставки для библиотеки",
        "онлайн выставка на сайте библиотеки",
        "виртуальная экспозиция для культурного учреждения",
    ],
    "интерактивная экспозиция": [
        "интерактивная экспозиция для музея",
        "цифровая музейная экспозиция",
        "мультимедийная экспозиция Казахстан",
    ],
}

# ============================================================
# УНИКАЛЬНЫЕ SEED-ЗАПРОСЫ ПОД КАЖДЫЙ SEO_ANGLE
# ============================================================

ANGLE_SEEDS = {
    "school-with-tv-channel": ["школьный сайт с интернет ТВ", "разработка сайта лицея с медиа", "сайт школы ТВ канал"],
    "trilingual-museum-site": ["трёхязычный сайт для музея Казахстан", "разработка сайта музея три языка", "музейный сайт RU KK EN"],
    "teachers-educational-portal": ["образовательный портал для педагогов", "методический портал учителя", "портал управления образования"],
    "3d-museum-tour-models": ["3D тур и модели для музея", "оцифровка экспонатов 3D", "3D сканирование музея"],
    "school-gifted-virtual-tour": ["сайт школы для одарённых детей", "школа интернат виртуальный тур", "образовательный портал школа Казахстан"],
    "college-virtual-tour-3lang": ["сайт колледжа виртуальный тур", "разработка портала колледжа три языка", "колледж онлайн тур по корпусу"],
    "multilingual-4lang-chinese": ["сайт на четырёх языках с китайским", "разработка сайта фонда четыре языка", "многоязычный сайт Казахстан китайский"],
    "planetarium-3d-browser-scene": ["сайт планетария 3D сцена", "разработка сайта планетария", "3D сцена в браузере без плагинов"],
    "kindergarten-network-personalized": ["сайт сети детских садов", "разработка сайта детсад с филиалами", "портал для родителей детского сада"],
    "library-virtual-exhibitions-online": ["виртуальные выставки для библиотеки", "сайт библиотечной системы Казахстан", "онлайн справочная библиотека"],
    "national-museum-digital-platform": ["национальная платформа для музеев Казахстана", "цифровой портал музеев страны", "разработка музейной платформы с нуля"],
    "tourism-portal-business-city": ["туристический портал для делового города", "разработка туристического сайта Казахстан", "региональный гид для командировочных"],
    "museum-site-longterm-support": ["поддержка и развитие сайта музея", "долгосрочное сопровождение государственного сайта", "обслуживание музейного сайта Казахстан"],
    "regional-ticketing-platform": ["система онлайн продажи билетов регион", "платформа тикетинга мероприятий Казахстан", "разработка системы продажи билетов"],
    "theatre-afisha-repertoire": ["сайт театра с афишей Казахстан", "разработка сайта театра онлайн репертуар", "театральный сайт с расписанием"],
    "international-forum-site": ["сайт международного форума Казахстан", "разработка многоязычного сайта конференции", "деловой форум онлайн платформа"],
    "investment-gis-portal": ["инвестиционный портал с ГИС картой", "государственный инвестиционный сайт с картой", "геоинформационный портал для инвестиций"],
    "regional-tourism-wko": ["туристический портал ЗКО Казахстан", "региональный туристический сайт Уральск", "цифровой гид по Западному Казахстану"],
    "historical-pedagogical-college": ["сайт педагогического колледжа", "разработка сайта педколледж Казахстан", "историческое учебное заведение онлайн"],
    "kazakh-first-school-virtual-tour": ["казахскоязычный школьный сайт с туром", "двуязычный школьный портал", "сайт школы казахский как основной язык"],
    "gymnasium-named-virtual-tour": ["сайт гимназии с виртуальным туром Казахстан", "разработка сайта гимназии", "гимназия онлайн тур по школе"],
    "qr-heritage-navigation": ["QR навигация по памятникам истории", "цифровая QR навигация культурные объекты", "QR коды на исторических памятниках"],
    "memorial-interactive-exposition": ["интерактивный мемориальный музей онлайн", "виртуальный тур мемориал Казахстан", "цифровой культурный архив"],
    "complex-museum-multitool": ["многофункциональный сайт краеведческого музея", "сайт музея для разных аудиторий", "сложный музейный портал разработка"],
    "archaeological-site": ["цифровой проект для археологического памятника", "сайт исторического объекта Казахстан", "разработка сайта культурное наследие"],
    "art-museum-site": ["сайт музея изобразительных искусств", "разработка сайта для художественного музея", "галерея искусства онлайн Казахстан"],
    "success-stories-platform": ["платформа историй успеха", "портал историй Казахстан", "разработка контентного портала"],
    "virtual-tour-regional-museum": ["виртуальный тур для краеведческого музея Актобе", "заказать виртуальный тур музей Казахстан", "Insta360 Pano2VR тур для музея"],
}

# ============================================================
# СБОР КЛЮЧЕВЫХ СЛОВ — ЯНДЕКС
# ============================================================

def get_yandex_keywords(query: str) -> list:
    try:
        encoded = requests.utils.quote(query)
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
        url = f"https://suggest.yandex.ru/suggest-ff.cgi?part={encoded}&lr={YANDEX_REGION}"
        r = requests.get(url, headers=headers, timeout=8)
        data = r.json()
        return data[1] if len(data) > 1 else []
    except Exception as e:
        print(f"    [!] Яндекс: {e}")
        return []

def get_google_keywords(query: str) -> list:
    try:
        encoded = requests.utils.quote(query)
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
        url = f"https://clients1.google.com/complete/search?client=firefox&q={encoded}&hl=ru&gl=kz"
        r = requests.get(url, headers=headers, timeout=8)
        data = r.json()
        return data[1] if len(data) > 1 else []
    except Exception as e:
        print(f"    [!] Google: {e}")
        return []

def build_fallback_queries(project: dict) -> list:
    """Более широкие запросы на случай если узкие seed-запросы из ANGLE_SEEDS
    ничего не нашли — подсказки работают только для реально вводившихся
    запросов. ⚠️ все запросы всегда с географией — без этого Yandex на баре́й
    тиф "краеведческий музей" вернёт музеи из других совсем городов."""
    type_  = project["type"]
    city   = project["city"]
    region = project["region"]
    return [
        f"{type_} {city}",
        f"сайт {type_}",
        f"разработка сайта {city}",
        f"{type_} {region}",
    ]

# Большие города РК/Стран 1 и темы которые выскочили как шум в фоллбэке
# (музей в Петропавловске, театр в Москве и т.д.). Город проекта всегда разрешён.
_NOISE_CITIES = [
    "петропавловск", "караганда", "алматы", "астана", "шы́мкент", "павлодар",
    "се́мей", "костанай", "кызылорда", "же́зказган", "туркестан",
    "в-оскемения или усть-каме́ногорск", "москва", "минск", "крым",
    "краснодар", "абакан", "можга", "раздольно", "старокрымск", "пмр",
]

def collect_keywords(project: dict) -> list:
    angle = project.get("seo_angle", "")
    seeds = ANGLE_SEEDS.get(angle, [f"разработка сайта {project['type']} Казахстан"])
    own_city = project["city"].lower()
    all_kw = set()

    def try_seeds(query_list, limit_per_seed=4):
        for seed in query_list:
            yandex_kw = get_yandex_keywords(seed)
            all_kw.update(yandex_kw[:limit_per_seed])
            time.sleep(DELAY)
            google_kw = get_google_keywords(seed)
            all_kw.update(google_kw[:limit_per_seed])
            time.sleep(DELAY)

    def is_other_city(phrase: str) -> bool:
        """Отбраковывает подсказки про другие города/регионы —
        баре́й запрос без контекста возвращает подсказки из разных городов."""
        p = phrase.lower()
        for noise in _NOISE_CITIES:
            if noise in p and noise not in own_city:
                return True
        return False

    # Попытка 1 — узкие seed-запросы под конкретный угол
    try_seeds(seeds[:3])

    # Попытка 2 — если ничего не нашлось, пробуем более широкие реальные запросы
    clean = [k for k in all_kw if 1 <= len(k.split()) <= 8 and not is_other_city(k)]
    if len(clean) < 3:
        print("    [.] узкие запросы пустые — пробую резервные запросы...")
        try_seeds(build_fallback_queries(project), limit_per_seed=5)
        clean = [k for k in all_kw if 1 <= len(k.split()) <= 8 and not is_other_city(k)]

    return clean[:20]

# ============================================================
# ГЕНЕРАЦИЯ SEO — GROQ
# Написано по двум скиллам:
# 1. humanizer — никаких синонимов, конкретика, не ИИ-финалы
# 2. torus-site-content (кейс) — описываем работу TORUS, не достижения клиента
# ============================================================

def safe_parse_json(text: str) -> dict:
    """Парсит JSON с несколькими уровнями восстановления —
    Groq иногда ломает синтаксис из-за кавычек внутри строк или
    лишних завершающих запятых."""
    if "```" in text:
        text = text.split("```")[1]
        if text.startswith("json"):
            text = text[4:]
    text = text.strip()

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    repaired = re.sub(r',(\s*[}\]])', r'\1', text)
    try:
        return json.loads(repaired)
    except json.JSONDecodeError:
        pass

    match = re.search(r'\{.*\}', text, re.DOTALL)
    if match:
        candidate = re.sub(r',(\s*[}\]])', r'\1', match.group(0))
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            pass

    raise ValueError("не удалось распарсить JSON даже с восстановлением")


def _normalize_unicode_punctuation(s: str) -> str:
    """Groq иногда вставляет неразрывный пробел/нестандартные тире между словами.
    Без этой нормализации строгий фильтр по белому списку просто вырезает
    эти символы, и слова слипаются вместе ("интернеттв" вместо "интернет-тв")."""
    # разные тире/дефисы → обычный дефис
    s = re.sub(r'[\u2010\u2011\u2012\u2015\u2212]', '-', s)
    # разные неразрывные/узкие пробелы → обычный пробел
    s = re.sub(r'[\u00A0\u2000-\u200A\u202F\u205F\u3000\uFEFF]', ' ', s)
    return s


_DANGLING_WORDS = {"с","и","в","на","до","от","по","за","из","к","у","о","же","но","или","для","что","как","над","под","при","без","через"}

# Реальный стек TORUS — без этого списка модель выдумывает
# в abstract правдоподобные но несуществующие бренды.
TORUS_STACK = "Pano2VR, Agisoft Metashape, Cinema 4D, Insta360, Canon DSLR, Three.js/WebGL/WebXR, PHP/React/Python, Joomla/WordPress, MySQL/Docker/Nginx, Figma, TouchDesigner/Resolume Arena, Unreal Engine/Unity, Flutter, Arduino"

def _truncate_clean(s: str, max_len: int) -> str:
    """Обрезать строку до max_len символов по границе слова —
    сетка безопасности если модель проигнорировала лимит в промпте.
    Дополнительно отрезает висящие предлоги/союзы в конце,
    иначе получается обрыв типа "...в уральске с"."""
    s = s.strip()
    if len(s) <= max_len:
        return s
    cut = s[:max_len]
    if " " in cut:
        cut = cut[:cut.rfind(" ")]
    cut = cut.rstrip(" ,.-—–")
    while True:
        words = cut.split()
        if len(words) > 1 and words[-1].lower().strip(",.") in _DANGLING_WORDS:
            cut = " ".join(words[:-1]).rstrip(" ,.-—–")
        else:
            break
    return cut


def _truncate_title(s: str, max_len: int) -> str:
    """Обрезать title так чтобы не потерять суффикс "— TORUS" — обычный
    _truncate_clean режет всю строку и иногда вырезает сам суффикс вместе с тире."""
    s = s.strip()
    suffix = ""
    base = s
    for variant in (" — TORUS", " - TORUS", " TORUS"):
        if s.endswith(variant):
            suffix = " — TORUS"
            base = s[:-len(variant)].rstrip()
            break
    budget = max_len - len(suffix)
    if len(base) > budget:
        base = _truncate_clean(base, budget)
    result = (base + suffix).strip()
    # Первая буква всегда заглавная
    if result:
        result = result[0].upper() + result[1:]
    return result


def generate_seo(client: Groq, project: dict, keywords: list, max_retries: int = 2) -> dict:
    kw_text     = "\n".join(f"- {k}" for k in keywords) if keywords else "- нет данных"
    services    = project.get("services", [])
    services_str = ", ".join(services)
    facts       = project.get("facts") or "нет данных"
    angle_label = project.get("seo_angle_label", project["type"])
    name        = project["name"]
    city        = project["city"]
    type_       = project["type"]

    prompt = f"""Ты SEO-редактор компании TORUS.KZ (digital-агентство, Казахстан).
Заполни 4 SEO-поля для страницы кейса. Читай каждое правило внимательно.

═══════════════════════════════════════
ДАННЫЕ ПРОЕКТА
═══════════════════════════════════════
Клиент: {name}
Тип: {type_}, {city}
TORUS сделал (только это!): {services_str}
Факты: {facts}
Фокус страницы: {angle_label}
Ключевые слова из Яндекса: {kw_text}

═══════════════════════════════════════
ПРАВИЛО 1 — TITLE (строго до 60 символов)
═══════════════════════════════════════
Формат: [Конкретная услуга] для [объект или город] — TORUS
Должен содержать: название города ИЛИ конкретное имя объекта.
НЕ писать абстрактно — "для районного музея" плохо, "музея в Шалкаре" хорошо.

Хорошо: "Сайт музея в Шалкаре на трёх языках — TORUS"
Хорошо: "Виртуальный тур по Актюбинскому музею — TORUS"
Плохо:  "Трёхязычный сайт для районного музея — TORUS"
Плохо:  "Разработка сайта культурного объекта — TORUS"

═══════════════════════════════════════
ПРАВИЛО 2 — METADESCRIPTION (120–160 символов)
═══════════════════════════════════════
Адресовано потенциальному клиенту который ищет эту услугу.
Структура: что TORUS сделал + для кого + конкретный факт или технология.
Заканчивать на факт, не на призыв.

Структура: "TORUS разработал [услуга] для [name] в [city]: [факт из facts или services]. [Конкретный технический факт]."
⚠️ Не придумывай технологии которых нет в данных проекта.

═══════════════════════════════════════
ПРАВИЛО 3 — KEYWORDS (ровно 8 фраз через запятую)
═══════════════════════════════════════
⚠️ КРИТИЧНО: ключи только для услуг из списка "{services_str}".
Если "виртуальный тур" НЕТ в этом списке — никаких ключей про туры.
Если "3D-модели" НЕТ в списке — никаких ключей про 3D.

Каждая из 8 фраз — РАЗНЫЙ тип запроса.
⚠️ ПРИМЕРЫ НИЖЕ — только структура. НЕ копировать слова из примеров в ответ.
Используй ТОЛЬКО данные из блока ДАННЫЕ ПРОЕКТА выше.

1. Услуга + тип клиента → используй: {type_} и первую услугу из {services_str}
2. Услуга + город → используй: {city} и услугу из {services_str}
3. Конкретная функция → используй: конкретный компонент из {services_str}
4. Намерение → используй: "заказать [услуга из services_str] Казахстан"
5. Стоимость/процесс → "стоимость [услуга из services_str]" или "этапы разработки [услуга]"
6. Специфичная числовая/техническая деталь → используй только измеримую часть {facts}
   (количество языков, залов, объектов). ⚠️ Два запрета:
   (a) Никогда не бери из facts фразы про людей/выпускников/посетителей —
   это достижение клиента, не запрос про услугу TORUS.
   (b) Если в facts НЕТ точного числа — НИКОГДА не выдумывай своё. Используй
   только те числа которые буквально названы в facts. Нет точного числа —
   выбери другой тип запроса из этого списка.
   Запрещено: выдумать "3 зала", "5 QR-кодов", "10 зон" если этих чисел нет в facts.
7. Проблема клиента → "как сделать [услуга из services_str] для [{type_}]"
8. Другой конкретный компонент из {services_str} который ещё не использовался выше.
   ⚠️ Не изобретай новый компонент которого нет в {services_str} (например "интерактивные карты",
   "онлайн-бронирование", "платёжные шлюзы" — если их нет в списке услуг). Для типа 8
   выбирай ровно из того списка услуг который дан выше.

⚠️ Важно: типы 1 и 8 не должны быть просто переставленными местами одних и тех же слов.
Пример плохого: "сайт школа-лицей" и "школа-лицей сайт" — один и тот же запрос, так нельзя.

Каждая из 8 фраз — разный тип запроса, разные слова, разный смысл.

═══════════════════════════════════════
ПРАВИЛО 4 — ABSTRACT (2 предложения для Schema.org)
═══════════════════════════════════════
Правило torus-site-content: кейс описывает РАБОТУ TORUS, не достижения клиента.

Предложение 1: Что конкретно построил TORUS — перечисли компоненты.
  Формат: "TORUS разработал [тип проекта] для [клиент]: [компонент 1], [компонент 2], [компонент 3]."
Предложение 2: Техническое или структурное решение которое было ключевым.
  ⚠️ реальный стек TORUS: {TORUS_STACK}
  Называй технологию только из этого списка и только если она есть в services_str/{facts}.
  Никогда не называй Laravel, Node.js, микросервисы, Stripe, Matterport — это НЕ технологии TORUS.
  Не уверен что подходит — пиши обще ("реализован на веб-стеке агентства") без бренда.

ЗАПРЕЩЕНО в abstract:
- писать о достижениях клиента ("выпускники поступили в...", "аудитория расширилась")
- заканчивать на "что позволяет...", "обеспечивает...", "расширяет..."
- "который включает в себя", "и другие ресурсы", "широкий спектр"
- "является", "представляет собой"

Структура:
  П.1: "TORUS разработал [тип] для [name]: [компонент из services], [компонент], [компонент]."
  П.2: "[Ключевое техническое или структурное решение проекта]." — заканчивается на факт.
⚠️ НЕ упоминай достижения клиента, только что сделал TORUS.

═══════════════════════════════════════
ЗАПРЕЩЁННЫЕ СЛОВА (везде):
уникальный, современный, инновационный, передовой,
является, представляет собой, позволяет, обеспечивает,
расширить аудиторию, улучшить доступ, интернет-ресурс,
играет важную роль, широкий спектр
═══════════════════════════════════════

Верни ТОЛЬКО JSON без пояснений и markdown:
{{
  "title": "...",
  "metaDescription": "...",
  "keywords": "фраза1, фраза2, фраза3, фраза4, фраза5, фраза6, фраза7, фраза8",
  "abstract": "Предложение 1. Предложение 2."
}}"""

    # GPT-OSS — рассуждающая модель: тратит токены на внутренние раздумья до финального ответа.
    # Без reasoning_effort="low" и большего max_tokens всё может уйти на раздумья,
    # и ответ вернётся пустым.
    extra_params = {}
    if GROQ_MODEL.startswith("openai/gpt-oss"):
        extra_params["reasoning_effort"] = "low"

    last_error = None
    for attempt in range(1 + max_retries):
        try:
            response = client.chat.completions.create(
                model=GROQ_MODEL,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.2,
                max_tokens=1500,
                timeout=30,
                **extra_params
            )
        except Exception as e:
            last_error = f"сетевая ошибка: {e}"
            if attempt < max_retries:
                print(f"    [!] {last_error} — повтор через 3с")
                time.sleep(3)
                continue
            raise ValueError(f"не удалось связаться с Groq после {max_retries + 1} попыток: {last_error}")

        text = response.choices[0].message.content.strip()
        if not text:
            last_error = "пустой ответ (возможно весь бюджет токенов ушёл на рассуждение)"
            if attempt < max_retries:
                time.sleep(1)
                continue
            raise ValueError(f"пустой ответ после {max_retries + 1} попыток: {last_error}")

        try:
            parsed = safe_parse_json(text)
            break
        except (ValueError, json.JSONDecodeError) as e:
            last_error = e
            if attempt < max_retries:
                time.sleep(1)
                continue
            raise ValueError(f"JSON не распарсился после {max_retries + 1} попыток: {last_error}")

    # Убрать случайные не-кириллические/не-латинские символы (баг модели)
    # Сначала нормализовать нестандартные пробелы/тире (иначе слова слибнутся), потом убрать всё постороннее
    for field in ["title", "metaDescription", "keywords", "abstract"]:
        if field in parsed:
            parsed[field] = _normalize_unicode_punctuation(parsed[field])
            parsed[field] = re.sub(r'[^\u0020-\u007E\u0400-\u04FF\u00C0-\u00FF\n\r\t\-–—.,;:!?()\'"«»…0-9/\\%+]', '', parsed[field])

    # Сетка безопасности: title ≤ 60, metaDescription ≤ 160, keywords ровно 8
    parsed["title"] = _truncate_title(parsed.get("title", ""), 60)
    parsed["metaDescription"] = _truncate_clean(parsed.get("metaDescription", ""), 160)

    kw_list = [k.strip() for k in parsed.get("keywords", "").split(",") if k.strip()]

    # Дополнительная защита: вырезать ключи про достижения клиента даже если
    # промпт-инструкцию модель игнорировала
    achievement_words = ["выпускник", "поступил", "лауреат", "чемпион", "победител", "посетител", "зритель", "ученик"]
    before_filter = len(kw_list)
    kw_list = [k for k in kw_list if not any(w in k.lower() for w in achievement_words)]
    if len(kw_list) < before_filter:
        print(f"    [!] вырезано {before_filter - len(kw_list)} keyword(с) про достижение клиента")

    if len(kw_list) > 8:
        kw_list = kw_list[:8]
    elif len(kw_list) < 8 and len(kw_list) > 0:
        print(f"    [!] keywords: получено {len(kw_list)} вместо 8")
    parsed["keywords"] = ", ".join(kw_list)

    return parsed

# ============================================================
# ОСНОВНАЯ ФУНКЦИЯ
# ============================================================

def main():
    print("=" * 55)
    print("  SEO Генератор — TORUS.KZ")
    print("  humanizer + torus-site-content")
    print("=" * 55)

    api_key = os.environ.get("GROQ_API_KEY", "")
    if not api_key:
        print('\nОШИБКА: $env:GROQ_API_KEY = "gsk_..."')
        return

    if not os.path.exists(INPUT_FILE):
        print(f"\nОШИБКА: {INPUT_FILE} не найден")
        return

    with open(INPUT_FILE, "r", encoding="utf-8") as f:
        projects = json.load(f)

    if TEST_MODE:
        projects = projects[:3]
        print(f"\n[ТЕСТ] Первые 3 проекта")
        results = []
    elif RESUME_MODE and os.path.exists(OUTPUT_FILE):
        with open(OUTPUT_FILE, "r", encoding="utf-8") as f:
            results = json.load(f)
        done_ids = {r["id"] for r in results}
        projects = [p for p in projects if p["id"] not in done_ids]
        print(f"\n[РЕЗЮМЕ] Уже готово: {len(done_ids)}, осталось: {len(projects)}")
    else:
        results = []
        print(f"\nПроектов: {len(projects)}")
    client  = Groq(api_key=api_key)
    errors  = []

    for i, project in enumerate(projects, 1):
        print(f"\n[{i}/{len(projects)}] {project['name']}")
        print(f"  Фокус: {project.get('seo_angle_label', '—')}")
        print(f"  Услуги: {', '.join(project.get('services', []))}")

        try:
            print("  Собираю ключевые слова...")
            keywords = collect_keywords(project)
            print(f"  Найдено: {len(keywords)} ключей")

            print("  Генерирую SEO...")
            seo = generate_seo(client, project, keywords)

            lang = ";".join(project.get("languages", ["ru"]))
            result = {
                "id":                  project["id"],
                "seo_angle":           project.get("seo_angle", ""),
                "title":               seo.get("title", ""),
                "metaDescription":     seo.get("metaDescription", ""),
                "keywords":            seo.get("keywords", ""),
                "abstract":            seo.get("abstract", ""),
                "canonicalUrl":        f"{SITE_BASE}/{project['id']}",
                "ogType":              "website",
                "inLanguage":          lang,
                "countryOfOrigin":     "Kazakhstan",
                "contentLocation":     (project['region'] if project['city'] == project['region'] else f"{project['city']}, {project['region']}"),
                "isAccessibleForFree": True,
                "isFamilyFriendly":    True,
                "publisher_name":      "TORUS.KZ",
                "creator_name":        "TORUS.KZ"
            }

            results.append(result)
            print(f"  ✓ {seo.get('title', '')}")

        except Exception as e:
            print(f"  ✗ Ошибка: {e}")
            errors.append({"id": project.get("id"), "error": str(e)})

        time.sleep(1)

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    print("\n" + "=" * 55)
    print(f"  Готово: {len(results)} кейсов → {OUTPUT_FILE}")
    if errors:
        print(f"  Ошибок: {len(errors)}")
        for e in errors:
            print(f"    - {e['id']}: {e['error']}")
    print("=" * 55)

    if TEST_MODE:
        print("\n  Для запуска на всех: TEST_MODE = False")

if __name__ == "__main__":
    main()
