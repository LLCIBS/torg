"""
Торговый бот на основе Stochastic с данными из MOEX ISS API
Использует MOEX для получения свечей и BCS для торговли
"""
import os
import logging
from logging import Filter
import requests
import time
import pandas as pd
import pandas_ta as ta
from datetime import datetime, timedelta, timezone


# =================================================================
# ЛОГИРОВАНИЕ
# =================================================================
LOG_DIR = "logs"
os.makedirs(LOG_DIR, exist_ok=True)


class _MaxLevelFilter(Filter):
    """
    Пропускает записи с уровнем <= заданного (для разнесения по файлам).
    """

    def __init__(self, max_level: int):
        super().__init__()
        self.max_level = max_level

    def filter(self, record: logging.LogRecord) -> bool:
        return record.levelno <= self.max_level


logger = logging.getLogger("bcs_moex_bot")
logger.setLevel(logging.INFO)
logger.propagate = False

if not logger.handlers:
    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(message)s", datefmt="%Y-%m-%d %H:%M:%S"
    )

    # Рабочие логи (info)
    info_handler = logging.FileHandler(os.path.join(LOG_DIR, "bot_info.log"), encoding="utf-8")
    info_handler.setLevel(logging.INFO)
    info_handler.addFilter(_MaxLevelFilter(logging.INFO))
    info_handler.setFormatter(formatter)

    # Предупреждения
    warn_handler = logging.FileHandler(os.path.join(LOG_DIR, "bot_warning.log"), encoding="utf-8")
    warn_handler.setLevel(logging.WARNING)
    warn_handler.addFilter(_MaxLevelFilter(logging.WARNING))
    warn_handler.setFormatter(formatter)

    # Ошибки
    error_handler = logging.FileHandler(os.path.join(LOG_DIR, "bot_error.log"), encoding="utf-8")
    error_handler.setLevel(logging.ERROR)
    error_handler.setFormatter(formatter)

    logger.addHandler(info_handler)
    logger.addHandler(warn_handler)
    logger.addHandler(error_handler)

# =================================================================
# НАСТРОЙКИ
# =================================================================
REFRESH_TOKEN = "eyJhbGciOiJIUzUxMiIsInR5cCIgOiAiSldUIiwia2lkIiA6ICJhYTk0ZWExNC1jNDdlLTRhNmQtYjZlYy1hMjQ3NmVjNTYwMTMifQ.eyJleHAiOjE3NzQ1MzI1NzUsImlhdCI6MTc2Njc1NjU3NSwianRpIjoiYjg5N2Q5YjQtNzBlYy00OWQ5LWI0ZTYtOGFiNWEzYWIzYTU3IiwiaXNzIjoiaHR0cHM6Ly9pbnQubXlicm9rZXIuZ2xvYmFsLmJjcy90cmFkZS1hcGkta2V5Y2xvYWsvcmVhbG1zL3RyYWRlYXBpIiwiYXVkIjoiaHR0cHM6Ly9pbnQubXlicm9rZXIuZ2xvYmFsLmJjcy90cmFkZS1hcGkta2V5Y2xvYWsvcmVhbG1zL3RyYWRlYXBpIiwic3ViIjoiZjo4YjcyMzhhNy1kMzc5LTQzZTItYTZkMS0yOTkzM2U3YmMzMjU6Njg0ZGQ1NjAtYmFmNC00NTRhLWE5ODMtYzRmZDA1Zjg1ZWE5IiwidHlwIjoiUmVmcmVzaCIsImF6cCI6InRyYWRlLWFwaS13cml0ZSIsInNpZCI6ImI2NjJlZjdjLWUyMGQtNGRhNS1hNWIzLTNjNWRkMWJkZGI5NCIsInNjb3BlIjoib3BlbmlkIHJvbGVzIGFjciB3ZWItb3JpZ2lucyBiYXNpYyJ9.JnLElqC2Xwp7TQRvo3hBSkBEJQaifg_oJbwd_dVRYCgmUs9yCqhAEVDbfDvfwTgXnQaDU8GsOVx29cv9kkc4qA"
ACCOUNT_ID    = "82PLx1f"

# Параметры инструмента (MOEX)
SECID         = "SBER"      # Тикер на MOEX (например: SBER, LKOH, GAZP)
BOARD         = "TQBR"      # Режим торгов (TQBR - акции, RFUD - фьючерсы)

K_PERIOD      = 15
D_PERIOD      = 5
SLOWING       = 5
UP_LEVEL      = 80
DOWN_LEVEL    = 20
LOT_SIZE      = 1
CHECK_DELAY   = 300  # 5 минут (MOEX ограничивает частоту запросов)

# BCS URLs
AUTH_URL = "https://be.broker.ru/trade-api-keycloak/realms/tradeapi/protocol/openid-connect/token"
BASE_URL = "https://api.bcs.ru/tradeapi/v1"

class BCSMoexBot:
    def __init__(self):
        self.access_token = None
        self.last_side = None
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0",
            "Accept": "application/json"
        })
    
    def auth(self):
        """Авторизация в BCS"""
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
                logger.info("Авторизация успешна")
                return True
            logger.error("Ошибка авторизации: %s", res.status_code)
            return False
        except Exception as e:
            logger.exception("Ошибка соединения при авторизации: %s", e)
            return False
    
    def get_candles_moex(self):
        """Получение свечей из MOEX ISS API (публичный бесплатный API)"""
        # MOEX ISS API: https://iss.moex.com/iss/engines/stock/markets/shares/boards/TQBR/securities/SBER/candles.json
        url = f"https://iss.moex.com/iss/engines/stock/markets/shares/boards/{BOARD}/securities/{SECID}/candles.json"
        
        # Параметры: интервал 5 минут, последние 100 свечей
        params = {
            "interval": 10,  # 10 = 5 минут (см. документацию MOEX)
            "from": (datetime.now() - timedelta(hours=24)).strftime("%Y-%m-%d"),
        }
        
        try:
            logger.info("Запрос свечей из MOEX для %s", SECID)
            res = requests.get(url, params=params, timeout=15)

            if res.status_code == 200:
                data = res.json()
                candles = data.get("candles", {}).get("data", [])

                if not candles:
                    logger.warning("Свечи не получены от MOEX")
                    return None

                # Преобразуем в DataFrame
                columns = data.get("candles", {}).get("columns", [])
                df = pd.DataFrame(candles, columns=columns)

                # Переименовываем колонки для pandas_ta
                df.rename(columns={'open': 'open', 'close': 'close', 'high': 'high', 'low': 'low'}, inplace=True)

                logger.info("Получено %d свечей из MOEX", len(df))
                return df
            else:
                logger.error("Ошибка MOEX API: %s, текст: %s", res.status_code, res.text[:200])
                return None
        except Exception as e:
            logger.exception("Ошибка получения данных MOEX: %s", e)
            return None
    
    def execute_order(self, side, quantity=LOT_SIZE):
        """Выполнение ордера в BCS"""
        url = f"{BASE_URL}/orders/market"
        payload = {
            "account": ACCOUNT_ID,
            "symbol": SECID,  # Используем тот же тикер
            "side": side,
            "quantity": int(quantity)
        }
        try:
            res = self.session.post(url, json=payload, timeout=15)
            if res.status_code == 200:
                logger.info("ИСПОЛНЕНО: %s x%s", side.upper(), quantity)
                self.last_side = side
                return True
            logger.error("Ошибка ордера: %s %s", res.status_code, res.text[:200])
            return False
        except Exception as e:
            logger.exception("Ошибка связи при выполнении ордера: %s", e)
            return False
    
    def run(self):
        logger.info("=" * 60)
        logger.info("Торговый бот Stochastic (MOEX + BCS)")
        logger.info("Инструмент: %s (%s)", SECID, BOARD)
        logger.info("Данные: MOEX ISS API (бесплатно)")
        logger.info("Торговля: BCS Trade API")
        logger.info("=" * 60)
        
        if not self.auth():
            logger.error("Не удалось авторизоваться. Завершение работы бота.")
            return
        
        while True:
            try:
                df = self.get_candles_moex()
                
                if df is not None and len(df) >= 20:
                    # Расчет Stochastic
                    stoch = ta.stoch(df['high'], df['low'], df['close'], 
                                    k=K_PERIOD, d=D_PERIOD, smooth_k=SLOWING)
                    
                    if stoch is not None and len(stoch) >= 2:
                        k1, d1 = stoch.iloc[-1, 0], stoch.iloc[-1, 1]
                        k2, d2 = stoch.iloc[-2, 0], stoch.iloc[-2, 1]

                        logger.info(
                            "Stoch K=%.2f D=%.2f | Позиция: %s",
                            k1,
                            d1,
                            self.last_side or "нет",
                        )

                        # Сигнал SELL
                        if k1 > UP_LEVEL and d1 > UP_LEVEL and k1 < d1 and k2 >= d2:
                            if self.last_side != "sell":
                                logger.warning(">>> СИГНАЛ SELL <<<")
                                self.execute_order("sell")
                        
                        # Сигнал BUY
                        elif k1 < DOWN_LEVEL and d1 < DOWN_LEVEL and k1 > d1 and k2 <= d2:
                            if self.last_side != "buy":
                                logger.warning(">>> СИГНАЛ BUY <<<")
                                self.execute_order("buy")
                else:
                    logger.warning("Недостаточно данных для расчета индикатора")
                
            except Exception as e:
                logger.exception("Ошибка в основном цикле: %s", e)

            logger.info("Ожидание %d сек...", CHECK_DELAY)
            time.sleep(CHECK_DELAY)

if __name__ == "__main__":
    BCSMoexBot().run()

