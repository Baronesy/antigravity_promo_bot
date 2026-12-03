# SPEC: Bot Monitor de Promoções (GitHub Actions + Python)

## 1. Objetivo

Monitorar fontes de ofertas/preços em intervalos agendados via GitHub Actions (sem depender de máquina local ligada), filtrar itens conforme regras definidas e enviar alertas apenas para promoções novas/elegíveis, evitando notificações repetidas.

## 2. Escopo

### Dentro do escopo

- Coleta periódica em fontes configuradas (ex.: feeds RSS, endpoints JSON/APIs ou páginas HTML leves).
- Normalização de dados (título, preço atual, preço de referência/desconto quando disponível, URL canônica e identificador único).
- Regras de filtragem por palavras-chave, preço máximo e exclusão de termos indesejados.
- Controle de estado persistente para deduplicação entre execuções agendadas.
- Envio de alertas via canal configurado (ex.: Telegram Bot API ou Whatsapp).
- Registro de logs de execução e tratamento seguro de falhas por fonte (uma fonte falhar não derruba as demais).
- Interface Gráfica que roda o código e tem facil usabilidade pelo usuário

### Fora do escopo (v1)

- Compra automatizada ou interação com checkout/login.
- Monitoramento em tempo real de alta frequência (intervalos menores que 5–10 minutos).
- Navegador headless pesado (`Playwright`/`Selenium`) na v1, salvo se a fonte exigir renderização JS indispensável.

## 3. Entradas e Saídas

- **Entradas:**
  - Lista de alvos/regras de monitoramento (ex.: `config/targets.yaml` ou `config/targets.json`).
  - Segredos de ambiente (`TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` ou credenciais equivalentes).
  - Histórico de itens já alertados (ex.: `data/seen_offers.json` ou `data/seen_offers.sqlite`).
  - Prompts pedindo input do usuário caso necessário
- **Saídas:**
  - Mensagens formatadas enviadas ao canal de notificação com título, preço, regra atendida e link.
  - Estado atualizado de itens notificados (com timestamp e chave única).
  - Resumo no log do workflow (itens avaliados, novos alertas enviados, erros por fonte).

## 4. Regras de Negócio e Comportamento

- **Deduplicação:** um item com o mesmo `offer_id` (ou combinação estável de URL/ID + faixa de preço relevante) não deve gerar novo alerta se já foi notificado dentro da janela de retenção definida.
- **Isolamento de falhas:** timeouts, HTTP 429/5xx ou mudança temporária de estrutura em uma fonte devem ser capturados, logados e ignorados no restante do ciclo sem abortar o job inteiro.
- **Segurança de segredos:** tokens e IDs privados nunca devem aparecer hardcoded no código nem impressos em logs.
- **Agendamento:** execução periódica via `on.schedule` (cron em UTC) e gatilho manual via `workflow_dispatch` para testes.

## 5. Critérios de Aceite

- [ ] A configuração de alvos e regras de filtro está separada do código principal.
- [ ] Rodar o script localmente com dados simulados/fixture valida filtro, deduplicação e formatação de mensagem.
- [ ] Disparar o workflow manualmente (`workflow_dispatch`) no GitHub Actions executa sem erro de autenticação e envia ao menos um alerta de teste válido.
- [ ] Na segunda execução consecutiva com os mesmos itens, nenhum alerta duplicado é enviado.
- [ ] Quando uma fonte falha propositalmente (ex.: URL inválida), o workflow registra o aviso e conclui as demais fontes.
