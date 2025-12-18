import time
import random
import os
import requests
import logging
import math
from fastapi import FastAPI, BackgroundTasks
from pydantic import BaseModel
from typing import List, Optional

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Создаем приложение FastAPI
app = FastAPI(
    title="Async Processing Service",
    description="Асинхронный сервис для обработки заявок с расчетом pH",
    version="1.0.0"
)

# Читаем настройки из переменных окружения
# URL основного Go-сервиса
GO_BACKEND_URL = os.getenv("GO_BACKEND_URL", "http://localhost:8082/api/v1/mixed")

# Секретный ключ для авторизации (должен совпадать с Go-сервисом)
# По умолчанию используем ключ из Go-сервиса: "super-secret-key-8b"
SECRET_KEY = os.getenv("SECRET_KEY", "super-secret-key-8b")

# Описываем, какой JSON мы ждем на вход (структура данных)
class ElementData(BaseModel):
    ph: float
    volume: float

class ProcessRequest(BaseModel):
    mixed_id: int
    added_water: Optional[float] = 0.0
    elements: Optional[List[ElementData]] = None

# Эта функция выполняет "тяжелую" работу (расчет pH)
def heavy_task(mixed_id: int, added_water: float = 0.0, elements: List[ElementData] = None):
    """
    Выполняет асинхронную обработку заявки:
    1. Задержка 5-10 секунд (симуляция вычисления/моделирования)
    2. Расчет pH на основе элементов смеси
    3. Отправка результата обратно в Go-сервис
    """
    logger.info(f"--- НАЧАЛО обработки заявки {mixed_id} ---")
    
    # 1. Случайная задержка от 5 до 10 секунд (симуляция работы)
    delay = random.uniform(5.0, 10.0)
    logger.info(f"Ожидание {delay:.2f} секунд для заявки {mixed_id}...")
    time.sleep(delay)
    
    # 2. Рассчитываем pH на основе элементов смеси
    if elements and len(elements) > 0:
        # Формула расчета pH смеси:
        # Для каждого элемента: pH -> концентрация H+ = 10^(-pH)
        # Моли H+ = концентрация H+ * объем (в мл, но формула работает)
        # Суммируем все моли H+
        # Итоговая концентрация H+ = сумма моли H+ / общий объем
        # Итоговый pH = -log10(концентрация H+)
        
        total_protons = 0.0
        total_volume = added_water  # Начинаем с добавленной воды
        
        logger.info(f"Расчет pH для {len(elements)} элементов, добавленная вода: {added_water} мл")
        
        for elem in elements:
            volume_ml = elem.volume
            total_volume += volume_ml
            
            # Концентрация H+ из pH: [H+] = 10^(-pH)
            ph_value = float(elem.ph)
            h_concentration = math.pow(10, -ph_value)
            
            # Моли H+ = концентрация * объем (в литрах для точности, но можно использовать мл как единицы)
            # Для упрощения используем мл напрямую (пропорционально)
            moles_h = h_concentration * volume_ml
            total_protons += moles_h
            
            logger.info(f"  Элемент: pH={ph_value:.2f}, объем={volume_ml:.2f} мл, [H+]={h_concentration:.6e}, моли H+={moles_h:.6e}")
        
        # Итоговый pH
        if total_volume > 0:
            final_h_concentration = total_protons / total_volume
            if final_h_concentration > 0:
                ph_value = -math.log10(final_h_concentration)
            else:
                ph_value = 7.0  # Нейтральная среда, если нет протонов
            logger.info(f"Итоговый расчет: общий объем={total_volume:.2f} мл, итоговая [H+]={final_h_concentration:.6e}, pH={ph_value:.2f}")
        else:
            ph_value = 7.0
            logger.info(f"Итоговый расчет: общий объем=0, используем нейтральный pH=7.0")
        
        # Округляем до 2 знаков
        ph_value = round(ph_value, 2)
    else:
        # Если элементов нет, используем нейтральный pH
        logger.warning(f"Нет данных об элементах для заявки {mixed_id}, используем нейтральный pH")
        ph_value = 7.0
    
    # Определяем статус для логирования
    if 6.5 <= ph_value <= 8.5:
        status = "успешно (pH в норме)"
    else:
        status = "неуспешно (pH вне нормы)"
    
    logger.info(f"--- ЗАВЕРШЕНИЕ заявки {mixed_id}. Результат pH: {ph_value:.2f} ({status}) ---")

    # 3. Отправляем результат обратно в Go-сервис
    # Формируем URL для Go-эндпоинта: PUT /api/v1/mixed/:id/process-result
    url = f"{GO_BACKEND_URL}/{mixed_id}/process-result"
    
    # Заголовки и тело запроса
    headers = {
        "X-Secret-Key": SECRET_KEY,
        "Content-Type": "application/json"
    }
    body = {"result": ph_value}

    try:
        logger.info(f"Отправка результата в Go-сервис: {url}")
        # Делаем HTTP запрос к Go
        response = requests.put(url, json=body, headers=headers, timeout=10)
        
        if response.status_code == 200:
            logger.info(f"✓ Успешно отправили результат pH={ph_value} в Go для заявки {mixed_id}!")
        else:
            logger.error(
                f"✗ Ошибка при отправке в Go. Код: {response.status_code}, "
                f"Ответ: {response.text}"
            )
    except requests.exceptions.Timeout:
        logger.error(f"✗ Таймаут при соединении с Go сервисом для заявки {mixed_id}")
    except requests.exceptions.ConnectionError as e:
        logger.error(f"✗ Не удалось соединиться с Go сервисом: {e}")
    except Exception as e:
        logger.error(f"✗ Неожиданная ошибка при отправке результата: {e}")

# Это наш единственный эндпоинт, который вызывается из Go-сервиса
@app.post("/process")
async def start_process(req: ProcessRequest, background_tasks: BackgroundTasks):
    """
    Принимает запрос на обработку заявки и запускает асинхронную задачу.
    Возвращает ответ сразу, не дожидаясь завершения обработки.
    """
    logger.info(f"Получен запрос на обработку заявки {req.mixed_id}")
    if req.elements:
        logger.info(f"Получено {len(req.elements)} элементов для расчета")
    
    # BackgroundTasks - механизм FastAPI для асинхронной обработки
    # Вернет ответ пользователю СРАЗУ, а heavy_task запустит в фоне
    background_tasks.add_task(
        heavy_task, 
        req.mixed_id, 
        req.added_water or 0.0, 
        req.elements or []
    )
    
    return {
        "message": "Заявка принята в обработку",
        "id": req.mixed_id,
        "status": "processing"
    }

# Health check эндпоинт для проверки работоспособности сервиса
@app.get("/health")
async def health_check():
    """Проверка работоспособности сервиса"""
    return {
        "status": "ok",
        "service": "async-processing-service",
        "version": "1.0.0"
    }
