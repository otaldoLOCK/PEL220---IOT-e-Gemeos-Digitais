# Controlador da estufa (E7): subscrição no Orion, máquina de estados da tarefa, comandos pelo Orion.
FROM python:3.12.14-slim
WORKDIR /app
COPY controlador.py pagina.html ./
HEALTHCHECK --interval=5s --timeout=3s --retries=10 CMD python -c "import urllib.request,json,sys; sys.exit(0 if json.load(urllib.request.urlopen('http://localhost:5001/health'))['ok'] else 1)"
CMD ["python", "-u", "controlador.py"]
