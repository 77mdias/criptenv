# Exportação de emergência

Uma cópia cifrada de um ambiente, que abre **sem o CriptEnv**. Substitui o `.env` em texto claro guardado "para o caso de".

O arquivo é um `.env` no formato aberto [age](https://age-encryption.org/v1), cifrado pelo programa `age`. O texto claro só passa por pipe, nunca pelo disco.

## Quando usar

| Situação | O que usar |
|---|---|
| Servidor fora, host que já rodou o app | Nada: o [cache cifrado](offline-cache.md) resolve |
| Servidor fora, **host novo** | Este arquivo |
| Servidor perdido | Restaurar o backup (`deploy/vps/README.md`); este arquivo, enquanto isso |
| Senha do cofre perdida | Este arquivo é a única saída. O backup do servidor não ajuda |

## Preparar (antes de precisar)

**1. Instale o `age`** na sua máquina (`apt`, `dnf` ou `brew install age`) **e na imagem do app**. Na hora da emergência não dá para contar com um build novo.

**2. Escolha como cifrar:**

- **Senha:** mais simples de guardar. No pedido de senha, aperte Enter e o `age` gera uma forte.
- **Chave pública:** melhor para contêiner, que não tem quem digite. `age-keygen -o emergencia.key` numa máquina que não seja o servidor.

**3. Exporte.** O comando mostra o que vai fazer e pede confirmação; não existe opção para pular.

```bash
criptenv emergency export -p <id> -e production -o producao.env.age               # pede senha
criptenv emergency export -p <id> -e production -o producao.env.age -r age1...    # chave pública
```

**4. Teste na hora:** `age -d producao.env.age | grep -c =` conta as variáveis sem mostrar os valores. Com chave pública, `age -d -i emergencia.key producao.env.age | grep -c =`.

**5. Guarde o arquivo e a senha (ou a chave) em lugares diferentes,** os dois fora da VPS. Nunca por e-mail ou chat.

**6. Refaça depois de cada rotação.** O arquivo não se atualiza, e a primeira linha dele traz a data.

## Usar num host novo

### Com Docker

A imagem precisa ter a CLI e o `age`. Um arquivo extra troca o start normal pelo de emergência:

```yaml
# compose.emergencia.yaml
services:
  app:
    entrypoint: ["criptenv", "emergency", "run", "-i", "/run/secrets/emergencia_chave", "/run/secrets/emergencia_env", "--"]
    command: ["node", "server.js"]
    secrets: [emergencia_chave, emergencia_env]
secrets:
  emergencia_chave: { file: /dev/shm/emergencia.key }   # em memória: some no reboot
  emergencia_env: { file: ./producao.env.age }
```

```bash
docker compose -f compose.yaml -f compose.emergencia.yaml up -d
```

O usuário do contêiner precisa conseguir ler os dois arquivos.

**Não use `env_file` nem `environment` com os valores abertos:** o Docker grava as variáveis em claro na configuração do contêiner, em disco, e elas aparecem no `docker inspect`.

### Sem Docker

```bash
criptenv emergency run producao.env.age -- node server.js        # pede a senha
criptenv emergency run -i emergencia.key producao.env.age -- node server.js
```

`emergency run` não fala com o servidor.

### Colocar de volta no CriptEnv

Com o servidor de pé (ou num projeto novo, se a senha do cofre se perdeu), depois de `criptenv login`. A entrada do comando é o arquivo, então a senha do cofre vai por variável, digitada sem aparecer:

```bash
printf 'Senha do cofre: '; read -rs CRIPTENV_VAULT_PASSWORD; export CRIPTENV_VAULT_PASSWORD
age -d producao.env.age | criptenv import /dev/stdin -e production -p <id>
unset CRIPTENV_VAULT_PASSWORD
```

Com chave pública, acrescente `-i emergencia.key` ao `age -d`.

## Depois da emergência

1. **Rotacione os segredos.** O arquivo e a chave passaram por uma máquina nova, às pressas, e ele continua abrindo para sempre.
2. Suba os apps pelo start normal, sem o `compose.emergencia.yaml`.
3. Apague a chave do host (`rm /dev/shm/emergencia.key`) e o arquivo antigo de onde ele estiver.
4. Gere uma exportação nova, com os segredos novos.

## Riscos

- **Não expira e não dá para revogar.** Apagar a chave de API ou trocar a senha do cofre não afeta um arquivo já gerado. Só rotacionar os segredos o torna inútil.
- **Senha fraca abre à força bruta,** offline e sem limite de tentativas. Use a gerada.
- **A exportação aparece na auditoria** como uma leitura do ambiente, sem dizer que foi de emergência. O uso do arquivo não aparece em lugar nenhum.
- **Pelo dashboard ainda não dá.** Só pela CLI.

## Código

`apps/cli/src/criptenv/commands/emergency.py`; testes com o `age` real em `apps/cli/tests/test_emergency.py`.
