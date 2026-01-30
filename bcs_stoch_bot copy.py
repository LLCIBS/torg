import requests
import time
import pandas as pd
import pandas_ta as ta
import urllib3

# Отключаем предупреждения SSL
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# =================================================================
# НАСТРОЙКИ (АНАЛОГ INPUT В MQL4)
# =================================================================
REFRESH_TOKEN = "eyJhbGciOiJIUzUxMiIsInR5cCIgOiAiSldUIiwia2lkIiA6ICJhYTk0ZWExNC1jNDdlLTRhNmQtYjZlYy1hMjQ3NmVjNTYwMTMifQ.eyJleHAiOjE3NzQ1MzI1NzUsImlhdCI6MTc2Njc1NjU3NSwianRpIjoiYjg5N2Q5YjQtNzBlYy00OWQ5LWI0ZTYtOGFiNWEzYWIzYTU3IiwiaXNzIjoiaHR0cHM6Ly9pbnQubXlicm9rZXIuZ2xvYmFsLmJjcy90cmFkZS1hcGkta2V5Y2xvYWsvcmVhbG1zL3RyYWRlYXBpIiwiYXVkIjoiaHR0cHM6Ly9pbnQubXlicm9rZXIuZ2xvYmFsLmJjcy90cmFkZS1hcGkta2V5Y2xvYWsvcmVhbG1zL3RyYWRlYXBpIiwic3ViIjoiZjo4YjcyMzhhNy1kMzc5LTQzZTItYTZkMS0yOTkzM2U3YmMzMjU6Njg0ZGQ1NjAtYmFmNC00NTRhLWE5ODMtYzRmZDA1Zjg1ZWE5IiwidHlwIjoiUmVmcmVzaCIsImF6cCI6InRyYWRlLWFwaS13cml0ZSIsInNpZCI6ImI2NjJlZjdjLWUyMGQtNGRhNS1hNWIzLTNjNWRkMWJkZGI5NCIsInNjb3BlIjoib3BlbmlkIHJvbGVzIGFjciB3ZWItb3JpZ2lucyBiYXNpYyJ9.JnLElqC2Xwp7TQRvo3hBSkBEJQaifg_oJbwd_dVRYCgmUs9yCqhAEVDbfDvfwTgXnQaDU8GsOVx29cv9kkc4qA"
ACCOUNT_ID    = "82PLx1f"
SYMBOL        = "GLH6"

K_PERIOD      = 15    # %K Length
D_PERIOD      = 5     # %D Smoothing
SLOWING       = 5     # %K Smoothing (Замедление)
UP_LEVEL      = 80    # Перекупленность
DOWN_LEVEL    = 20    # Перепроданность
LOT_SIZE      = 1     # Объем (в лотах)
CHECK_DELAY   = 20    # Интервал проверки (Таймфрейм M15)

# ЭНДПОИНТЫ ИЗ АКТУАЛЬНОЙ ДОКУМЕНТАЦИИ
AUTH_URL = "https://be.broker.ru/trade-api-keycloak/realms/tradeapi/protocol/openid-connect/token"
BASE_URL = "https://api.bcs.ru/tradeapi/v1"

class BCSStochBot:
    def __init__(self):
        self.access_token = None
        self.last_side = None # Храним текущую позицию (buy/sell)
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "application/json"
        })

    def auth(self):
        """Авторизация Keycloak (be.broker.ru)"""
        payload = {
            "client_id": "trade-api-write",
            "refresh_token": REFRESH_TOKEN,
            "grant_type": "refresh_token"
        }
        try:
            res = self.session.post(AUTH_URL, data=payload, timeout=15)
            if res.status_code == 200:
                self.access_token = res.json().get("access_token")
                self.session.headers.update({"Authorization": f"Bearer {self.access_token}"})
                print(f"[{time.strftime('%H:%M:%S')}] Авторизация успешна.")
                return True
            print(f"Ошибка авторизации: {res.status_code}")
            return False
        except Exception as e:
            print(f"Ошибка соединения: {e}")
            return False

    def get_candles(self):
        """Получение свечей (api.bcs.ru)"""
        url = f"{BASE_URL}/quotes/candles"
        params = {"symbol": SYMBOL, "interval": "M5", "count": 60}
        try:
            res = self.session.get(url, params=params, timeout=15)
            if res.status_code == 200:
                data = res.json().get("candles", [])
                if not data: return None
                df = pd.DataFrame(data).rename(columns={'h':'high','l':'low','c':'close'})
                return df
            elif res.status_code == 401:
                self.auth()
            return None
        except Exception as e:
            print(f"Ошибка получения свечей: {e}")
            return None

    def execute_order(self, side):
        """Рыночная заявка (ORDERS_SEND)"""
        url = f"{BASE_URL}/orders/market"
        payload = {
            "account": ACCOUNT_ID,
            "symbol": SYMBOL,
            "side": side,
            "quantity": LOT_SIZE
        }
        try:
            res = self.session.post(url, json=payload, timeout=15)
            if res.status_code == 200:
                print(f"[{time.strftime('%H:%M:%S')}] ИСПОЛНЕНО: {side.upper()} лот: {LOT_SIZE}")
                self.last_side = side
                return True
            print(f"Ошибка ордера: {res.text}")
            return False
        except Exception as e:
            print(f"Ошибка связи при сделке: {e}")
            return False

    def close_opposite(self, side_to_open):
        """Логика CloseAll из MQL4: закрываем лонг перед шортом и наоборот"""
        # В BCS для закрытия позиции просто кидаем ордер в противоположную сторону
        # Если была покупка, а пришел сигнал SELL - мы просто продаем.
        if self.last_side and self.last_side != side_to_open:
            print(f"Закрытие противоположной позиции ({self.last_side})...")
            # Здесь можно добавить проверку реальных позиций через /portfolio/positions
            return True
        return True

    def run(self):
        print(f"--- Бот Sniper BCS (MQL4 Logic) запущен ---")
        if not self.auth(): return

        while True:
            df = self.get_candles()
            if df is not None:
                # Расчет Stochastic (аналог iStochastic)
                stoch = ta.stoch(df['high'], df['low'], df['close'], k=K_PERIOD, d=D_PERIOD, smooth_k=SLOWING)
                
                # Текущие значения (аналог индекса 1)
                k1, d1 = stoch.iloc[-1, 0], stoch.iloc[-1, 1]
                # Предыдущие значения (аналог индекса 2)
                k2, d2 = stoch.iloc[-2, 0], stoch.iloc[-2, 1]
                
                print(f"[{time.strftime('%H:%M:%S')}] K: {k1:.2f} D: {d1:.2f}")

                # 1. Сигнал SELL (Пересечение вниз в зоне > 80)
                if k1 > UP_LEVEL and d1 > UP_LEVEL:
                    if k1 < d1 and k2 >= d2:
                        if self.last_side != "sell":
                            self.close_opposite("sell")
                            self.execute_order("sell")

                # 2. Сигнал BUY (Пересечение вверх в зоне < 20)
                elif k1 < DOWN_LEVEL and d1 < DOWN_LEVEL:
                    if k1 > d1 and k2 <= d2:
                        if self.last_side != "buy":
                            self.close_opposite("buy")
                            self.execute_order("buy")

            time.sleep(CHECK_DELAY)

if __name__ == "__main__":
    BCSStochBot().run()
