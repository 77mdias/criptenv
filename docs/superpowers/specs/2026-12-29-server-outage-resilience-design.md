# Resiliência à queda do servidor

**Status:** aprovado pelo Jean em 2026-12-29. Nos pontos marcados com **[decisão]** ele escolheu a opção recomendada: cache só com `CRIPTENV_CACHE_DIR`, 72 h com falha fechada em todos os ambientes, exportação no formato `age` pela CLI.
**Evidência:** `docs/audits/2026-12-29-queda-do-servidor.md`

## Por quê

A instância do CriptEnv roda em uma VPS só. Se ela cair, nenhum app que depende dela consegue reiniciar. A saída atual é um `.env` em texto claro, copiado à mão.

**Objetivo:** com o servidor fora, os contêineres sobem com a última versão conhecida dos segredos, com aviso visível, sem texto claro em disco e sem enfraquecer o zero-knowledge.

**Fora do escopo:** escrita offline, cache em CI, cache na GitHub Action, provisionar réplica.

## Entregas

Três PRs, um por assunto:

1. **Cache cifrado na CLI**, com a correção do `401` falso na API. Sem essa correção, o cache não é usado quando só o banco cai.
2. **Backup cifrado e restauração testada**, correção do `/api/v1/health/ready` e proposta de réplica.
3. **Exportação de emergência.**

## 1. Cache cifrado

### Onde vive e quando liga **[decisão]**

| Opção | A favor | Contra |
|---|---|---|
| **A. Só com `CRIPTENV_CACHE_DIR` definido (recomendada)** | CI nunca cria cache; mantém a promessa atual de não gravar nada com chave de API; o contêiner já precisa declarar o volume de qualquer forma | Quem não configurar fica sem proteção; o erro de queda avisa isso |
| B. Ligado por padrão em `~/.criptenv/cache`, menos em CI | Protege sem configurar | Atualizar a CLI passa a gravar texto cifrado na máquina de todo usuário; no contêiner com `HOME` em tmpfs não protege nada; depende de detectar CI |

### O que é gravado

Um arquivo por projeto, ambiente e credencial, em `<dir>/v1/`, diretório `0700` e arquivo `0600`:

- **Cabeçalho legível:** formato, URL da API, projeto, ambiente, versão do cofre, data da busca, impressão da credencial, sal e iterações do cofre. O verificador da senha fica de fora: com ele, uma cópia do arquivo bastaria para testar senhas offline.
- **Corpo cifrado:** os blobs, que já vêm cifrados do servidor. Os nomes das variáveis ficam aqui, não no cabeçalho.

O corpo usa AES-256-GCM, e o cabeçalho entra como dado autenticado: mudar a data para "rejuvenescer" o cache o invalida.

### A chave

`HKDF-SHA256(chave mestra do projeto, sal = SHA-256("criptenv-cache-key\0" + credencial), info = "criptenv-cache-v1:" + ambiente)`

O prefixo importa. O servidor guarda o SHA-256 puro da credencial, e o HMAC reduz a isso qualquer chave acima de 64 bytes (um token de sessão tem 86). Sem o prefixo, quem copiasse o banco poderia usar o hash no lugar do token.

- Nada novo é guardado em disco: a chave nasce da senha do cofre **e** da credencial, a cada uso.
- Mantém a regra atual de duas coisas para ler. Cache mais senha do cofre não abre nada sem a credencial que o gravou.
- Trocar a chave de API ou refazer o login inutiliza o cache antigo. A próxima busca online grava outro.

### Quando o cache é usado

| Resposta | Comportamento |
|---|---|
| Sem conexão, DNS, timeout, qualquer `5xx` | Uma nova tentativa; depois, cache com aviso |
| `401`, `403`, `404`, `429` | **Nunca usa o cache.** O servidor respondeu e recusou |
| `401` por chave revogada ou expirada | Também apaga o cache daquela credencial |

A tentativa online tem 10 s no total (hoje são até 30 s por chamada).

Só `run` cai para o cache sozinho. `export` e `pull` usam o cache apenas com `--offline`; `diff` nunca. Exportar ou comparar com dado velho sem pedir seria uma armadilha.

### Idade máxima e o que fazer depois dela **[decisão]**

A idade conta desde a última busca. Como a busca só acontece no start, um contêiner ligado há 40 dias teria um cache de 40 dias, e qualquer limite curto o recusaria no dia da queda. Por isso entra `criptenv cache refresh`, para rodar de tempos em tempos ao lado do app. Com ele, a idade passa a medir a duração da queda.

Proposta: **72 horas**, com renovação a cada 6 horas, e **falha fechada em todos os ambientes**.

| Limite | Aguenta | Janela máxima de um segredo revogado, se o host ficar sem o servidor |
|---|---|---|
| 24 h | Queda de um dia; um fim de semana, não | 24 h |
| **72 h** | Um fim de semana inteiro | 72 h |
| 7 dias | Quase qualquer queda | 7 dias |

Passou do limite: erro que diz a idade, o limite e como continuar. Para seguir mesmo assim, `CRIPTENV_CACHE_STALE=warn`, com aviso reforçado a cada start.

A regra é igual para todos os ambientes, em vez de só `production`: decidir pelo nome falharia com um ambiente chamado `prod` ou `live`.

### Comandos e configuração

```
criptenv run --offline | --online -- <cmd>     só cache | sem reserva
criptenv cache status                          idade, versão, origem, situação; nunca nomes ou valores
criptenv cache refresh -e production -p <id>   busca e regrava, sem rodar nada
criptenv cache clear [-e <env>] [-p <id>]      apaga

CRIPTENV_CACHE_DIR, CRIPTENV_CACHE_MAX_AGE=72h, CRIPTENV_CACHE_STALE=fail|warn
```

A configuração é por processo. Cada contêiner lê um projeto e um ambiente, então ela já é por projeto e ambiente. Um limite definido no servidor, por ambiente, fica para depois: exige migração, API e tela.

### Falhas do próprio cache

- **Gravação:** arquivo temporário no mesmo diretório, `fsync`, troca atômica. Se falhar (disco cheio, sem permissão), avisa e o app sobe.
- **Corrompido, adulterado ou de outro formato:** recusado com a causa. Com o servidor no ar, um cache ruim é ignorado e regravado.
- **Ambiente filho com TTL vencido:** o cache é recusado, como o servidor faria.

### Trade-offs assumidos

- Um segredo rotacionado ou uma chave revogada continua utilizável por cache até o host falar com o servidor ou o limite vencer.
- Quem tem o host, a senha do cofre e a chave de API já podia ler tudo; com o cache, pode ler offline.
- Quem escreve no diretório pode devolver um cache antigo **autêntico** e ainda dentro do prazo. Não há como detectar sem um relógio ou contador confiável.
- Leitura offline não aparece na auditoria do servidor. O registro é a linha no stderr do contêiner.

## 2. Backup, restauração, réplica e monitoramento

- **`deploy/vps/backup.sh`:** `pg_dump` direto para o `age` com chave **pública**, sem passar em claro pelo disco. O `.env` da VPS e o Compose vão num segundo arquivo, também cifrado. A chave privada fica fora da VPS. Retenção configurável, envio por `rclone` e ping de "backup feito".
- **`deploy/vps/restore.sh`:** recria a instância num banco vazio e recusa banco com dados.
- **Prova:** instância limpa local a partir do backup, até login, lista de projetos e leitura de um segredo fictício.
- **`/api/v1/health/ready`:** `503` com o banco fora e sem texto de exceção.
- **Réplica:** só documento, com opções, custo e consistência.

## 3. Exportação de emergência **[decisão]**

| Opção | A favor | Contra |
|---|---|---|
| **A. Formato `age`, pelo programa `age` (recomendada)** | Formato aberto e auditado; senha forte ou chave pública; abre num host novo só com `age -d`, sem o CriptEnv; nenhuma criptografia nova no código | Precisa do `age` instalado em quem exporta |
| B. Formato próprio em JSON (PBKDF2 + AES-GCM) | Sem programa externo; o dashboard geraria igual | Criptografia nossa para manter; na emergência, só abre com o CriptEnv ou um script |

```
criptenv emergency export -e production -o producao.env.age [--recipient age1...]
criptenv emergency run producao.env.age -- <cmd>
```

A exportação pede confirmação, avisa que o arquivo não expira e recomenda rotacionar os segredos depois do uso. Pela CLI primeiro; o dashboard fica para depois.

## Testes

Os oito do pedido, com o servidor derrubado de verdade no ambiente local, mais: API de pé com o banco fora, túnel respondendo `530`, chave revogada apagando o cache, e contêiner não-root com volume subindo sem servidor.
