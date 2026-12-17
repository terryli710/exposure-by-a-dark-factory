FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 DATA_DIR=/data
# Two malloc arenas, not one per request thread: freed state goes back to the heap the
# next state reuses (reset memory, NOTES.md and DECISIONS.md D4.8).
ENV MALLOC_ARENA_MAX=2
RUN pip install --no-cache-dir numpy==2.1.3 python-sat==1.8.dev16
WORKDIR /srv
COPY app ./app
RUN mkdir -p /data && python -c "import app.server"
EXPOSE 8080
CMD ["python", "-m", "app.server"]
