# Provisionador da estufa: roda uma vez, prepara o Orion e o IoT Agent e sai. Só a biblioteca padrão do Python.
FROM python:3.12.14-slim
WORKDIR /app
COPY provisionar.py dispositivos.json ./
CMD ["python", "-u", "provisionar.py"]
