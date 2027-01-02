# Versões anteriores de um segredo

O servidor guarda os **10 últimos valores** de cada segredo, por ambiente, cifrados com a mesma chave do valor
atual. Ele não consegue lê-los.

## O que entra

- Todo valor substituído: ao salvar, importar, rotacionar, pela CLI ou por um token de CI.
- Só o que mudou. Um cliente que não alterou um valor devolve o texto cifrado como recebeu, e o servidor vê que
  ele é o mesmo. **A CLI até a 0.3.0 recifra tudo o que está no arquivo** em `ci deploy`, `import` e `set`: dez
  deploys iguais enchem o histórico com o mesmo valor e empurram para fora o anterior de verdade. O servidor não
  tem como perceber. A partir da versão seguinte, só o que mudou conta.

O número é a versão que aquele valor tinha. Salvar dá a todos os segredos do ambiente a versão do cofre;
rotacionar soma um só ao segredo rotacionado, que então pode ficar com um número menor que o do topo da tela.

## O que some

| Ação | Histórico |
|---|---|
| Excluir o segredo | Apagado |
| Excluir o projeto ou um ambiente filho | Apagado |
| Excluir um ambiente raiz | Fica: ele é arquivado, com os segredos dentro |
| Trocar a senha do cofre | Apagado no projeto inteiro |
| Abrir ao time um ambiente restrito | Apagado: quem entra vê os valores de agora, não os de quando era fechado |
| 11ª troca do mesmo segredo | O mais antigo sai |
| Mais de 5 MB de histórico no ambiente | Os mais antigos saem |

Trocar a senha apaga porque a senha nova não abriria os valores antigos, e a antiga, que pode ter vazado, ainda
abriria.

## API

- `GET /api/v1/projects/{id}/environments/{id}/secrets/{chave}/versions`: número, quando foi substituído e por
  quem. Sem valor, nem cifrado.
- `GET .../versions/{id}`: um valor cifrado. Registra `secret.version_read` na auditoria antes de responder.

Só sessão de membro que enxerga o ambiente. Chave de API e token de CI não leem versões anteriores.

Para voltar à imagem anterior da API, rode antes `alembic downgrade 20261118_0022` com a imagem nova (apaga o
histórico, não os segredos): a antiga não sobe num banco com uma migração que ela não conhece.

Código: `apps/api/app/services/secret_versions.py`. Tabela: `secret_versions` (migração `20270102_0023`).
