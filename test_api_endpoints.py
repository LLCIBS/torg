"""Тестовый скрипт для проверки доступных эндпоинтов BCS Trade API"""
import requests
import json

REFRESH_TOKEN = "eyJhbGciOiJIUzUxMiIsInR5cCIgOiAiSldUIiwia2lkIiA6ICJhYTk0ZWExNC1jNDdlLTRhNmQtYjZlYy1hMjQ3NmVjNTYwMTMifQ.eyJleHAiOjE3NzQ1MzI1NzUsImlhdCI6MTc2Njc1NjU3NSwianRpIjoiYjg5N2Q5YjQtNzBlYy00OWQ5LWI0ZTYtOGFiNWEzYWIzYTU3IiwiaXNzIjoiaHR0cHM6Ly9pbnQubXlicm9rZXIuZ2xvYmFsLmJjcy90cmFkZS1hcGkta2V5Y2xvYWsvcmVhbG1zL3RyYWRlYXBpIiwiYXVkIjoiaHR0cHM6Ly9pbnQubXlicm9rZXIuZ2xvYmFsLmJjcy90cmFkZS1hcGkta2V5Y2xvYWsvcmVhbG1zL3RyYWRlYXBpIiwic3ViIjoiZjo4YjcyMzhhNy1kMzc5LTQzZTItYTZkMS0yOTkzM2U3YmMzMjU6Njg0ZGQ1NjAtYmFmNC00NTRhLWE5ODMtYzRmZDA1Zjg1ZWE5IiwidHlwIjoiUmVmcmVzaCIsImF6cCI6InRyYWRlLWFwaS13cml0ZSIsInNpZCI6ImI2NjJlZjdjLWUyMGQtNGRhNS1hNWIzLTNjNWRkMWJkZGI5NCIsInNjb3BlIjoib3BlbmlkIHJvbGVzIGFjciB3ZWItb3JpZ2lucyBiYXNpYyJ9.JnLElqC2Xwp7TQRvo3hBSkBEJQaifg_oJbwd_dVRYCgmUs9yCqhAEVDbfDvfwTgXnQaDU8GsOVx29cv9kkc4qA"
SYMBOL = "GLH6"
AUTH_URL = "https://be.broker.ru/trade-api-keycloak/realms/tradeapi/protocol/openid-connect/token"

session = requests.Session()
payload = {"client_id": "trade-api-write", "refresh_token": REFRESH_TOKEN, "grant_type": "refresh_token"}

print("=== Тестирование BCS Trade API ===\n")
print("1. Авторизация...")
auth_res = session.post(AUTH_URL, data=payload, timeout=15)
if auth_res.status_code == 200:
    access_token = auth_res.json().get("access_token")
    session.headers.update({"Authorization": f"Bearer {access_token}"})
    print(f"   ✓ Успешно получен токен\n")
else:
    print(f"   ✗ Ошибка: {auth_res.status_code}\n")
    exit(1)

test_urls = [
    ("Свечи (v1)", "https://api.bcs.ru/tradeapi/v1/quotes/candles", {"symbol": SYMBOL, "interval": "M5", "count": 10}),
    ("Свечи (http)", "https://trade-api.bcs.ru/http/quotes/candles", {"symbol": SYMBOL, "interval": "M5", "count": 10}),
    ("Позиции", "https://api.bcs.ru/tradeapi/v1/portfolio/positions", {"account": "82PLx1f"}),
    ("Инструменты", "https://api.bcs.ru/tradeapi/v1/instruments", {}),
    ("Котировки", "https://api.bcs.ru/tradeapi/v1/quotes", {"symbol": SYMBOL}),
]

print("2. Тестирование эндпоинтов:\n")
for name, url, params in test_urls:
    try:
        res = session.get(url, params=params, timeout=10)
        status_icon = "✓" if res.status_code == 200 else "✗"
        print(f"{status_icon} {name}: {res.status_code}")
        print(f"   URL: {url}")
        if res.status_code == 200:
            data = res.json()
            print(f"   Ответ: {str(data)[:200]}...")
        elif res.status_code != 404:
            print(f"   Ошибка: {res.text[:200]}")
        print()
    except Exception as e:
        print(f"✗ {name}: исключение - {e}\n")

