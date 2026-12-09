FROM python:3.12-slim
WORKDIR /app
COPY backend /app/backend
COPY widget /app/widget
RUN pip install --no-cache-dir -r backend/requirements.txt
WORKDIR /app/backend
ENV PHC_STATE_DIR=/data
VOLUME /data
EXPOSE 8000
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
