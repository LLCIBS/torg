import requests
import time
import pandas as pd
import pandas_ta as ta
import urllib3
from datetime import datetime, timedelta, timezone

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

    def get_candles(self, retry=True):
        """Получение свечей через правильный эндпоинт (POST запрос)"""
        candles_url = "https://trade-api.bcs.ru/http/market-data/get-candles-chart"
        print(f"[{time.strftime('%H:%M:%S')}] Запрос свечей для символа: {SYMBOL}")
        print(f"[{time.strftime('%H:%M:%S')}] URL: {candles_url}")
        
        # Формируем временной диапазон (последние 24 часа)
        now = datetime.now(timezone.utc)
        date_from = (now - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")
        date_to = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        print(f"[{time.strftime('%H:%M:%S')}] Период: {date_from} - {date_to}")
        
        # POST запрос с параметрами в JSON теле
        # Пробуем разные варианты параметров (figi или symbol)
        payload_variants = [
            {
                "figi": SYMBOL,
                "interval": "5min",
                "from": date_from,
                "to": date_to
            },
            {
                "symbol": SYMBOL,
                "interval": "5min",
                "from": date_from,
                "to": date_to
            },
            {
                "figi": SYMBOL,
                "interval": "M5",
                "from": date_from,
                "to": date_to
            },
        ]
        
        for idx, payload in enumerate(payload_variants, 1):
            try:
                print(f"[{time.strftime('%H:%M:%S')}] Вариант {idx}/{len(payload_variants)}: {list(payload.keys())}")
                res = self.session.post(candles_url, json=payload, timeout=15)
                
                print(f"[{time.strftime('%H:%M:%S')}] Статус код: {res.status_code}")
                print(f"[{time.strftime('%H:%M:%S')}] Content-Type: {res.headers.get('content-type', 'не указан')}")
                
                # Проверяем, что это JSON, а не HTML
                if '<html' in res.text or '<!doctype' in res.text.lower():
                    print(f"[{time.strftime('%H:%M:%S')}] ⚠ Получен HTML вместо JSON (страница документации)")
                    print(f"[{time.strftime('%H:%M:%S')}] Это НЕ рабочий API-эндпоинт. Первые 200 символов:")
                    print(f"    {res.text[:200]}")
                    continue
                
                if res.status_code == 200:
                    try:
                        json_data = res.json()
                        print(f"[{time.strftime('%H:%M:%S')}] JSON получен, ключи: {list(json_data.keys()) if isinstance(json_data, dict) else 'список'}")
                        
                        # Пробуем разные варианты структуры ответа
                        data = json_data.get("candles") or json_data.get("data") or json_data.get("result") or []
                        if isinstance(json_data, list):
                            data = json_data
                        
                        if not data: 
                            print(f"[{time.strftime('%H:%M:%S')}] ⚠ Данные пусты")
                            continue
                        
                        print(f"[{time.strftime('%H:%M:%S')}] Получено {len(data)} свечей")
                        df = pd.DataFrame(data)
                        print(f"[{time.strftime('%H:%M:%S')}] Колонки DataFrame: {df.columns.tolist()}")
                        
                        # Переименовываем колонки если они в коротком формате
                        df.rename(columns={'h':'high', 'l':'low', 'c':'close', 'o':'open', 't':'time'}, inplace=True, errors='ignore')
                        
                        # Проверяем наличие необходимых колонок
                        required_cols = ['high', 'low', 'close']
                        missing_cols = [col for col in required_cols if col not in df.columns]
                        if missing_cols:
                            print(f"[{time.strftime('%H:%M:%S')}] ⚠ Отсутствуют колонки: {missing_cols}")
                            continue
                        
                        print(f"[{time.strftime('%H:%M:%S')}] ✓ Свечи успешно получены: {len(df)} шт.")
                        return df
                    except Exception as e:
                        print(f"[{time.strftime('%H:%M:%S')}] ✗ Ошибка парсинга JSON: {e}")
                        print(f"[{time.strftime('%H:%M:%S')}] Первые 500 символов ответа: {res.text[:500]}")
                        continue
                elif res.status_code == 401 and retry:
                    print(f"[{time.strftime('%H:%M:%S')}] Токен истек (401), обновление...")
                    if self.auth():
                        return self.get_candles(retry=False)
                    break
                elif res.status_code == 404:
                    print(f"[{time.strftime('%H:%M:%S')}] ✗ 404 - Эндпоинт не найден")
                    print(f"[{time.strftime('%H:%M:%S')}] Ответ: {res.text[:300]}")
                elif res.status_code == 405:
                    print(f"[{time.strftime('%H:%M:%S')}] ✗ 405 - Method Not Allowed (неправильный HTTP метод)")
                    print(f"[{time.strftime('%H:%M:%S')}] Ответ: {res.text[:300]}")
                else:
                    print(f"[{time.strftime('%H:%M:%S')}] ✗ Ошибка {res.status_code}")
                    print(f"[{time.strftime('%H:%M:%S')}] Ответ: {res.text[:500]}")
            except requests.exceptions.Timeout:
                print(f"[{time.strftime('%H:%M:%S')}] ✗ Таймаут запроса")
            except requests.exceptions.RequestException as e:
                print(f"[{time.strftime('%H:%M:%S')}] ✗ Ошибка запроса: {e}")
            except Exception as e:
                print(f"[{time.strftime('%H:%M:%S')}] ✗ Неожиданная ошибка: {e}")
                import traceback
                traceback.print_exc()
        
        print(f"[{time.strftime('%H:%M:%S')}] ✗ Все варианты запросов не сработали")
        return None

    def get_position(self):
        """Проверка текущей позиции по инструменту"""
        url = f"{BASE_URL}/portfolio/positions"
        params = {"account": ACCOUNT_ID}
        try:
            res = self.session.get(url, params=params, timeout=15)
            if res.status_code == 200:
                positions = res.json().get("positions", [])
                for pos in positions:
                    if pos.get("symbol") == SYMBOL:
                        return float(pos.get("quantity", 0))
                return 0.0
            elif res.status_code == 401:
                self.auth()
            return 0.0
        except Exception as e:
            print(f"Ошибка при получении позиций: {e}")
            return 0.0

    def execute_order(self, side, quantity=None):
        """Рыночная заявка (ORDERS_SEND)"""
        if quantity is None: quantity = LOT_SIZE
        url = f"{BASE_URL}/orders/market"
        payload = {
            "account": ACCOUNT_ID,
            "symbol": SYMBOL,
            "side": side,
            "quantity": int(quantity)
        }
        try:
            res = self.session.post(url, json=payload, timeout=15)
            if res.status_code == 200:
                print(f"[{time.strftime('%H:%M:%S')}] ИСПОЛНЕНО: {side.upper()} лот: {quantity}")
                return True
            print(f"Ошибка ордера: {res.status_code} {res.text}")
            return False
        except Exception as e:
            print(f"Ошибка связи при сделке: {e}")
            return False

    def close_and_open(self, side_to_open):
        """Закрытие текущей позиции и открытие новой (переворот)"""
        current_pos = self.get_position()
        
        # Если мы хотим BUY, а текущая позиция отрицательная (SELL)
        if side_to_open == "buy":
            if current_pos < 0:
                print(f"Закрытие шорта ({current_pos})...")
                self.execute_order("buy", abs(current_pos))
            if self.get_position() <= 0:
                self.execute_order("buy", LOT_SIZE)
                self.last_side = "buy"
                
        # Если мы хотим SELL, а текущая позиция положительная (BUY)
        elif side_to_open == "sell":
            if current_pos > 0:
                print(f"Закрытие лонга ({current_pos})...")
                self.execute_order("sell", current_pos)
            if self.get_position() >= 0:
                self.execute_order("sell", LOT_SIZE)
                self.last_side = "sell"

    def run(self):
        print(f"--- Бот Sniper BCS (MQL4 Logic) запущен ---")
        if not self.auth(): return

        # Определяем текущую позицию при старте
        pos = self.get_position()
        if pos > 0: self.last_side = "buy"
        elif pos < 0: self.last_side = "sell"
        print(f"[{time.strftime('%H:%M:%S')}] Начальная позиция: {pos} ({self.last_side})")

        while True:
            try:
                df = self.get_candles()
                if df is not None and len(df) > 10:
                    # Расчет Stochastic (аналог iStochastic)
                    stoch = ta.stoch(df['high'], df['low'], df['close'], k=K_PERIOD, d=D_PERIOD, smooth_k=SLOWING)
                    
                    if stoch is not None and len(stoch) >= 2:
                        # Текущие значения (индекс -1)
                        k1, d1 = stoch.iloc[-1, 0], stoch.iloc[-1, 1]
                        # Предыдущие значения (индекс -2)
                        k2, d2 = stoch.iloc[-2, 0], stoch.iloc[-2, 1]
                        
                        print(f"[{time.strftime('%H:%M:%S')}] K: {k1:.2f} D: {d1:.2f} (Pos: {self.last_side})")

                        # 1. Сигнал SELL (Пересечение вниз в зоне > 80)
                        if k1 > UP_LEVEL and d1 > UP_LEVEL:
                            if k1 < d1 and k2 >= d2:
                                if self.last_side != "sell":
                                    print(">>> СИГНАЛ SELL")
                                    self.close_and_open("sell")

                        # 2. Сигнал BUY (Пересечение вверх в зоне < 20)
                        elif k1 < DOWN_LEVEL and d1 < DOWN_LEVEL:
                            if k1 > d1 and k2 <= d2:
                                if self.last_side != "buy":
                                    print(">>> СИГНАЛ BUY")
                                    self.close_and_open("buy")
                else:
                    print(f"[{time.strftime('%H:%M:%S')}] Недостаточно данных для расчета.")

            except Exception as e:
                print(f"Ошибка в основном цикле: {e}")
            
            time.sleep(CHECK_DELAY)

if __name__ == "__main__":
    BCSStochBot().run()
