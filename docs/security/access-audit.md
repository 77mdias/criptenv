# Auditoria de acesso aos segredos

O que a trilha registra quando alguém abre o cofre no dashboard, e até onde ela serve de prova.

## Eventos

| Ação | Quando |
|---|---|
| `vault.pulled`, `vault.resolved_read` | O servidor entregou o texto cifrado de um ambiente (com os nomes das chaves) |
| `vault.unlocked` / `vault.locked` | A pessoa desbloqueou ou bloqueou o cofre |
| `vault.unlock_failed` | Senha do cofre errada no desbloqueio |
| `secret.revealed` | Um valor foi mostrado, na lista ou no formulário de edição |
| `secret.copied` | O botão de copiar foi usado |
| `secret.version_read` | O servidor entregou uma versão anterior, cifrada (evento gravado por ele) |
| `vault.exported` | O `.env` do ambiente foi baixado |
| `integration.synced.pull`, `integration.synced.push` | Valores em texto claro passaram pela API, do ou para o provedor |

Os eventos relatados pelo navegador levam `reported_by: "client"` nos metadados e trazem quem fez, projeto,
ambiente, nome da chave (quando há uma), IP, navegador e horário. As entregas de texto cifrado
(`vault.pulled`, `vault.resolved_read`) por sessão ou chave de API ainda não gravam IP nem navegador.

**Nunca entra valor, senha ou prova da senha.** O endpoint
(`POST /api/v1/projects/{id}/environments/{id}/vault/access-events`) só aceita a ação e o nome da chave.
Qualquer outro campo é recusado, e o nome precisa ser de uma chave que existe no ambiente.

## Como funciona

O valor é decifrado no navegador, então só o navegador sabe que ele foi mostrado. Para revelar, copiar ou
exportar, a tela registra o evento **antes**: se o registro falha, o valor não aparece. Bloquear a chamada na
rede, portanto, não dá acesso sem rastro pela tela. Desbloqueio, bloqueio e senha errada são registrados sem
travar a pessoa.

## Produção pede a senha de novo

Revelar, copiar ou exportar um valor de produção, inclusive um herdado num ambiente filho, pede a senha do
cofre se ela foi digitada há mais de 5 minutos. Protege uma tela esquecida aberta. Não protege contra quem roda
código na página: a chave já está na memória. Sobrescrever um valor herdado de produção também pede, porque ele
viraria um valor próprio do filho. Editar um valor da própria produção, sincronizar e a CLI não pedem.

Conta como produção o ambiente chamado `production`, `prod`, `producao`, `produccion` ou `live`. Nomes como `prod-eu` ou `prd` não são reconhecidos.

## O que a trilha prova

- **Um evento presente** prova que alguém autenticado como aquela pessoa pediu aquela ação naquele horário.
  O evento não diz qual das sessões dela foi.
- **`vault.pulled` e `vault.resolved_read`** são gravados pelo servidor. Quem não aparece neles nem em
  `integration.synced.pull` não recebeu o valor atual pela API, cifrado ou não.

## O que ela não prova

- **A ausência de `secret.revealed` não prova que o valor não foi lido.** Quem tem a senha do cofre e uma
  sessão pode decifrar fora da tela: script próprio, CLI ou ferramentas do navegador. Para saber quem *pode* ter
  lido, use `vault.pulled`.
- Selecionar e copiar à mão um valor já revelado não gera `secret.copied`, só `secret.revealed`.
- A tela Comparar mostra 2 caracteres de cada ponta de valores com 12 ou mais, sem gerar `secret.revealed`.
- Errar a senha atual ao trocar a senha do cofre, nas configurações, não gera `vault.unlock_failed`.
- Fechar ou recarregar a aba, sair da conta ou abrir outro projeto apaga a chave da memória sem gerar
  `vault.locked`.
- O cofre pessoal (`/vault`) não tem trilha: é de uma pessoa só e não pertence a projeto.
- `vault.unlock_failed` só vê tentativas feitas na tela. Quem já tem o texto cifrado testa senhas sem avisar o
  servidor: a defesa contra isso é a força da senha do cofre.
- A trilha não tem encadeamento de hash: quem tem acesso de escrita ao banco pode alterá-la.
