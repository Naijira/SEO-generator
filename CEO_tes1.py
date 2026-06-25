import os
import google.genai as genai
import requests
from pytrends.request import TrendReq

# ТЕСТ 1 — Яндекс подсказки
print("=== ЯНДЕКС ===")
query = "краеведческий музей Актобе"
encoded = requests.utils.quote(query)
headers = {"User-Agent": "Mozilla/5.0"}
r = requests.get(f"https://suggest.yandex.ru/suggest-ff.cgi?part={encoded}&lr=159", headers=headers)
keywords = r.json()[1]
print(keywords)

# ТЕСТ 2 — pytrends
print("\n=== GOOGLE TRENDS ===")
pt = TrendReq(hl='ru-RU', geo='KZ')
pt.build_payload([query], geo='KZ')
related = pt.related_queries()
top = related[query]['top']
if top is not None:
    print(top[['query','value']].head(5).to_string())
else:
    print("Нет данных")

# ТЕСТ 3 — Gemini
print("\n=== GEMINI ===")
client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
response = client.models.generate_content(
    model="gemini-2.0-flash",
    contents="Напиши SEO title до 60 символов для сайта краеведческого музея в Актобе, Казахстан."
)
print(response.text)