"""
Веб-интерфейс для мониторинга торгового бота в реальном времени
"""
import os
import logging
from logging import Filter
from flask import Flask, render_template, jsonify
from flask_socketio import SocketIO
import threading
import uuid
import time
import requests
import pandas as pd
import pandas_ta as ta
from datetime import datetime, timedelta, timezone
from collections import deque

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

logger = logging.getLogger("bcs_moex_bot_web")
logger.setLevel(logging.INFO)
logger.propagate = False

# Формат логов
formatter = logging.Formatter(
    '%(asctime)s | %(levelname)-8s | %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)

# Файл для INFO (рабочие логи)
info_handler = logging.FileHandler(
    os.path.join(LOG_DIR, "bot_info.log"),
    encoding='utf-8'
)
info_handler.setLevel(logging.INFO)
info_handler.addFilter(_MaxLevelFilter(logging.INFO))
info_handler.setFormatter(formatter)
logger.addHandler(info_handler)

# Файл для WARNING (предупреждения)
warning_handler = logging.FileHandler(
    os.path.join(LOG_DIR, "bot_warning.log"),
    encoding='utf-8'
)
warning_handler.setLevel(logging.WARNING)
warning_handler.addFilter(_MaxLevelFilter(logging.WARNING))
warning_handler.setFormatter(formatter)
logger.addHandler(warning_handler)

# Файл для ERROR (ошибки)
error_handler = logging.FileHandler(
    os.path.join(LOG_DIR, "bot_error.log"),
    encoding='utf-8'
)
error_handler.setLevel(logging.ERROR)
error_handler.setFormatter(formatter)
logger.addHandler(error_handler)

# =================================================================
# НАСТРОЙКИ
# =================================================================
REFRESH_TOKEN = "eyJhbGciOiJIUzUxMiIsInR5cCIgOiAiSldUIiwia2lkIiA6ICJhYTk0ZWExNC1jNDdlLTRhNmQtYjZlYy1hMjQ3NmVjNTYwMTMifQ.eyJleHAiOjE3NzQ1MzI1NzUsImlhdCI6MTc2Njc1NjU3NSwianRpIjoiYjg5N2Q5YjQtNzBlYy00OWQ5LWI0ZTYtOGFiNWEzYWIzYTU3IiwiaXNzIjoiaHR0cHM6Ly9pbnQubXlicm9rZXIuZ2xvYmFsLmJjcy90cmFkZS1hcGkta2V5Y2xvYWsvcmVhbG1zL3RyYWRlYXBpIiwiYXVkIjoiaHR0cHM6Ly9pbnQubXlicm9rZXIuZ2xvYmFsLmJjcy90cmFkZS1hcGkta2V5Y2xvYWsvcmVhbG1zL3RyYWRlYXBpIiwic3ViIjoiZjo4YjcyMzhhNy1kMzc5LTQzZTItYTZkMS0yOTkzM2U3YmMzMjU6Njg0ZGQ1NjAtYmFmNC00NTRhLWE5ODMtYzRmZDA1Zjg1ZWE5IiwidHlwIjoiUmVmcmVzaCIsImF6cCI6InRyYWRlLWFwaS13cml0ZSIsInNpZCI6ImI2NjJlZjdjLWUyMGQtNGRhNS1hNWIzLTNjNWRkMWJkZGI5NCIsInNjb3BlIjoib3BlbmlkIHJvbGVzIGFjciB3ZWItb3JpZ2lucyBiYXNpYyJ9.JnLElqC2Xwp7TQRvo3hBSkBEJQaifg_oJbwd_dVRYCgmUs9yCqhAEVDbfDvfwTgXnQaDU8GsOVx29cv9kkc4qA"
ACCOUNT_ID = "82PLx1f"
SECID = "SBER"
BOARD = "TQBR"

K_PERIOD = 15
D_PERIOD = 5
SLOWING = 5
UP_LEVEL = 80
DOWN_LEVEL = 20
LOT_SIZE = 1
CHECK_DELAY = 60  # 1 минута для веб-версии

AUTH_URL = "https://be.broker.ru/trade-api-keycloak/realms/tradeapi/protocol/openid-connect/token"
ORDERS_URL = "https://be.broker.ru/trade-api-bff-operations/api/v1/orders"
PORTFOLIO_URL = "https://be.broker.ru/trade-api-bff-portfolio/api/v1/portfolio"
CANDLES_URL = "https://be.broker.ru/trade-api-market-data-connector/api/v1/candles-chart"

# Flask приложение
app = Flask(__name__)
app.config['SECRET_KEY'] = 'secret!'
socketio = SocketIO(app, cors_allowed_origins="*", async_mode='threading', logger=False, engineio_logger=False)

# Глобальное состояние бота
class BotState:
    def __init__(self):
        self.access_token = None
        self.session = requests.Session()
        self.last_side = None
        self.candles_data = deque(maxlen=100)  # Последние 100 свечей
        self.stoch_data = deque(maxlen=100)
        self.trades_history = []
        self.current_k = 0
        self.current_d = 0
        self.balance = 0
        self.equity = 0
        self.position = 0
        self.pnl = 0
        self.status = "Инициализация..."
        self.last_update = None
        
bot_state = BotState()

def auth():
    """Авторизация в BCS"""
    payload = {
        "client_id": "trade-api-write",
        "refresh_token": REFRESH_TOKEN,
        "grant_type": "refresh_token"
    }
    try:
        logger.info("Попытка авторизации в BCS...")
        res = bot_state.session.post(AUTH_URL, data=payload, timeout=15)
        if res.status_code == 200:
            bot_state.access_token = res.json().get("access_token")
            bot_state.session.headers.update({
                "Authorization": f"Bearer {bot_state.access_token}",
                "User-Agent": "Mozilla/5.0",
                "Accept": "application/json"
            })
            bot_state.status = "✓ Авторизован"
            logger.info("Авторизация успешна")
            return True
        else:
            logger.error(f"Ошибка авторизации: статус {res.status_code}, ответ: {res.text[:200]}")
            bot_state.status = f"✗ Ошибка авторизации: {res.status_code}"
    except Exception as e:
        logger.exception(f"Ошибка соединения при авторизации: {e}")
        bot_state.status = f"✗ Ошибка авторизации: {e}"
    return False

def get_candles_bcs():
    """Получение свечей из BCS Trade API"""
    now = datetime.now(timezone.utc)
    # Запрашиваем данные за последние 24 часа
    start_date = (now - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")
    end_date = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    
    params = {
        "classCode": BOARD,
        "ticker": SECID,
        "startDate": start_date,
        "endDate": end_date,
        "timeFrame": "M5"  # 5 минут
    }
    
    try:
        logger.info(f"Запрос свечей из BCS для {SECID} ({BOARD})...")
        res = bot_state.session.get(CANDLES_URL, params=params, timeout=15)
        
        if res.status_code == 200:
            data = res.json()
            bars = data.get("bars", [])
            
            if bars:
                df = pd.DataFrame(bars)
                # Приводим колонки к стандартному виду для индикаторов
                df.rename(columns={'open': 'open', 'close': 'close', 'high': 'high', 'low': 'low', 'begin': 'begin'}, inplace=True)
                
                # Обрабатываем время
                if 'begin' in df.columns:
                    df['begin'] = pd.to_datetime(df['begin'], errors='coerce')
                
                logger.info(f"Получено {len(df)} свечей из BCS")
                return df
            else:
                logger.warning("Свечи не получены от BCS (пустой ответ)")
                bot_state.status = "⚠ Свечи не получены"
        else:
            logger.error(f"Ошибка BCS Market Data API: статус {res.status_code}, ответ: {res.text[:200]}")
            bot_state.status = f"✗ Ошибка BCS Data: {res.status_code}"
    except Exception as e:
        logger.exception(f"Ошибка получения данных из BCS: {e}")
        bot_state.status = f"✗ Ошибка данных: {e}"
    return None

def get_account_info():
    """Получение информации о счете"""
    try:
        res = bot_state.session.get(PORTFOLIO_URL, timeout=15)
        if res.status_code == 200:
            data = res.json()  # Возвращает список позиций
            
            # Находим позицию по инструменту и обновляем баланс/PnL
            found = False
            for pos in data:
                # В БКС портфеле ticker и account - основные поля
                if pos.get("ticker") == SECID and pos.get("account") == ACCOUNT_ID:
                    bot_state.position = float(pos.get("quantity", 0))
                    bot_state.pnl = float(pos.get("unrealizedPL", 0))
                    bot_state.equity = float(pos.get("currentValueRub", 0))
                    found = True
                    break
            
            # Если не нашли конкретный инструмент, просто логируем успех обновления
            logger.info(f"Портфель обновлен ({len(data)} позиций). Найдено для {SECID}: {'Да' if found else 'Нет'}")
        elif res.status_code == 404:
            if not hasattr(get_account_info, '_404_logged'):
                logger.info(f"Endpoint {PORTFOLIO_URL} недоступен (404)")
                get_account_info._404_logged = True
        else:
            logger.warning(f"Ошибка получения портфеля: статус {res.status_code}, ответ: {res.text[:200]}")
    except Exception as e:
        logger.exception(f"Ошибка при получении информации о счете: {e}")

def execute_order(side):
    """Выполнение ордера"""
    # Преобразуем сторону в формат API: 1 - Buy, 2 - Sell
    api_side = "1" if side.lower() == "buy" else "2"
    
    payload = {
        "clientOrderId": str(uuid.uuid4()),
        "side": api_side,
        "orderType": "1", # 1 - Рыночная заявка
        "orderQuantity": int(LOT_SIZE),
        "ticker": SECID,
        "classCode": BOARD
    }
    
    try:
        logger.warning(f">>> ОТПРАВКА ОРДЕРА {side.upper()} <<< Payload: {payload}")
        res = bot_state.session.post(ORDERS_URL, json=payload, timeout=15)
        
        if res.status_code == 200:
            bot_state.last_side = side
            trade = {
                "time": datetime.now().strftime("%H:%M:%S"),
                "side": side,
                "symbol": SECID,
                "quantity": LOT_SIZE,
                "k": bot_state.current_k,
                "d": bot_state.current_d
            }
            bot_state.trades_history.append(trade)
            logger.info(f"УСПЕШНО ВЫСТАВЛЕН: {side.upper()} x{LOT_SIZE} для {SECID}")
            socketio.emit('trade', trade)
            return True
        else:
            logger.error(f"Ошибка ордера: статус {res.status_code}, ответ: {res.text[:200]}")
            bot_state.status = f"✗ Ошибка ордера: {res.status_code}"
    except Exception as e:
        logger.exception(f"Ошибка связи при выполнении ордера: {e}")
        bot_state.status = f"✗ Ошибка ордера: {e}"
    return False

def bot_loop():
    """Основной цикл бота"""
    logger.info("="*60)
    logger.info("Запуск торгового бота с веб-интерфейсом...")
    logger.info(f"Инструмент: {SECID} ({BOARD})")
    logger.info(f"Данные: BCS Trade API (Market Data)")
    logger.info(f"Торговля: BCS Trade API")
    logger.info("="*60)
    
    if not auth():
        logger.error("Не удалось авторизоваться. Выход из цикла бота.")
        bot_state.status = "✗ Не удалось авторизоваться"
        return
    
    logger.info("Бот запущен, начало основного цикла")
    
    while True:
        try:
            df = get_candles_bcs()
            
            if df is not None and len(df) >= 20:
                # Расчет Stochastic
                stoch = ta.stoch(df['high'], df['low'], df['close'], 
                                k=K_PERIOD, d=D_PERIOD, smooth_k=SLOWING)
                
                if stoch is not None and len(stoch) >= 2:
                    k1, d1 = stoch.iloc[-1, 0], stoch.iloc[-1, 1]
                    k2, d2 = stoch.iloc[-2, 0], stoch.iloc[-2, 1]
                    
                    bot_state.current_k = k1
                    bot_state.current_d = d1
                    bot_state.last_update = datetime.now()
                    
                    # Обновляем данные свечей (последние 50)
                    start_idx = max(0, len(df) - 50)
                    candles_list = []
                    time_labels = []
                    for i in range(start_idx, len(df)):
                        # Получаем время свечи
                        candle_time_raw = df.iloc[i].get('begin', None)
                        
                        if candle_time_raw is not None:
                            try:
                                # Если это pandas Timestamp или datetime
                                if hasattr(candle_time_raw, 'strftime'):
                                    candle_time = candle_time_raw.strftime('%H:%M:%S')
                                # Если это строка
                                elif isinstance(candle_time_raw, str):
                                    # Пытаемся распарсить
                                    dt_obj = pd.to_datetime(candle_time_raw, errors='coerce')
                                    if pd.notna(dt_obj):
                                        candle_time = dt_obj.strftime('%H:%M:%S')
                                    else:
                                        candle_time = candle_time_raw
                                # Если это число (timestamp)
                                elif isinstance(candle_time_raw, (int, float)):
                                    dt_obj = pd.to_datetime(candle_time_raw, unit='s', errors='coerce')
                                    if pd.notna(dt_obj):
                                        candle_time = dt_obj.strftime('%H:%M:%S')
                                    else:
                                        candle_time = str(i)
                                else:
                                    candle_time = str(candle_time_raw)
                            except Exception as e:
                                # Если ошибка парсинга - используем индекс
                                candle_time = f"{i}"
                        else:
                            # Если нет времени - используем индекс
                            candle_time = f"{i}"
                        
                        time_labels.append(candle_time)
                        
                        candles_list.append({
                            'time': candle_time,
                            'open': float(df.iloc[i]['open']),
                            'high': float(df.iloc[i]['high']),
                            'low': float(df.iloc[i]['low']),
                            'close': float(df.iloc[i]['close']),
                        })
                    
                    # Обновляем данные стохастика (используем те же временные метки)
                    stoch_list = []
                    stoch_start_idx = max(0, len(stoch) - 50)
                    # Стохастик начинается позже из-за периода расчета K_PERIOD
                    # Первый элемент стохастика соответствует свече с индексом K_PERIOD
                    stoch_offset_in_df = K_PERIOD - 1  # Индекс первой свечи с стохастиком
                    
                    for stoch_idx in range(stoch_start_idx, len(stoch)):
                        # Вычисляем соответствующий индекс свечи
                        candle_idx_in_df = stoch_idx + stoch_offset_in_df
                        # Находим позицию в нашем списке (после start_idx)
                        pos_in_list = candle_idx_in_df - start_idx
                        
                        if 0 <= pos_in_list < len(time_labels):
                            candle_time = time_labels[pos_in_list]
                        elif len(time_labels) > 0:
                            # Если индекс выходит за границы - берем последнее время
                            candle_time = time_labels[-1]
                        else:
                            candle_time = f"{stoch_idx}"
                        
                        stoch_list.append({
                            'time': candle_time,
                            'k': float(stoch.iloc[stoch_idx, 0]),
                            'd': float(stoch.iloc[stoch_idx, 1])
                        })
                    
                    # Расчет расстояния до сигнала
                    distance_to_sell = max(0, UP_LEVEL - k1) if k1 < UP_LEVEL else 0
                    distance_to_buy = max(0, k1 - DOWN_LEVEL) if k1 > DOWN_LEVEL else 0
                    
                    # Определяем статус
                    if k1 > UP_LEVEL and d1 > UP_LEVEL:
                        bot_state.status = f"⚠ Зона перекупленности (ожидание пересечения)"
                    elif k1 < DOWN_LEVEL and d1 < DOWN_LEVEL:
                        bot_state.status = f"⚠ Зона перепроданности (ожидание пересечения)"
                    else:
                        bot_state.status = f"✓ Работает (нейтральная зона)"
                    
                    # Отправляем данные в веб-интерфейс
                    update_data = {
                        'candles': candles_list,
                        'stoch': stoch_list,
                        'k': k1,
                        'd': d1,
                        'position': bot_state.last_side or 'нет',
                        'status': bot_state.status,
                        'distance_sell': distance_to_sell,
                        'distance_buy': distance_to_buy,
                        'balance': bot_state.balance,
                        'equity': bot_state.equity,
                        'pnl': bot_state.pnl,
                        'timestamp': datetime.now().isoformat(),  # Для принудительного обновления
                        'last_price': float(candles_list[-1]['close']) if candles_list else 0,
                        'last_time': candles_list[-1]['time'] if candles_list else ''
                    }
                    socketio.emit('update', update_data)
                    logger.info(f"Отправлено в веб: K={k1:.2f} D={d1:.2f} | {len(candles_list)} свечей (последняя цена: {update_data['last_price']:.2f}) | {len(stoch_list)} точек Stoch | Позиция: {bot_state.last_side or 'нет'}")
                    
                    # Получаем информацию о счете
                    get_account_info()
                    
                    # Торговая логика
                    if k1 > UP_LEVEL and d1 > UP_LEVEL and k1 < d1 and k2 >= d2:
                        if bot_state.last_side != "sell":
                            logger.warning(f"Условие SELL выполнено: K={k1:.2f} D={d1:.2f} (K2={k2:.2f} D2={d2:.2f})")
                            execute_order("sell")
                    elif k1 < DOWN_LEVEL and d1 < DOWN_LEVEL and k1 > d1 and k2 <= d2:
                        if bot_state.last_side != "buy":
                            logger.warning(f"Условие BUY выполнено: K={k1:.2f} D={d1:.2f} (K2={k2:.2f} D2={d2:.2f})")
                            execute_order("buy")
            else:
                logger.warning(f"Недостаточно данных: df is None или len(df)={len(df) if df is not None else 0} < 20")
                bot_state.status = "⚠ Недостаточно данных"
                
        except Exception as e:
            logger.exception(f"Ошибка в основном цикле бота: {e}")
            bot_state.status = f"✗ Ошибка: {e}"
        
        logger.info(f"Ожидание {CHECK_DELAY} сек до следующей итерации...")
        time.sleep(CHECK_DELAY)

# Веб-маршруты
@app.route('/')
def index():
    return render_template('dashboard.html')

@app.route('/api/status')
def get_status():
    return jsonify({
        'status': bot_state.status,
        'k': bot_state.current_k,
        'd': bot_state.current_d,
        'position': bot_state.last_side or 'нет',
        'balance': bot_state.balance,
        'equity': bot_state.equity,
        'pnl': bot_state.pnl,
        'last_update': bot_state.last_update.strftime("%H:%M:%S") if bot_state.last_update else "—"
    })

@app.route('/api/trades')
def get_trades():
    return jsonify(bot_state.trades_history)

@socketio.on('connect')
def handle_connect():
    logger.info('Клиент подключился к веб-интерфейсу')
    # Отправляем текущее состояние при подключении (по умолчанию broadcast всем)
    socketio.emit('status', {'status': bot_state.status})

if __name__ == '__main__':
    # Запускаем бот в отдельном потоке
    bot_thread = threading.Thread(target=bot_loop, daemon=True)
    bot_thread.start()
    
    # Запускаем веб-сервер
    try:
        print("="*60)
        print("  Веб-интерфейс торгового бота запущен")
        print("  Откройте в браузере: http://localhost:5000")
        print("="*60)
        socketio.run(app, host='0.0.0.0', port=5000, debug=False)
    except Exception as e:
        logger.exception(f"Критическая ошибка при запуске веб-сервера: {e}")
        raise

