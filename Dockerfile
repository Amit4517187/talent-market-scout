FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt && useradd -m scout && chown scout /app
COPY *.py snapshot.json.gz ./
COPY static/ static/
USER scout
EXPOSE 3000
CMD ["python","-m","uvicorn","app:app","--host","0.0.0.0","--port","3000"]
