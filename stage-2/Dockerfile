FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 DATA_DIR=/data
RUN pip install --no-cache-dir numpy==2.1.3
WORKDIR /srv
COPY app ./app
RUN mkdir -p /data && python -c "import app.server"
EXPOSE 8080
CMD ["python", "-m", "app.server"]
