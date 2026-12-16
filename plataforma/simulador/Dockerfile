# Simulador da estufa (E6): física + nó com o mesmo contrato MQTT do ESP32.
FROM python:3.12.14-slim
WORKDIR /app
RUN pip install --no-cache-dir paho-mqtt==2.1.0
COPY fisica.py dispositivos.py simulador.py pagina.html ./
HEALTHCHECK --interval=5s --timeout=3s --retries=10 CMD python -c "import urllib.request,json,sys; sys.exit(0 if json.load(urllib.request.urlopen('http://localhost:8080/health'))['provisionado'] else 1)"
CMD ["python", "-u", "simulador.py"]
