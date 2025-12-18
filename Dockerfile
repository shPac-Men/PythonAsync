# Используем легкий образ Linux с Python 3.9
FROM python:3.9-slim

# Делаем рабочую папку
WORKDIR /app

# Копируем файл с зависимостями и устанавливаем их
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Копируем код программы
COPY main.py .

# Команда запуска: uvicorn запускает наше приложение 'app' из файла 'main'
# host 0.0.0.0 нужен, чтобы сервис был виден извне контейнера
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]

