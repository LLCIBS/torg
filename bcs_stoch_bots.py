import requests
import time
import pandas as pd
import pandas_ta as ta

# --- НАСТРОЙКИ ---
REFRESH_TOKEN = "eyJhbGciOiJIUzUxMiIsInR5cCIgOiAiSldUIiwia2lkIiA6ICJhYTk0ZWExNC1jNDdlLTRhNmQtYjZlYy1hMjQ3NmVjNTYwMTMifQ.eyJleHAiOjE3NzQ1MzI1NzUsImlhdCI6MTc2Njc1NjU3NSwianRpIjoiYjg5N2Q5YjQtNzBlYy00OWQ5LWI0ZTYtOGFiNWEzYWIzYTU3IiwiaXNzIjoiaHR0cHM6Ly9pbnQubXlicm9rZXIuZ2xvYmFsLmJjcy90cmFkZS1hcGkta2V5Y2xvYWsvcmVhbG1zL3RyYWRlYXBpIiwiYXVkIjoiaHR0cHM6Ly9pbnQubXlicm9rZXIuZ2xvYmFsLmJjcy90cmFkZS1hcGkta2V5Y2xvYWsvcmVhbG1zL3RyYWRlYXBpIiwic3ViIjoiZjo4YjcyMzhhNy1kMzc5LTQzZTItYTZkMS0yOTkzM2U3YmMzMjU6Njg0ZGQ1NjAtYmFmNC00NTRhLWE5ODMtYzRmZDA1Zjg1ZWE5IiwidHlwIjoiUmVmcmVzaCIsImF6cCI6InRyYWRlLWFwaS13cml0ZSIsInNpZCI6ImI2NjJlZjdjLWUyMGQtNGRhNS1hNWIzLTNjNWRkMWJkZGI5NCIsInNjb3BlIjoib3BlbmlkIHJvbGVzIGFjciB3ZWItb3JpZ2lucyBiYXNpYyJ9.JnLElqC2Xwp7TQRvo3hBSkBEJQaifg_oJbwd_dVRYCgmUs9yCqhAEVDbfDvfwTgXnQaDU8GsOVx29cv9kkc4qA"
ACCOUNT_ID    = "82PLx1f"
SYMBOL        = "GLH6"

# НОВЫЙ URL ИЗ ДОКУМЕНТАЦИИ СО СКРИНШОТА
AUTH_URL      = "https://be.broker.ru/trade-api-keycloak/realms/tradeapi/protocol/openid-connect/token"
DATA_URL      = "https://trade-api.bcs.ru/http"

def run_bot_v10():
    session = requests.Session()
    session.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "application/json"
    })

    # 1. АВТОРИЗАЦИЯ (Новый формат по скриншоту)
    print("Попытка авторизации через Keycloak (be.broker.ru)...")
    payload = {
        "client_id": "trade-api-write", # Для торговли, как на скрипте
        "refresh_token": REFRESH_TOKEN,
        "grant_type": "refresh_token"
    }
    
    # Важно: данные отправляются через data= (form-urlencoded), а не json=
    auth_res = session.post(AUTH_URL, data=payload)
    
    if auth_res.status_code == 200:
        access_token = auth_res.json().get("access_token")
        print("АВТОРИЗАЦИЯ УСПЕШНА!")
        session.headers.update({"Authorization": f"Bearer {access_token}"})
    else:
        print(f"Ошибка {auth_res.status_code}")
        print(f"Ответ: {auth_res.text[:200]}")
        return

    # 2. РАБОЧИЙ ЦИКЛ
    print(f"--- Бот Sniper запущен (Счет: {ACCOUNT_ID}) ---")
    while True:
        try:
            # Получение данных (эндпоинт для свечей обычно остается старым)
            res = session.get(f"{DATA_URL}/quotes/candles", params={"symbol": SYMBOL, "interval": "M15", "count": 50})
            
            if res.status_code == 200:
                data = res.json().get("candles", [])
                if data:
                    df = pd.DataFrame(data).rename(columns={'h':'high','l':'low','c':'close'})
                    stoch = ta.stoch(df['high'], df['low'], df['close'], k=15, d=5, smooth_k=5)
                    k_c, d_c = stoch.iloc[-1, 0], stoch.iloc[-1, 1]
                    print(f"[{time.strftime('%H:%M:%S')}] OK. Stoch: K={k_c:.2f}, D={d_c:.2f}")
            elif res.status_code == 401:
                print("Обновление токена...")
                # Повтор авторизации...
            
            time.sleep(60)
        except Exception as e:
            print(f"Ошибка: {e}")
            time.sleep(10)

if __name__ == "__main__":
    run_bot_v10()
