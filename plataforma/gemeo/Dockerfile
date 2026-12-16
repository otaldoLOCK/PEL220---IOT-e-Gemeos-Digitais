# Gêmeo digital da estufa (E10): subscrição no Orion, modelo térmico, EnclosureTwin:001.
FROM python:3.12.14-slim
WORKDIR /app
COPY gemeo.py ./
HEALTHCHECK --interval=5s --timeout=3s --retries=10 CMD python -c "import urllib.request,json,sys; sys.exit(0 if json.load(urllib.request.urlopen('http://localhost:5002/health'))['ok'] else 1)"
CMD ["python", "-u", "gemeo.py"]
