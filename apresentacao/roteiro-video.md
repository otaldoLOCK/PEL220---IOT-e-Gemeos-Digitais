# Roteiro do vídeo de demonstração (60–90 s)

O vídeo é o plano B da apresentação (Aula 9, slide 40) e vai com o link no README. Gravar com a plataforma já no ar
(`docker compose up -d --wait` antes), as abas abertas e as notificações desligadas. Exportar em `.mp4`.

**Antes de gravar**
- Na estufa simulada (http://localhost:8080), pôr a aceleração em **60×**, para o aquecimento caber no vídeo.
- Deixar abertas, nesta ordem: página da tarefa (5001), Grafana (3000), estufa simulada (8080), gêmeo (5002/status).
- Legenda fixa no canto, o vídeo inteiro: **"Nó e física simulados · plataforma FIWARE real · relógio a 60×"**.

| Tempo | Tela | O que mostrar | Legenda ou fala |
|---|---|---|---|
| 0–10 s | página da tarefa (5001) | escolher ABS, 50 °C, duração de 2 h; clicar em iniciar | "O usuário escolhe o material e inicia a tarefa." |
| 10–25 s | Grafana (3000) | faixa 1: modo AQUECENDO, a curva subindo, a idade do dado em 4–5 s | "O nó publica a cada 5 s; o Orion e o histórico atualizam sozinhos." |
| 25–40 s | Grafana | a curva entra na faixa e o modo vai para ESTÁVEL; confirmar a impressão (na página da tarefa, ou pelo Postman se ela não tiver esse botão) | "48 °C em ~24 min de processo; estável a menos de 1 °C." |
| 40–55 s | estufa simulada (8080) | abrir a porta; o intertravamento `door` aparece e o PTC vai a 0 % | "Porta aberta: o nó corta o aquecedor sozinho, em menos de 1 s." |
| 55–70 s | Grafana | a queda de ~1,4 °C e a volta à faixa; fechar a porta | "A câmara cai 1,4 °C e não sai da faixa." |
| 70–85 s | gêmeo (5002/status) | espelho, previsão a 10 min e tempo até o alvo | "O gêmeo compara o previsto com o medido." |

**Mostrar o carimbo de tempo** em pelo menos uma tela (a idade do dado no Grafana já serve).

Depois de gravar: subir o `.mp4` (Drive ou YouTube não listado), pôr o link no README, seção "Entrega", e no slide 7.
