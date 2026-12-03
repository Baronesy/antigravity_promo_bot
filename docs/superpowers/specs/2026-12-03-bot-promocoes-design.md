# Design: Bot Monitor de Promoções (v1)

## 1. Objetivo e Porquê
Monitorar promoções automaticamente na nuvem via **GitHub Actions** (sem depender do PC local ligado), filtrando ofertas por regras personalizáveis — com presets prontos para **Hardware de PC Gamer**, mas estruturado para monitorar **qualquer categoria de produto** — enviando alertas limpos e sem repetição no **Telegram**, acompanhado de uma **interface gráfica desktop no Windows** para configurar, testar e sincronizar com o GitHub facilmente.

## 2. Metas, Fora de Escopo e Anti-Metas
- **Metas (v1):**
  - Execução agendada no GitHub Actions (`*/30 * * * *` em UTC) + disparo manual (`workflow_dispatch`) em repositório público.
  - Coleta híbrida leve (sem navegador headless): **KaBuM!** (API JSON oficial), **Promobit** (JSON embutido cobrindo Amazon, Pichau, Terabyte, ML, Magalu, Shopee etc.), **Pelando** (HTML SSR recentes e busca) + adaptadores genéricos **RSS/Atom**, **JSON**, **HTML (CSS)** e **Fixture local**.
  - Configuração 100% separada do código em `config/targets.yaml`.
  - Deduplicação persistente em `data/seen_offers.json` versionado no Git.
  - Notificações via **Telegram Bot API**, com abstração plugável (`BaseNotifier`) para facilitar outros canais (ex.: WhatsApp) no futuro.
  - Interface gráfica desktop em `CustomTkinter` (`app.py` + `abrir_gui.bat`) com execução em segundo plano e botões integrados de sincronização Git/GitHub (`git pull/push` com merge JSON seguro + `gh secret set`).
  - Isolamento total de falhas por fonte e por alerta; suíte completa de testes com `pytest`.
- **Fora de escopo (v1):**
  - Compra automatizada, checkout ou login em lojas.
  - Frequência em tempo real (< 5–10 min).
  - Scraping com navegador headless (`Playwright`/`Selenium`).
  - Entrega via WhatsApp (interface plugável pronta; implementação em v2).
  - Deduplicação cruzada entre plataformas diferentes.
- **Anti-metas:**
  - Nunca vazar `TELEGRAM_BOT_TOKEN` em código, commits, logs ou mensagens de erro HTTP.
  - Nunca fazer spam descontrolado na primeira execução ou por regra mal configurada.
  - Nunca deixar o erro de uma loja/fonte abortar a coleta das demais.

## 3. Abordagens Consideradas e Escolha
1. **App Desktop nativo (`CustomTkinter`) + estado no Git (`data/seen_offers.json`) — Escolhida:** abre com 1 clique no Windows, dependências leves, histórico durável que não expira e sincronização integrada na GUI.
2. *Dashboard Web local (`Streamlit`) + estado no Git — Descartada.*
3. *App Desktop + GitHub Actions Cache — Descartada.*
