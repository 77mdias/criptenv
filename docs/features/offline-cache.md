# Cache cifrado: subir com o servidor fora

Com `CRIPTENV_CACHE_DIR` definido, a CLI guarda uma cópia cifrada da última versão dos segredos que leu. Se o servidor cair, `criptenv run` sobe o app com ela e avisa.

Sem a variável, nada muda: a CLI não grava segredo nenhum, nem cifrado. Em CI, não defina.

## Ligar num contêiner

O diretório precisa sobreviver ao contêiner. `HOME` ou `/tmp` em tmpfs somem a cada restart.

**1. Na imagem,** crie o diretório com o dono certo. Um volume novo herda esse dono; sem isso ele nasce do root e a CLI não consegue gravar.

```dockerfile
RUN install -d -o node -g node -m 0700 /var/cache/criptenv
```

**2. No Compose,** monte o volume e renove o cache de tempos em tempos:

```yaml
services:
  app:
    image: minha-imagem
    environment: &vault
      CRIPTENV_PROJECT: <id-do-projeto>
      CRIPTENV_ENV: production
      CRIPTENV_CACHE_DIR: /var/cache/criptenv
    secrets: [criptenv_api_key, criptenv_vault_password]
    volumes: [criptenv_cache:/var/cache/criptenv]

  secrets-refresh:
    image: minha-imagem          # a mesma: mesmo usuário e mesma chave de API
    restart: unless-stopped
    environment: *vault
    secrets: [criptenv_api_key, criptenv_vault_password]
    volumes: [criptenv_cache:/var/cache/criptenv]
    tmpfs: [/tmp]
    init: true
    entrypoint:
      - sh
      - -c
      - |
        export HOME=/tmp
        export CRIPTENV_API_KEY="$$(cat /run/secrets/criptenv_api_key)"
        export CRIPTENV_VAULT_PASSWORD="$$(cat /run/secrets/criptenv_vault_password)"
        while :; do
          criptenv cache refresh -e "$$CRIPTENV_ENV" -p "$$CRIPTENV_PROJECT" || true
          sleep 21600
        done

volumes:
  criptenv_cache:
```

**3. Teste antes de precisar:** `criptenv run -e production -p <id> --offline -- true` lê só o cache.

### Por que renovar

Os segredos são lidos só no start. Um contêiner ligado há 40 dias tem um cache de 40 dias, que passaria do limite no dia da queda. Com a renovação, a idade do cache mede quanto tempo o servidor está fora.

Cada renovação é uma leitura e aparece na auditoria do projeto.

### Pontos de atenção

- **Mesmo usuário e mesma chave.** O arquivo é `0600` e só abre com a chave de API que o gravou. Serviços com chaves diferentes podem usar o mesmo volume: cada um tem o próprio arquivo.
- **Contêineres de execução única** (migração, backup agendado) também precisam do volume.
- **Binário único com `/tmp` em tmpfs:** ele se desempacota em `/tmp`, e o Docker monta tmpfs com `noexec`. Use `tmpfs: ["/tmp:exec"]` ou instale a CLI com `pip`.

## Configuração

| Variável | Padrão | O que faz |
|---|---|---|
| `CRIPTENV_CACHE_DIR` | (vazio) | Liga o cache neste diretório |
| `CRIPTENV_CACHE_MAX_AGE` | `72h` | Idade máxima: `30m`, `12h`, `7d`, `2w` |
| `CRIPTENV_CACHE_STALE` | `fail` | Passou do limite: `fail` não sobe; `warn` sobe com aviso |

Valor inválido impede o start mesmo com o servidor no ar, para o erro não aparecer só na queda.

Valem para o processo. Como cada contêiner lê um projeto e um ambiente, dá para ter um limite por serviço.

**Por que 72 horas e falha fechada:** cobre um fim de semana inteiro de queda e limita quanto tempo um segredo revogado segue utilizável. Vale para todos os ambientes, porque decidir pelo nome falharia com um ambiente chamado `prod` ou `live`.

## Quando o cache entra

| O servidor... | `run` |
|---|---|
| não conecta, não responde em 10 s ou devolve `5xx` | Tenta mais uma vez; depois usa o cache, com aviso no stderr. Com o DNS do host travado, a espera vai até o resolvedor desistir (cerca de 30 s) |
| recusa: `401`, `403`, `404`, `429` | **Falha.** Nunca usa o cache |
| diz que a chave foi revogada ou expirou | Falha e apaga o que ela tinha gravado |

Um ambiente sem segredos não gera cache.

Só `run` recorre ao cache sozinho. `export` e `pull` o usam com `--offline`; `diff`, nunca.

```
WARNING: using cached secrets from 2026-12-29 11:08 UTC (2h 5m old, vault version 6).
  Why: API error 530: https://... is unavailable (the answer came from a proxy, not from CriptEnv).
  Secrets rotated or revoked since then are NOT reflected.
```

Essa linha no log do contêiner é o registro do uso offline: a leitura não chega à auditoria do servidor.

## Comandos

| Comando | O que faz |
|---|---|
| `criptenv cache status` | Idade, versão, origem e situação. Nunca nomes ou valores |
| `criptenv cache refresh -e <env> -p <id>` | Busca e regrava, sem rodar nada |
| `criptenv cache clear [-e <env>] [-p <id>]` | Apaga; sem filtros, tudo |
| `criptenv run --offline -- <cmd>` | Só o cache |
| `criptenv run --online -- <cmd>` | Sem reserva: falha se o servidor estiver fora |

## Segurança

**No arquivo:** um cabeçalho legível (URL da API, nome e ID do projeto e do ambiente, versão, data, sal e iterações do cofre) e o corpo cifrado com AES-256-GCM, com os blobs já cifrados que vieram do servidor. Nomes de variáveis ficam no corpo.

**A chave** nasce da senha do cofre e da credencial juntas, a cada uso, e não é gravada. Quem copiar o arquivo e souber a senha do cofre não abre nada sem a chave de API ou a sessão que o gravou. O arquivo também não traz o verificador da senha: sozinho, não serve para testar senhas.

**Adulteração:** mexer em qualquer byte, inclusive na data, invalida o arquivo. Com o servidor no ar isso não atrapalha: um cache ruim é ignorado e regravado. Se o diretório for ilegível, um link simbólico ou de outro usuário, a CLI avisa que não conseguiu gravar e o app sobe assim mesmo.

### O que você aceita ao ligar

- **Revogação e rotação demoram a valer.** Um segredo trocado continua utilizável naquele host até a próxima leitura bem-sucedida ou o limite vencer. O cache só é apagado quando o servidor responde que a chave foi revogada ou expirou, ou que a sessão não vale mais. Outras recusas (ambiente apagado, acesso retirado) impedem o start naquela hora, mas o arquivo fica, e volta a servir se o servidor cair dentro do prazo. Para cortar na hora: `criptenv cache clear` no host e trocar o segredo na origem (banco, Stripe etc.).
- **Dá para ler offline.** Quem tem o host, a senha do cofre e a chave de API já podia ler tudo; agora pode sem o servidor ver.
- **Quem escreve no diretório manda no cache.** Pode apagá-lo, estragá-lo ou devolver uma cópia anterior autêntica, ainda dentro do prazo. A CLI não tem como perceber a cópia antiga.
- **O relógio do host manda.** Data no futuro é recusada, mas um relógio atrasado de propósito estica o prazo.

## Problemas comuns

| Mensagem | Causa e saída |
|---|---|
| `The offline cache is off` | Falta `CRIPTENV_CACHE_DIR` |
| `There is no cache for environment...` | Nunca houve leitura com sucesso nesse volume, ou o ambiente é outro. Rode `cache refresh` com o servidor no ar |
| `written with another API key or login` | A chave mudou desde a última leitura. Suba uma vez com o servidor no ar |
| `past the 3d 0h limit` | Queda longa ou falta de renovação. Para subir assim mesmo: `CRIPTENV_CACHE_STALE=warn` |
| `the vault password is wrong or changed since, or ... is damaged` | Senha do cofre errada ou trocada, ou arquivo corrompido. É refeito na próxima leitura online |
| `Could not write the offline cache` | Volume do root ou disco cheio. O app sobe, mas sem proteção para a próxima queda |
| `failed to map segment from shared object` | Binário único com `/tmp` `noexec` (ver acima) |

## Código

`apps/cli/src/criptenv/cache.py` (formato, chave, política), `commands/import_export.py` (quando usar), `commands/cache.py`. Testes em `apps/cli/tests/test_offline_cache.py`.
