# Bot Monitor de Promoções (GitHub Actions + Python + Telegram)

Monitor de promoções leve e modular que roda automaticamente na nuvem via **GitHub Actions** (sem precisar manter o computador ligado), com foco inicial em **Hardware de PC Gamer** e estrutura genérica para monitorar **qualquer produto**.

## Principais Recursos

- **Coleta híbrida leve (sem navegador pesado):**
  - **KaBuM!** (API oficial de catálogo, busca e subcategorias de hardware: GPUs, CPUs, SSDs, RAM e Monitores).
  - **MeuPC.net** (comparador de hardware com mediana de 90 dias e ofertas de múltiplas lojas).
  - **Canais públicos de Hardware no Telegram (`t.me/s/`):** **Pichau Oficial**, **Terabyte Oficial**, **Placas de vídeo do Guiga**, **Quero Placa de Vídeo (Peperaio)**, **Peperaio Hardware**, **Bench Promos** e **Ofertas Adrenaline**.
  - **Lojas diretas de Hardware:** **Patoloco** e **FGTEC**.
  - **Promobit** e **Pelando** (recentes e buscas de GPU, Ryzen, SSD NVMe e Monitor Gamer).
  - Adaptadores genéricos para **RSS/Atom**, **JSON** (dot-path), **HTML** (seletores CSS) e **Fixture local**.
- **Regras em arquivo separado (`config/targets.yaml`):** presets prontos para GPUs RTX/RX, CPUs Ryzen/Intel, SSD NVMe, Memória RAM e Monitores Gamer, mais um modelo pronto para outros produtos (ex.: Air Fryer, Fones, Kindle).
- **Deduplicação persistente (`data/seen_offers.json`):** evita alertas repetidos, respeita janela de retenção (`retention_days`) e renotifica em quedas relevantes de preço (`price_drop_renotify_percent`).
- **Interface Gráfica Desktop (`CustomTkinter`):** abra com duplo clique em `abrir_gui.bat` (ou `python app.py`) para editar regras, testar fontes, simular execuções, gerenciar histórico, detectar o `chat_id` do Telegram e sincronizar regras/segredos com o GitHub.
- **Segurança:** `TELEGRAM_BOT_TOKEN` e `TELEGRAM_CHAT_ID` ficam apenas em `.env` local (ignorado pelo Git) ou nos **GitHub Secrets** e são automaticamente mascarados nos logs.

---

## Como Começar

### 1. Abrir a Interface Gráfica (Windows)
Dê duplo clique em **`abrir_gui.bat`** (ou rode `.venv\Scripts\python.exe app.py`).

### 2. Criar seu Bot no Telegram e Configurar Credenciais
1. No Telegram, converse com **`@BotFather`**, envie `/newbot`, siga as instruções e copie o **Token**.
2. Abra uma conversa com o **seu novo bot** e envie `/start`.
3. Na GUI, vá na aba **Configurações**:
   - Cole o token em `TELEGRAM_BOT_TOKEN`.
   - Clique em **Detectar Chat ID** (ele preenche seu `TELEGRAM_CHAT_ID` automaticamente).
   - Clique em **Salvar no .env** e depois em **Testar Envio Telegram**.

*(Alternativa por terminal: `.venv\Scripts\python.exe -m promo_bot setup`.)*

### 3. Monitorar no GitHub Actions (Nuvem 24/7)
1. Crie um repositório **público** no GitHub e faça push do projeto (ou use `gh repo create --public --source=. --push`).
2. Na aba **Configurações** da GUI, clique em **Enviar Segredos para o Actions** (ou cadastre manualmente em *Settings → Secrets and variables → Actions*: `TELEGRAM_BOT_TOKEN` e `TELEGRAM_CHAT_ID`).
3. O workflow `.github/workflows/monitor.yml` roda automaticamente a cada **30 minutos** e também pode ser disparado manualmente em *Actions → Monitor de Promocoes → Run workflow* (com opções `dry_run`, `send_test_alert` e `use_fixture`).
4. Sempre que editar regras na GUI, clique em **Publicar Regras no GitHub** para enviar o `config/targets.yaml` atualizado para a nuvem.

---

## Comandos Úteis (CLI e Testes)

```powershell
# Rodar toda a suíte de testes automatizados
.\.venv\Scripts\pytest.exe -v

# Simular ciclo usando massa de teste local (sem enviar no Telegram)
.\.venv\Scripts\python.exe -m promo_bot run --fixture fixtures/sample_offers.json --dry-run

# Simular ciclo ao vivo contra KaBuM!, Promobit e Pelando (sem enviar no Telegram)
.\.venv\Scripts\python.exe -m promo_bot run --dry-run

# Marcar ofertas atuais como vistas sem enviar alertas (útil na primeira execução)
.\.venv\Scripts\python.exe -m promo_bot run --seed-baseline
```
