# CriptEnv — PostgreSQL na VPS (Docker)

Stack otimizada para rodar PostgreSQL 15 em uma VPS com Docker.

## Specs recomendadas

- **RAM**: 8GB+ (otimizado para usar até 3GB para o Postgres)
- **CPU**: 2+ vCPUs
- **Storage**: 20GB+ livres (NVMe/SSD recomendado)
- **OS**: Ubuntu 22.04+ / Debian 12+

## Arquivos

| Arquivo | Descrição |
|---------|-----------|
| `docker-compose.yml` | Stack completa da API, scheduler, Redis, PostgreSQL, Cloudflare Tunnel e Watchtower |
| `postgres-config/postgresql.conf` | Configurações otimizadas para 8GB RAM |
| `backup.sh`, `restore.sh` | Backup cifrado e restauração numa máquina nova |
| `test-restore.sh` | Ensaio completo com dados fictícios, só para a sua máquina |
| `drill-restore.sh` | Ensaio com um backup real, só para a sua máquina |
| `reset-postgres-new-db.sh` | Reset operacional para recriar um banco PostgreSQL vazio quando não houver dados a preservar |

## Instalação Rápida

### 1. Copie os arquivos para a VPS

```bash
# Na sua máquina local, dentro do projeto
rsync -avz deploy/vps/ usuario@sua-vps:/tmp/criptenv-vps/
```

### 2. Configure o Compose na VPS

```bash
ssh usuario@sua-vps
cd /tmp/criptenv-vps
cp .env.example .env
# Edite .env antes de iniciar: senha do Postgres, secrets, R2 e TUNNEL_TOKEN.
docker compose up -d
docker compose ps
```

**Plano dos usuários.** `DEFAULT_PLAN` define o plano de quem não tem um plano próprio. O padrão é `free`: 3 projetos por dono, 3 ambientes, 3 membros e 1 conexão com hospedagem por projeto, 7 dias de auditoria visível, 120 itens e 10 pastas no cofre pessoal. Os outros valores são `pro` (5 ambientes e 10 membros por projeto, 30 dias de auditoria), `max` (7 ambientes, 25 membros, 90 dias, envio automático para a hospedagem) e `unlimited`; a tabela completa está em `apps/api/app/plans.py`. Em uma instalação própria, use `DEFAULT_PLAN=unlimited` para tirar os limites. Quem fica acima de um limite não perde nada: só não cria mais. A troca vale também para usuários antigos. Um valor desconhecido impede a API de subir.

**Deploy depois do envio.** Nos planos `max` e `unlimited`, uma conexão com hospedagem pode pedir um novo deploy depois de cada envio de variáveis. Quem dispara esse deploy é o serviço `scheduler` (job `deploy_due`, a cada 30 segundos). Com o `scheduler` parado, o envio funciona, mas o deploy fica agendado e não sai.

O repositório não contém instalador automático de Docker nem gerador de senha. O backup vem pronto, mas precisa ser configurado e agendado: veja [Backup](#backup).

### 3. Verifique a API

Como API e PostgreSQL rodam no mesmo Compose, use o nome do serviço `postgres` no `deploy/vps/.env`:

```env
DATABASE_URL=postgresql+asyncpg://criptenv:SENHA_GERADA@postgres:5432/criptenv
```

```bash
curl -fsS http://127.0.0.1:8000/health
curl -fsS http://127.0.0.1:8000/health/ready
```

---

## Resetar banco novo

Use este fluxo apenas quando o banco local da VPS pode ser apagado. O script valida que `DATABASE_URL`, `DB_USER`, `DB_PASSWORD` e `DB_NAME` estão consistentes antes de remover o volume do PostgreSQL.

No `deploy/vps/.env`, use uma senha alfanumérica sem caracteres especiais:

```env
DATABASE_URL=postgresql+asyncpg://criptenv:SENHA_NOVA_AQUI@postgres:5432/criptenv
DB_USER=criptenv
DB_PASSWORD=SENHA_NOVA_AQUI
DB_NAME=criptenv
```

Depois rode na VPS:

```bash
cd ~/projects/criptenv/deploy/vps
./reset-postgres-new-db.sh --yes
```

O script para a stack, remove somente o volume PostgreSQL do projeto Compose atual (por exemplo, `vps_postgres_data`), recria o Postgres, testa login real com `psql`, cria o schema inicial a partir dos modelos atuais, marca Alembic como aplicado para esse banco vazio, sobe API/scheduler/serviços auxiliares e valida `/health`.

Não é necessário instalar Python ou Alembic diretamente na VPS. O bootstrap e o `alembic stamp head` rodam dentro da imagem Docker da API via `docker compose run`.

---

## Migrar avatares para Cloudflare R2

Use R2 para remover a dependência do Supabase Storage. O backend faz upload server-side usando a API S3-compatible do R2; o frontend continua chamando `/api/auth/me/avatar`.

### 1. Criar bucket

No Cloudflare Dashboard:

1. Acesse **Storage & databases > R2 > Overview**.
2. Clique em **Create bucket**.
3. Nome sugerido: `criptenv-avatars`.
4. Use **Standard storage** para permanecer no free tier.

### 2. Criar credenciais

No Cloudflare Dashboard:

1. Acesse **Storage & databases > R2 > Overview**.
2. Em **API Tokens**, clique em **Manage**.
3. Crie um token com permissão **Object Read & Write**.
4. Restrinja para o bucket `criptenv-avatars`.
5. Copie o **Access Key ID**, **Secret Access Key** e o endpoint/account id. A secret key não aparece de novo.

### 3. Expor URL pública dos avatares

Preferencialmente conecte um domínio do próprio Cloudflare ao bucket:

1. Abra o bucket `criptenv-avatars`.
2. Vá em **Settings > Public access**.
3. Conecte um custom domain, por exemplo `avatars.77mdevseven.tech`.
4. Use esse domínio como `R2_PUBLIC_URL`.

### 4. Atualizar `.env` da VPS

```env
AVATAR_STORAGE_BACKEND=r2
R2_ACCOUNT_ID=seu-account-id
R2_ACCESS_KEY_ID=sua-access-key-id
R2_SECRET_ACCESS_KEY=sua-secret-access-key
R2_BUCKET=criptenv-avatars
R2_PUBLIC_URL=https://avatars.77mdevseven.tech
```

Remova ou ignore as variáveis `SUPABASE_*` quando `AVATAR_STORAGE_BACKEND=r2`.

### 5. Reiniciar e testar

```bash
cd ~/projects/criptenv/deploy/vps
docker compose up -d api scheduler
docker compose logs --tail=80 api
curl -fsS http://127.0.0.1:8000/health
```

Depois, teste em `/account` fazendo upload de um avatar PNG/JPG. A URL salva no usuário deve começar com `R2_PUBLIC_URL`.

---

## Migração do Supabase

Este passo migra **todos os dados** do seu banco no Supabase para o PostgreSQL local na VPS.

> ⚠️ **ATENÇÃO**: Se você está migrando o banco de **PRODUÇÃO**:
> 1. Faça em horário de baixo tráfego
> 2. Considere parar o backend temporariamente para evitar writes durante o dump
> 3. O processo pode levar minutos dependendo do tamanho do banco

### Opção A: Fazer dump direto na VPS

```bash
ssh usuario@sua-vps
cd ~/projects/criptenv/deploy/vps  # ou onde está o projeto
pg_dump "postgresql://postgres.xxx:SENHA@host.pooler.supabase.com:6543/postgres?pgbouncer=true" \
  --clean --if-exists --create \
  > /tmp/criptenv_supabase_dump.sql
```

Restaure o dump no container com `psql` ou `pg_restore`, após validar o destino e manter um backup do banco local.

### Opção B: Fazer dump na máquina local e transferir

```bash
# NA SUA MÁQUINA LOCAL
pg_dump "postgresql://postgres.xxx:SENHA@host.pooler.supabase.com:6543/postgres?pgbouncer=true" \
  --clean --if-exists --create \
  > criptenv_dump.sql

# Transferir para a VPS
scp criptenv_dump.sql usuario@sua-vps:/tmp/criptenv_supabase_dump.sql
```

Na VPS, depois de transferir o arquivo:
```bash
cat /tmp/criptenv_supabase_dump.sql | docker exec -i criptenv-postgres psql -U criptenv -d criptenv
```

### 4. Rode as migrations do Alembic (se necessário)

```bash
cd /caminho/do/backend
source .venv/bin/activate
alembic upgrade head
```

---

## Backup

`backup.sh` gera dois arquivos cifrados com uma chave **pública** (`age`). O texto claro não passa pelo disco em nenhum momento.

| Arquivo | Conteúdo |
|---|---|
| `criptenv-<data>.dump.age` | O banco inteiro (`pg_dump`) |
| `criptenv-<data>.config.age` | `.env`, `docker-compose.yml` e `postgres-config/` |

### O que o backup contém

- **Contas:** e-mail, nome, hash da senha, segredo do 2FA, sessões e tokens em hash.
- **Projetos:** nomes, ambientes, **nomes** das variáveis, membros, auditoria, configuração pública do cofre.
- **Segredos dos projetos e cofre pessoal:** só o texto cifrado no dispositivo.
- **Integrações, webhook de alertas e OAuth:** cifrados com o `INTEGRATION_CONFIG_SECRET`.
- **O `.env` da VPS**, com esse `INTEGRATION_CONFIG_SECRET`, o token do túnel e as chaves de Mercado Pago, Resend e R2. Quem abre o backup com a chave privada tem tudo isso: guarde-a como a senha mais importante do sistema.

### O que ele não contém

- **Valores dos segredos e senhas de cofre.** Se você perder a senha do cofre de um projeto, o backup não ajuda.
- **Imagens de avatar** (ficam no R2).
- **O estado do Redis:** só contadores de limite de requisições.
- **As imagens Docker:** a restauração baixa a versão atual e aplica as migrações que faltarem.

### Configurar

1. **Na sua máquina, não na VPS:** `age-keygen -o criptenv-backup.key`. Guarde a chave em dois lugares; sem ela, nenhum backup abre.
   - **Nunca só no cofre do próprio CriptEnv.** Se o servidor morrer, ela morre junto com o que deveria recuperar. O mesmo vale para o acesso à conta onde o backup fica.
   - **No gerenciador de senhas, basta a linha `AGE-SECRET-KEY-1...`.** Num campo de uma linha só, o arquivo inteiro perde as quebras e deixa de funcionar; um espaço sobrando também.
   - **Prove a cópia:** `age-keygen -y`, cole o que está no gerenciador e termine com Enter e `Ctrl+D`. Tem que sair a sua chave pública, `age1...`. A chave colada aparece na tela: limpe o terminal depois.
2. **Na VPS:** `apt install age rclone`, configure o destino (`rclone config`; para o R2, veja [abaixo](#destino-no-cloudflare-r2)) e preencha no `.env`:

   ```env
   # a chave pública que o age-keygen mostrou
   BACKUP_AGE_RECIPIENT=age1...
   # vazio: a cópia fica só na VPS e morre com ela
   BACKUP_REMOTE=r2:criptenv-backups
   RETENTION_DAYS=14
   # opcional
   BACKUP_PING_URL=https://hc-ping.com/...
   ```

3. **Teste:** `./backup.sh`. Confira na última linha o nome do banco e o número de contas.
4. **Agende** com `crontab -e`:

   ```cron
   17 3 * * * /caminho/deploy/vps/backup.sh 2>&1 | logger -t criptenv-backup
   ```

#### Destino no Cloudflare R2

1. Crie um bucket privado (`criptenv-backups`) e, em **R2 > Overview > API Tokens > Manage**, um token com **Object Read & Write** limitado a ele.
2. Em `~/.config/rclone/rclone.conf`, do usuário que roda o cron, com `chmod 600`:

   ```ini
   [r2]
   type = s3
   provider = Cloudflare
   access_key_id = <Access Key ID>
   secret_access_key = <Secret Access Key>
   endpoint = https://<id-da-conta>.r2.cloudflarestorage.com
   acl = private
   no_check_bucket = true
   no_head = true
   ```

- São o **Access Key ID** e o **Secret Access Key**, não o **Token value** da mesma tela. O endpoint vai sem o nome do bucket.
- `no_check_bucket`: um token limitado a um bucket não pode conferir nem criar buckets, e sem isso o envio falha.
- `no_head`: o `rclone` 1.60, do `apt`, confere o arquivo depois do envio de um jeito que o R2 recusa com `501` quando o bucket tem Bucket Lock. Em troca, o tamanho não é conferido na hora; quem prova que o arquivo está inteiro é o [ensaio](#ensaio).
- **Bucket Lock** (opcional) impede que uma VPS invadida apague os backups. A trava tem que ser mais curta que `RETENTION_DAYS`; senão a limpeza falha e o `backup.sh` acusa erro todo dia.

#### Bom saber

- **Já tem um `backup.sh` seu nesta pasta?** Trazer o do repositório por cima apaga o seu. Renomeie antes e só remova o antigo depois de um [ensaio](#ensaio) com o novo.
- O script copia o banco que está na `DATABASE_URL`, que é o que a API usa, e falha se ele não tiver nenhuma conta.
- **Apague os backups antigos em texto claro,** se você usou o comando manual que havia aqui: `ls backups/*.sql.gz` e `shred -u` neles. A retenção não mexe nesses arquivos.
- A retenção vale aqui e no destino, e só roda depois de um backup bom. Uma falha nunca apaga os antigos.
- O agendamento falha em silêncio se a máquina morrer. O `BACKUP_PING_URL` resolve: o serviço avisa quando o ping não chega.
- Se a pasta `backups/` foi criada pelo Docker (versões antigas do Compose a montavam), ela é do root: `sudo chown "$USER" backups`.

---

## Restaurar numa máquina nova

Precisa do Docker, do `age`, dos dois arquivos do backup e da chave privada.

```bash
cd deploy/vps
age -d -i criptenv-backup.key criptenv-<data>.config.age | tar -xp     # traz o .env de volta
./restore.sh criptenv-<data>.dump.age criptenv-backup.key
```

O script sobe banco, Redis e API em `127.0.0.1`, restaura numa transação só e aplica migrações novas. Papéis do Postgres criados à mão (um usuário só de leitura, por exemplo) não voltam: crie de novo. Ele recusa um banco que já tenha tabelas; com chave errada ou arquivo cortado, o banco continua vazio.

**Túnel e agendador ficam desligados de propósito.** Com a VPS antiga ainda viva, as duas responderiam no mesmo endereço, e alertas e cobranças sairiam em dobro.

1. Confira com uma leitura de verdade (o script imprime o comando).
2. Garanta que a VPS antiga está desligada.
3. `docker compose up -d` publica.
4. `shred -u criptenv-backup.key` na máquina nova.

**Depois:** o que foi gravado entre o backup e a queda se perdeu. Refaça as rotações desse intervalo. Isso importa mais com o cache da CLI ligado: na primeira leitura, os apps trocam o cache pelos valores mais antigos do banco restaurado.

### Ensaio

Backup que nunca foi restaurado não é backup. Dois níveis:

- **Dos scripts, com dados fictícios:** `PYTHON=apps/cli/.venv/bin/python deploy/vps/test-restore.sh`. Sobe uma instância, faz o backup, destrói tudo, restaura e lê um segredo pela CLI. Leva um a dois minutos e recusa rodar onde já existe um contêiner `criptenv-postgres`.
- **Do backup real, a cada trimestre:** baixe do destino (não da VPS) os dois arquivos do mesmo dia e rode na sua máquina. Precisa de Linux, Docker Compose 2.24.4 ou mais novo, `age` e a CLI:

  ```bash
  deploy/vps/drill-restore.sh criptenv-<data>.dump.age criptenv-backup.key <id-do-projeto> <ambiente>
  ```

  Ele pede a chave de API (só leitura basta) e a senha do cofre, restaura numa instância descartável, lê o ambiente nela e no servidor de verdade, compara sem mostrar nada e apaga tudo. Sem projeto e ambiente, só restaura e conta.

  - **Nenhum segredo de produção vai para o disco:** a instância usa senhas sorteadas e guarda o banco em memória. O `.env` do backup só é conferido.
  - **O que ele não prova:** que as credenciais das integrações decifram, porque isso depende do `INTEGRATION_CONFIG_SECRET` real, nem o túnel.
  - A leitura no servidor de verdade aparece na auditoria do projeto.

---

## Monitoramento

| O que vigiar | Como | Pega |
|---|---|---|
| `https://<sua-api>/health/ready` | Monitor HTTP **fora da VPS**, alerta se não vier `200` | VPS, túnel, API ou banco fora |
| Backup diário | `BACKUP_PING_URL` | Backup que falhou ou não rodou |

- Use `/health/ready`, não `/health`: este responde `200` mesmo com o banco fora. `/api/v1/health/ready` e `/api/health/ready` também servem.
- A resposta traz só `ready` ou `not ready` e o estado do banco. O motivo do erro fica no log.
- O monitor não pode morar na mesma VPS.

---

## Comandos Úteis

### Ver logs
```bash
docker logs -f criptenv-postgres
```

### Acessar o banco via psql
```bash
docker exec -it criptenv-postgres psql -U criptenv -d criptenv
```

### Status do container
```bash
docker stats criptenv-postgres
```

### Reiniciar o PostgreSQL
```bash
cd ~/projects/criptenv/deploy/vps
docker compose restart postgres
```

### Parar completamente
```bash
cd ~/projects/criptenv/deploy/vps
docker compose down
```

---

## Ligar o chat de suporte

O chat das páginas públicas usa a API da Claude (modelo `claude-haiku-5-5`; cada pergunta custa por volta de US$ 0,0003 com o cache). Ele vem desligado: sem chave, o botão não aparece.

1. Crie uma chave em https://platform.claude.com (Settings → API keys) e guarde-a também no projeto CriptEnv da aplicação.
2. No `.env` da VPS:

   ```bash
   ANTHROPIC_API_KEY=<chave>
   SUPPORT_DAILY_LIMIT=500   # mensagens por dia, todos os visitantes somados
   ```

3. `docker compose up -d api` e confira: `curl -s https://<sua-api>/api/v1/support/status` responde `{"enabled": true}`.

Cada visitante manda até 20 mensagens por hora. Isso só vale por visitante se `TRUSTED_PROXIES` incluir a faixa do Docker (`127.0.0.1,::1,172.16.0.0/12`): o túnel da Cloudflare roda num contêiner próprio, e sem essa faixa a API vê todo mundo com o IP dele. O custo de cada rodada (tokens de entrada, de cache e de saída) aparece no log: `docker compose logs api | grep "support chat round"`. Para desligar, apague a chave e reinicie a API.

Ao mudar a documentação do site (`apps/web/messages/*/docs.json`), rode `python scripts/build_support_docs_index.py` em `apps/api` e faça commit do resultado; um teste falha enquanto o retrato estiver atrasado.

---

## Ativar a cobrança

A assinatura dos planos Pro e Max vem desligada (`BILLING_ENABLED=false`). Instalação própria não precisa de nada disto: deixe desligada e defina o plano de todos com `DEFAULT_PLAN`.

### 1. Webhook no Mercado Pago

No painel de desenvolvedor do Mercado Pago, na aplicação cujas credenciais estão no `.env`, o webhook que já aponta para `https://<sua-api>/webhooks/mercadopago` precisa ter ligados os eventos **Pagamentos** e **Planos e assinaturas**. O segredo é o mesmo `MERCADO_PAGO_WEBHOOK_SECRET`.

### 2. Variáveis no `.env`

```bash
BILLING_NOTIFY_EMAIL=<e-mail que recebe os dados para nota e os avisos de reembolso>
BILLING_ENABLED=true
```

`FRONTEND_URL` precisa ser o endereço público do site, em https: é para lá que o Mercado Pago devolve o cliente depois do pagamento.

### 3. Reiniciar a API e o agendador

```bash
docker compose up -d api scheduler
docker compose logs scheduler | grep billing_cycle
```

O job `billing_cycle` roda de hora em hora no serviço `scheduler`. Sem ele, o plano pago não termina no fim do período, a tolerância de 7 dias não vence e um pagamento cujo webhook se perdeu só é visto quando o cliente abre a tela de assinatura.

### 4. Teste manual antes de vender

Nenhuma chamada real ao Mercado Pago foi feita no desenvolvimento. Faça este roteiro com **contas de teste** do Mercado Pago (uma de vendedor e uma de compradora, do mesmo país; a aplicação fica dentro da conta de vendedor de teste e a API usa as credenciais dela). Pagamento feito com credencial `TEST-` não envia notificação.

1. Assinar o Pro mensal com um cartão de teste. Conferir: o plano muda depois do pagamento (não antes), chegam o e-mail de assinatura confirmada e o e-mail com os dados para nota.
2. Subir para o Max. Conferir: vale na hora, a assinatura do Pro aparece cancelada no Mercado Pago e a devolução proporcional aparece no pagamento do Pro.
3. Cancelar em menos de 7 dias. Conferir: o reembolso integral aparece no Mercado Pago, a conta volta ao Free e a assinatura fica cancelada lá.
4. Assinar um plano anual. Conferir a data da próxima cobrança no Mercado Pago (12 meses).
5. Cancelar uma assinatura pela conta da compradora no Mercado Pago, não pelo CriptEnv. Conferir: o plano continua até o fim do período pago.

Já confirmado no teste de 2026-11-10 (pilha local, token `TEST-` da conta real):

- o cancelamento com `status: "cancelled"` é aceito;
- `localhost` é recusado como endereço de volta (`Invalid value for back_url`): `FRONTEND_URL` precisa ser https público, mesmo em teste (use um túnel como o ngrok);
- com o token `TEST-` de uma conta real, o e-mail do pagador não pode ser de conta de teste (`Both payer and collector must be real or test users`). Com as contas de teste deste roteiro, os dois lados são de teste.

Quando o Mercado Pago recusa uma chamada, o motivo aparece no log da API (`docker compose logs api | grep "Mercado Pago"`, campos `error=` e `message=`).

Anote o que a documentação deles não confirma e o código assume:

- a cobrança a cada 12 meses (`frequency: 12`) é aceita;
- as notificações de assinatura chegam com `type` igual a `subscription_preapproval` ou `subscription_authorized_payment` e o identificador em `data.id`;
- quais meios de pagamento a tela deles oferece (o Pix não renova sozinho).

Se algum desses pontos falhar, desligue com `BILLING_ENABLED=false` e reinicie: nenhum plano muda e nada é apagado. O Mercado Pago continua cobrando as assinaturas que já existem; se for desligar de vez, cancele-as no painel deles.

---

## Segurança

- ✅ PostgreSQL só escuta em `127.0.0.1:5432` (não está exposto à internet)
- ✅ Senha gerada automaticamente com 24 caracteres aleatórios
- ⚠️ O backup cifrado só roda depois de configurado e agendado ([Backup](#backup)).
- ✅ Restart automático do container
- ✅ Healthcheck configurado

Se precisar acessar o banco remotamente, use um **SSH tunnel** em vez de expor a porta:

```bash
# Na sua máquina local
ssh -L 5433:localhost:5432 usuario@sua-vps
# Agora acesse em localhost:5433
```

---

## Troubleshooting

### Container não inicia
```bash
docker logs criptenv-postgres --tail 50
```

### Espaço em disco cheio
```bash
docker system prune -f          # Limpar cache Docker
docker volume prune -f          # Limpar volumes não usados
```

### Backup falhando
```bash
journalctl -t criptenv-backup --since today
```

### Resetar senha do PostgreSQL
```bash
docker exec -it criptenv-postgres psql -U criptenv -c "ALTER USER criptenv WITH PASSWORD 'nova_senha';"
```
