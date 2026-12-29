# Auditoria: o que acontece quando o servidor do CriptEnv cai

**Data:** 2026-12-29 · **Base:** commit `b68e20e`, CLI 0.2.5
**Ambiente:** só local. API do repositório, Postgres 15 descartável, conta e segredos fictícios. Nada foi lido de produção.
**Desenho que sai daqui:** `docs/superpowers/specs/2026-12-29-server-outage-resilience-design.md`

## Resumo

1. App que já está rodando não para: os segredos são lidos uma vez, no start.
2. Todo start falha com o servidor fora. Não existe cache, retry nem modo offline.
3. **Com só o banco fora, a API responde `401` e a CLI diz que a chave foi revogada.** Diagnóstico errado, e um cache que só reagisse a "sem conexão" não funcionaria nesse caso.
4. **`/api/v1/health/ready` responde `200` com o banco fora** e devolve o texto cru da exceção. Um monitor apontado para ele nunca alertaria.
5. Não há backup automático nem registro de restauração testada no repositório.

## 1. Quando os segredos são buscados

Só no start. `criptenv run` busca, decifra em memória e troca o próprio processo pelo do app com `os.execvpe` (`apps/cli/src/criptenv/commands/run_diff.py`). Depois disso não sobra processo do CriptEnv no contêiner.

Cada start faz de três a quatro chamadas, nesta ordem (`context.py`, `remote_vault.py`):

1. `GET /projects`, só se `-p` recebeu um nome em vez do ID;
2. `GET /projects/{id}/environments`;
3. `GET .../vault/resolved` (blobs cifrados);
4. `GET /projects/{id}` (sal e verificador da senha do cofre).

| Com o servidor fora | Efeito |
|---|---|
| App rodando | Nada muda |
| Restart, deploy, reboot do host, `docker compose up` | Não sobe; com `restart: unless-stopped`, fica tentando |
| Contêiner de execução única (migração, backup agendado) que usa `criptenv run` | Falha a cada execução, mesmo com o app no ar |
| Rotação, `set`, `push`, dashboard | Indisponíveis |
| Apps na Vercel, Render ou Cloudflare já sincronizados | Continuam: o valor está no provedor |
| GitHub Action | Falha depois de 3 novas tentativas (1, 2 e 4 s), `packages/github-action/src/index.ts` |

## 2. O start com o servidor fora, medido

`criptenv run -e production -- <cmd>` com chave de API, CLI 0.2.5:

| Queda simulada | Tempo | Mensagem | Ajuda? |
|---|---|---|---|
| Conexão recusada | 0,4 s | `API error 0: Could not reach <url>: All connection attempts failed` | Sim |
| DNS não resolve | 0,6 s | `API error 0: Could not reach <url>: [Errno -2] ...` | Sim |
| Host mudo (SYN descartado) | 15,5 s | `API error 0: Timed out connecting...` | Sim, mas demora |
| Aceita a conexão e não responde | 30,6 s | igual à anterior | Demora, e "connecting" está errado |
| Túnel caído: `530` com HTML, como a borda da Cloudflare | 0,4 s | `API error 530: <!doctype html>...` (a página inteira) | Não |
| **API de pé, banco fora** | 0,4 s | `API error 401: The API key was rejected: it is invalid, expired or revoked` | **Não: aponta a causa errada** |
| Redis fora | 2,7 s | nenhuma; funciona (o rate limit cai para a memória) | Sim |

- Não há retry na CLI. Os limites são 15 s para conectar e 30 s para ler, por chamada (`api/client.py`, `REQUEST_TIMEOUT`).
- O caso do túnel é o mais provável quando a VPS cai: a API fica atrás do Cloudflare Tunnel, então quem responde é a borda, com um código HTTP. O `530` do teste foi simulado localmente.
- A causa do `401` é o `except Exception` de `get_current_auth_context` (`apps/api/app/middleware/auth.py`), que transforma qualquer falha em "Invalid API key".

## 3. Cache, estado local e modo offline

Não existe cache de segredos nem modo offline.

| Arquivo | Conteúdo | Permissão |
|---|---|---|
| `~/.criptenv/` | diretório | `0700` |
| `~/.criptenv/auth.key` | 32 bytes que cifram a sessão da CLI | `0600` |
| `~/.criptenv/vault.db` | sessão cifrada, projeto atual, sessões de CI | `0600` |

- `vault.db` ainda tem a tabela `secrets` do cofre local antigo, mas nenhum comando grava nela.
- `config.toml` está declarado em `config.py` e ninguém usa.
- Com `CRIPTENV_API_KEY`, a CLI usa SQLite em memória e não grava nada (`_open_db`, `context.py`). Conferido: o `HOME` ficou vazio em todos os testes.
- `doctor` diz que servidor inacessível "is OK for local-only usage", o que não vale mais: não há uso só local.

## 4. Tokens, chaves e sessões

| Credencial | Validade | Com o servidor fora |
|---|---|---|
| Chave de API `cek_` | Opcional, até 365 dias; revogável | Só o servidor valida |
| Token de CI `ci_` | Opcional; vira sessão de 1 h | Idem |
| Sessão da CLI | 30 dias, ou 20 sem uso | A CLI confere os 30 dias localmente; o resto é do servidor |

**Um token revogado funciona localmente em algum caso?** Hoje, não: sem servidor não há leitura. O cache muda isso, e o desenho trata o assunto.

Hoje são precisas duas coisas para ler: a credencial **e** a senha do cofre. Um cache cifrado só com a senha derrubaria essa regra.

## 5. Backup e restauração

- O repositório não tem job de backup. `deploy/vps/README.md` diz isso e traz só um `pg_dump | gzip` manual, em claro, no disco da própria VPS.
- `BACKUP_DIR` e `RETENTION_DAYS` estão no `.env.example`, e nada os lê. O README cita um `backup.log` que ninguém gera.
- O comando de restauração do README aplica o dump sobre o banco que estiver lá, sem criar um banco limpo.
- Restauração testada: nenhum registro. `docs/features/backlog.md` e `docs/project/current-state.md` listam como pendente. **Não verifiquei a VPS**: se existe backup feito por fora, não aparece aqui.

> **Atualização, no mesmo dia, ao configurar o backup novo:** existia. A VPS tinha um `backup.sh` próprio, fora do repositório, rodando todo dia pelo cron, com 14 dias de retenção. Ele conferia se o dump estava completo, mas gravava sem cifra e só no disco da própria VPS: perder a máquina era perder o backup. Foi trocado pelo do repositório, com cópia cifrada em outro provedor; os dumps antigos foram cifrados e os originais, apagados. A restauração foi provada com o backup real (`deploy/vps/drill-restore.sh`).

Para restaurar é preciso o banco **e** o `INTEGRATION_CONFIG_SECRET`, que cifra as credenciais das integrações, o webhook de alertas e os tokens OAuth (`app/crypto/`). Segredos dos projetos não dependem dele. `SECRET_KEY` é obrigatória na configuração, mas nenhum código da API a usa.

## 6. Outros achados que afetam o desenho

- **Ler também grava.** Validar a chave atualiza `last_used_at`, validar a sessão atualiza `last_accessed_at`, e `vault/resolved` registra auditoria. Uma réplica Postgres somente leitura com a API atual falharia em toda leitura.
- **`HOME=/tmp` em tmpfs** é comum nos entrypoints dos apps. Um cache no `HOME` sumiria a cada restart; precisa de volume próprio.
- **Contêiner roda semanas sem reiniciar.** Um cache gravado só no start teria semanas de idade no dia da queda.
