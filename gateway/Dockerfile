FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY gateway.py .
COPY nameko.yml .

EXPOSE 8002

CMD ["uvicorn", "gateway:app", "--host", "0.0.0.0", "--port", "8002"]
