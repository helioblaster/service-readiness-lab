# Service Readiness Lab

Projeto de estudo desenvolvido com assistência de IA.

Base de estudo para estudar, reproduzir, modificar e explicar. Não é trabalho profissional, teste de empregador ou autoria independente do estudante. Todos os serviços, eventos e respostas são fictícios. Nada acessa a rede.

## Objetivo
Simular a disponibilidade de serviços de uma aplicação, com retry limitado e backoff exponencial, timeouts, isolamento do circuito por serviço, bloqueio quando aberto e uma tentativa half-open após cooldown. Uma resposta 2xx antes do timeout torna o check pronto; 4xx (exceto 429) não é repetido. Falhas repetidas abrem o circuito; consultas concorrentes ao mesmo serviço são registradas como busy sem sobrepor tentativas.

## Rodar
Requer Python 3.10+; nenhuma dependência externa.

```sh
python readiness.py fixtures/scenario.json
python -m unittest discover -s tests -v
```

O JSON de saída contém trilha por check, tentativas e latência virtual total (inclui backoff e limita latência de tentativas ao timeout). As métricas são contagens por serviço, não SLO de produção. O tempo é sintético; o programa não executa HTTP, não mede rede real nem implementa escalonamento paralelo.

## Arquitetura
- `readiness.py`: configuração validada, máquina de estados por serviço e CLI.
- `fixtures/scenario.json`: API falha, recupera e não afeta o DB.
- `tests/test_readiness.py`: fronteiras, isolamento, regressão e subprocesso CLI.

Uma lacuna de fixture não é prova de falha. Se a lista de respostas simuladas terminar antes do limite, o resultado é o da última tentativa disponível; se estiver vazia, marca `missing_probe`. Uma implementação real distinguiria dados ausentes de uma falha confirmada em cada tentativa. Não há chamadas externas, instrumentação OpenTelemetry nem persistência.

## Exercícios de estudo
1. Escreva testes para timeout de 99/100/101 ms e cooldown exato.
2. Separe deadline total do timeout de cada tentativa; impeça backoff que exceda o orçamento.
3. Registre erro por tentativa e calcule p50/p95 apenas de latências efetivamente conhecidas; separe erros e abstensões.
4. Simule várias instâncias com jitter determinístico e explique o risco de retry storm.
5. Adapte para um servidor HTTP local próprio e controlado; mantenha testes offline e compare as métricas. Documente diferenças.

Não adicione o projeto ao currículo como experiência profissional ou trabalho próprio antes de realmente praticar e compreender a implementação.
