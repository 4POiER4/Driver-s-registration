FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
COPY vendor/wheels /wheels
RUN pip install --no-cache-dir --no-index --find-links=/wheels -r requirements.txt
COPY app ./app
COPY scripts ./scripts
COPY ["Путевой лист электромобиль.xlsx", "./Путевой лист электромобиль.xlsx"]
COPY ["Путевой лист автомобиль.xlsx", "./Путевой лист автомобиль.xlsx"]
COPY ["Путевой лист автобус.xlsx", "./Путевой лист автобус.xlsx"]
EXPOSE 8151
CMD ["sh", "scripts/start.sh"]
