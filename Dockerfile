FROM python:3.12-slim
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app app
# upgrade yt-dlp at every boot (daily self-restart keeps it fresh)
CMD ["sh", "-c", "pip install -q -U yt-dlp && uvicorn app.main:app --host 0.0.0.0 --port 8080"]
