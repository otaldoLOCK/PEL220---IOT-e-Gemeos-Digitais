-- Consultas do histórico da estufa (E8, decisão 0004). Banco: fei (= fiware-service).
-- O Cygnus grava TUDO EM TEXTO, uma linha por atributo e por notificação:
--   recvTimeTs (ms, texto) · recvTime · fiwareServicePath · entityId · entityType · attrName · attrType · attrValue · attrMd
-- Uma tabela por entidade: <servicepath>_<entityId>_<entityType>, com ":" e "/" trocados por "_".
-- Por isso toda consulta numérica precisa de CAST (o "custo de tudo em texto" da Aula 7).
-- Rodar:  docker exec -it estufa-mysql mysql -uroot -p fei      (senha: MYSQL_SENHA do .env)

-- 1. Série da temperatura da câmara (S1), última hora
SELECT STR_TO_DATE(LEFT(recvTime, 19), '%Y-%m-%d %H:%i:%s') AS instante,
       CAST(attrValue AS DECIMAL(6,2))                       AS temperatura_c
FROM `pel220_urn_ngsi-ld_ChamberSensor_001_ChamberSensor`
WHERE attrName = 'temperature'
  AND recvTime >= DATE_FORMAT(UTC_TIMESTAMP() - INTERVAL 1 HOUR, '%Y-%m-%d %H:%i:%s')
ORDER BY recvTimeTs;

-- 2. Temperatura e UR lado a lado (as duas linhas da mesma notificação têm o mesmo recvTimeTs)
SELECT STR_TO_DATE(LEFT(t.recvTime, 19), '%Y-%m-%d %H:%i:%s') AS instante,
       CAST(t.attrValue AS DECIMAL(6,2)) AS temperatura_c,
       CAST(u.attrValue AS DECIMAL(5,1)) AS ur_pct
FROM `pel220_urn_ngsi-ld_ChamberSensor_001_ChamberSensor` t
JOIN `pel220_urn_ngsi-ld_ChamberSensor_001_ChamberSensor` u
  ON u.recvTimeTs = t.recvTimeTs AND u.attrName = 'relativeHumidity'
WHERE t.attrName = 'temperature'
ORDER BY t.recvTimeTs DESC
LIMIT 20;

-- 3. Potência do aquecedor e alvo ativo no nó
SELECT STR_TO_DATE(LEFT(recvTime, 19), '%Y-%m-%d %H:%i:%s') AS instante, attrName,
       CAST(attrValue AS DECIMAL(6,1)) AS valor
FROM `pel220_urn_ngsi-ld_Heater_001_Heater`
WHERE attrName IN ('heaterPower', 'activeSetpoint')
ORDER BY recvTimeTs DESC
LIMIT 20;

-- 4. Mudanças de modo da estufa (o que o controlador decidiu), sem repetições
SELECT instante, modo FROM (
  SELECT STR_TO_DATE(LEFT(recvTime, 19), '%Y-%m-%d %H:%i:%s') AS instante, attrValue AS modo,
         LAG(attrValue) OVER (ORDER BY recvTimeTs) AS anterior
  FROM `pel220_urn_ngsi-ld_Enclosure_001_Enclosure`
  WHERE attrName = 'mode'
) m
WHERE anterior IS NULL OR modo <> anterior
ORDER BY instante;

-- 5. Intertravamentos do nó: quando e qual
SELECT STR_TO_DATE(LEFT(recvTime, 19), '%Y-%m-%d %H:%i:%s') AS instante, attrValue AS interlock
FROM `pel220_urn_ngsi-ld_Heater_001_Heater`
WHERE attrName = 'interlock' AND attrValue <> 'none'
ORDER BY recvTimeTs DESC
LIMIT 20;

-- 6. Idade do dado na chegada (X1 parcial): TimeInstant (IoT Agent) − dateObserved (nó), em ms
SELECT d.recvTime,
       TIMESTAMPDIFF(MICROSECOND,
         STR_TO_DATE(REPLACE(REPLACE(d.attrValue, 'T', ' '), 'Z', ''), '%Y-%m-%d %H:%i:%s.%f'),
         STR_TO_DATE(REPLACE(REPLACE(i.attrValue, 'T', ' '), 'Z', ''), '%Y-%m-%d %H:%i:%s.%f')) / 1000 AS atraso_ms
FROM `pel220_urn_ngsi-ld_ChamberSensor_001_ChamberSensor` d
JOIN `pel220_urn_ngsi-ld_ChamberSensor_001_ChamberSensor` i
  ON i.recvTimeTs = d.recvTimeTs AND i.attrName = 'TimeInstant'
WHERE d.attrName = 'dateObserved'
ORDER BY d.recvTimeTs DESC
LIMIT 20;

-- 7. Buracos no histórico (X3): intervalos entre notificações maiores que 3 períodos (15 s)
SELECT FROM_UNIXTIME(anterior / 1000) AS de, FROM_UNIXTIME(ts / 1000) AS ate, (ts - anterior) / 1000 AS buraco_s
FROM (
  SELECT CAST(recvTimeTs AS UNSIGNED) AS ts,
         LAG(CAST(recvTimeTs AS UNSIGNED)) OVER (ORDER BY CAST(recvTimeTs AS UNSIGNED)) AS anterior
  FROM `pel220_urn_ngsi-ld_ChamberSensor_001_ChamberSensor`
  WHERE attrName = 'temperature'
) s
WHERE ts - anterior > 15000
ORDER BY de DESC;

-- 8. Volume do histórico por tabela
SELECT table_name, table_rows, ROUND((data_length + index_length) / 1024 / 1024, 2) AS mb
FROM information_schema.tables WHERE table_schema = 'fei' ORDER BY table_rows DESC;
