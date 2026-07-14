FROM apify/actor-python:3.12
RUN pip install --no-cache-dir apify yt-dlp httpx
COPY app ./app
COPY actor ./actor
CMD ["sh", "-c", "pip install -q -U yt-dlp && python -m actor.main"]
