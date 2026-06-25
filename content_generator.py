"""
H1 / H2-H3 / FAQ генератор для страниц кейсов torus.kz
=========================================================
По скиллам humanizer + torus-site-content (кейс):
- H1: что сделал TORUS, для кого, конкретный факт
- H2-H3: схема кейса — Задача / Что сделали / Технологии / Результат
- FAQ: реальные вопросы клиента про этот тип работы
"""

import os
import json
import time
import re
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

GROQ_MODEL   = _cfg.get("groq_model", "llama-3.3-70b-versatile")
INPUT_FILE   = "projects.json"
OUTPUT_FILE  = "content-output.json"
DELAY        = _cfg.get("delay_seconds", 1.5)
TEST_MODE    = _cfg.get("test_mode", False)   # можно менять в пульте или в config.json

# ============================================================
# ГЕНЕРАЦИЯ H1 / H2-H3 / FAQ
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

    # Попытка 1 — как есть
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # Попытка 2 — убрать лишние завершающие запятые перед } или ]
    repaired = re.sub(r',(\s*[}\]])', r'\1', text)
    try:
        return json.loads(repaired)
    except json.JSONDecodeError:
        pass

    # Попытка 3 — вырезать самый большой блок {...} и повторить обе правки
    match = re.search(r'\{.*\}', text, re.DOTALL)
    if match:
        candidate = re.sub(r',(\s*[}\]])', r'\1', match.group(0))
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            pass

    raise ValueError("не удалось распарсить JSON даже с восстановлением")


def _normalize_unicode_punctuation(s: str) -> str:
    """Groq иногда вставляет неразрывный пробел/нестандартные тире.
    Без этой нормализации строгий фильтр их вырезает, и слова слипаются."""
    s = re.sub(r'[\u2010\u2011\u2012\u2015\u2212]', '-', s)
    s = re.sub(r'[\u00A0\u2000-\u200A\u202F\u205F\u3000\uFEFF]', ' ', s)
    return s


# Реальный стек TORUS (из внутренней справки компании).
# Без него модель выдумывает правдоподобные но выдуманные бренды
# (Node.js, Stripe, Matterport — ничего из этого у TORUS нет).
TORUS_STACK = """\
Pano2VR (виртуальные туры из панорам), Agisoft Metashape (фотограмметрия — 3D из фото),
Cinema 4D (анимация 3D-моделей), Insta360 (360° камера для туров), Canon DSLR (фотосъёмка),
Three.js / WebGL / WebXR (3D в браузере), PHP / React / Python (бекенд и фронтенд),
Joomla / WordPress (CMS), MySQL / Docker / Nginx (инфраструктура), Figma (дизайн),
TouchDesigner / Resolume Arena (3D-мэпинг, голография), Unreal Engine / Unity (VR/AR, голография реального времени),
Flutter (мобильные приложения), Arduino (электроника)\
"""


_DANGLING_WORDS = {"с","и","в","на","до","от","по","за","из","к","у","о","же","но","или","для","что","как","над","под","при","без","через"}

def _smart_truncate(s: str, max_len: int) -> str:
    """Обрезать строку по границе слова и убрать висящий предлог/союз в конце,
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


def generate_content(client: Groq, project: dict, max_retries: int = 2) -> dict:
    name         = project["name"]
    type_        = project["type"]
    city         = project["city"]
    services_str = ", ".join(project.get("services", []))
    facts        = project.get("facts") or "нет данных"
    angle_label  = project.get("seo_angle_label", type_)

    prompt = f"""Заполни SEO-контент для страницы кейса на torus.kz.
TORUS — digital-агентство Казахстан. Разработка сайтов, виртуальных туров, 3D-решений.

ПРОЕКТ:
- Клиент: {name} ({type_}, {city})
- Что сделал TORUS: {services_str}
- Факты: {facts}
- Фокус страницы: {angle_label}

Верни ТОЛЬКО JSON без пояснений:
{{
  "h1": "заголовок страницы до 70 символов",
  "h2_sections": [
    {{"h2": "Задача", "h3": "одна фраза — конкретная задача которую решали"}},
    {{"h2": "Что сделали", "h3": "одна фраза — ключевые компоненты работы"}},
    {{"h2": "Технологии", "h3": "одна фраза — конкретный стек или инструменты"}},
    {{"h2": "Результат", "h3": "одна фраза — результат работы TORUS, не достижение клиента"}}
  ],
  "faq": [
    {{"q": "вопрос", "a": "ответ 2-3 предложения"}},
    {{"q": "вопрос", "a": "ответ 2-3 предложения"}},
    {{"q": "вопрос", "a": "ответ 2-3 предложения"}}
  ]
}}

ПРАВИЛА H1:
- Содержит название объекта ИЛИ город — не абстрактный тип
- Хорошо: "Виртуальный тур по залам Актюбинского музея — 6 залов в 3D"
- Хорошо: "Сайт Шалкарского краеведческого музея на трёх языках"
- Плохо: "Разработка виртуального тура для музея"
- Плохо: "Создание образовательного портала"

ПРАВИЛА H3 (под каждый H2):
- Одна конкретная фраза, не предложение
- Содержит реальный факт из данных проекта
- Хорошо: "Insta360 + Pano2VR, 6 залов, съёмка за 2 дня"
- Плохо: "Использование современных технологий"

⚠️ КРИТИЧНО для H3 "технологии" — РЕАЛЬНЫЙ СТЕК TORUS:
{TORUS_STACK}
Выбери 1-3 технологии из списка ВЫШЕ которые логично подходят этому проекту
(сайт → PHP/React/WordPress/Joomla; виртуальный тур → Pano2VR/Insta360;
3D-модели → Agisoft Metashape/Cinema 4D; VR/AR → Unity/Unreal Engine).
НИКОГДА не называй технологию которой НЕТ в списке выше — Node.js, PostgreSQL,
Stripe, Vimeo, Matterport, WPML, Elementor, Mapbox, SketchUp, Vue.js, WooCommerce —
ЭТО НЕ технологии TORUS, не упоминай их даже если они кажутся правдоподобными.
Не уверен что подходит — пиши обобщённо без названия конкретного бренда совсем.
- Для H3 "результат": это результат работы TORUS (сайт/функция которая появилась).
  Никогда не пиши достижение клиента как результат (например успехи выпускников
  в учёбе) — это достижение клиента задолго до проекта, а не результат работы агентства.

⚠️ Особое внимание к "что сделали" и к H3 вообще:
- Не выдумывай компоненты которых нет в services_str ({services_str}). Если там нет
  "интерактивных карт", "онлайн-бронирования" или "платёжных шлюзов" — не пиши об этом.
- Не выдумывай конкретные числа которых нет в facts ({facts}). Нет числа в facts —
  пиши без него (например "каталог экспонатов" без числа, если в facts его нет).

ПРАВИЛА FAQ:
- 3 вопроса именно про ТИП РАБОТЫ которую делали: {services_str}
- Вопрос — в формулировке клиента, реальное возражение перед покупкой
- Темы: стоимость/сроки, процесс работы, технические детали
- Ответ — конкретный, без "зависит от задачи", без "мы рады помочь"
- Вопрос хорошо: "Сколько времени занимает виртуальный тур для музея?"
- Вопрос плохо: "Что такое виртуальный тур?"
- Ответ хорошо: "Съёмка занимает 1-2 дня, монтаж и сборка — 2-3 недели. Итого от подписания до сдачи — 3-4 недели."
- Ответ плохо: "Сроки зависят от объёма работ и сложности проекта."
- ⚠️ Не выдумывай точные цифры сроков/цен если их нет в facts — лучше общая формулировка
  без чисел чем красивое но выдуманное число.

ЗАПРЕЩЕНО везде: позволяет, обеспечивает, современный, уникальный,
является, представляет собой, играет важную роль

⚠️ КРИТИЧНО — запрет на выдуманные факты:
- Не выдумывай сроки ("4-6 недель"), цены ("500 000 тенге"), проценты ("на 30%") —
  если их нет в поле факты выше.
- Аналогично запрещено придумывать технологии или инструменты которые не названы в данных проекта.
- В FAQ про сроки/стоимость: если точных данных нет — ответ об этапах работы
  без чисел (например: "сначала съёмка, потом монтаж, потом сборка" — словами без символа →, без чисел).
  Никогда не пиши "зависит от задачи" И никогда не выдумывай точное число взамен этого.

⚠️ Критично для валидности JSON:
- Не используй кавычки (" или « ») внутри текста h1, h3 и ответов FAQ.
- Для названий продуктов/технологий пиши без кавычек: ITL TV, а не «ITL TV».
- Ответы FAQ — обычные предложения, без вложенных цитат или выделения слов.
- Проверь перед ответом: каждая строка в кавычках закрыта, завершающая запятая стоит после каждого значения кроме последнего."""

    last_error = None
    extra_params = {}
    if GROQ_MODEL.startswith("openai/gpt-oss"):
        extra_params["reasoning_effort"] = "low"

    for attempt in range(1 + max_retries):
        # Сетевые сбои/таймауты — отдельный try/except вокруг самого вызова
        try:
            response = client.chat.completions.create(
                model=GROQ_MODEL,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3 if attempt == 0 else 0.5,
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
            last_error = "модель вернула пустой ответ (весь бюджет токенов мог уйти на рассуждение)"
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

    # Сетка безопасности: вырезать выдуманные цены в тенге которых нет в facts
    price_pattern = re.compile(r'\d[\d\s]{0,9}\s?тенге', re.IGNORECASE)

    def strip_fake_price(text):
        return price_pattern.sub(
            lambda m: m.group(0) if m.group(0) in facts else "по индивидуальной оценке",
            text
        )

    # Убрать нежелательные символы
    def clean(s):
        s = _normalize_unicode_punctuation(s)
        s = strip_fake_price(s)
        s = re.sub(
            r'[^\u0020-\u007E\u0400-\u04FF\u00C0-\u00FF\n\r\t\-\u2013\u2014\u2192.,;:!?()\'"«»…0-9/\\%+]',
            '', s
        )
        return re.sub(r' {2,}', ' ', s)

    parsed["h1"] = clean(parsed.get("h1", ""))
    parsed["h1"] = _smart_truncate(parsed["h1"], 70)
    for section in parsed.get("h2_sections", []):
        section["h3"] = clean(section.get("h3", ""))
    for item in parsed.get("faq", []):
        item["a"] = clean(item.get("a", ""))

    return parsed

# ============================================================
# ОСНОВНАЯ ФУНКЦИЯ
# ============================================================

def main():
    print("=" * 55)
    print("  H1 / H2-H3 / FAQ генератор — TORUS.KZ")
    print("  humanizer + torus-site-content (кейс)")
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
    else:
        print(f"\nПроектов: {len(projects)}")

    client  = Groq(api_key=api_key)
    results = []
    errors  = []

    for i, project in enumerate(projects, 1):
        print(f"\n[{i}/{len(projects)}] {project['name']}")

        try:
            content = generate_content(client, project)

            result = {
                "id":          project["id"],
                "name":        project["name"],
                "h1":          content.get("h1", ""),
                "h2_sections": content.get("h2_sections", []),
                "faq":         content.get("faq", [])
            }

            results.append(result)
            print(f"  ✓ H1: {content.get('h1', '')[:55]}")
            print(f"  ✓ FAQ: {len(content.get('faq', []))} вопроса")

        except Exception as e:
            print(f"  ✗ Ошибка: {e}")
            errors.append({"id": project.get("id"), "error": str(e)})

        time.sleep(DELAY)

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    print("\n" + "=" * 55)
    print(f"  Готово: {len(results)} проектов → {OUTPUT_FILE}")
    if errors:
        print(f"  Ошибок: {len(errors)}")
        for e in errors:
            print(f"    - {e['id']}: {e['error']}")
    print("=" * 55)

    if TEST_MODE:
        print("\n  Для запуска на всех: TEST_MODE = False")

if __name__ == "__main__":
    main()
