FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY inkling_server.py admin.py ./
ENV INKLING_DB=/data/licences.db
VOLUME /data
EXPOSE 8080
CMD ["uvicorn", "inkling_server:app", "--host", "0.0.0.0", "--port", "8080", "--no-access-log"]
