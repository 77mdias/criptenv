function inputByLabel(label: string) {
  return cy.contains("label", label).parent().find("input, textarea")
}

describe("project vault and secrets", () => {
  const vaultPassword = "girafa azul come pastel"

  beforeEach(() => {
    cy.resetDb()
    cy.signup()
  })

  it("creates a project and default environments through the real API", () => {
    cy.createProject("e2e-project", vaultPassword).then((projectId) => {
      cy.request(`/api/v1/projects/${projectId}/environments`)
        .its("body.environments")
        .should("have.length", 3)

      cy.visit(`/projects/${projectId}`)
      cy.contains("e2e-project", { timeout: 15000 }).should("be.visible")
    })
  })

  it("unlocks the vault and manages a secret lifecycle", () => {
    cy.createProject("secrets-e2e", vaultPassword).then((projectId) => {
      cy.visit(`/projects/${projectId}/secrets`)
      cy.contains("Desbloquear cofre", { timeout: 15000 }).should("be.visible")
      inputByLabel("Senha do cofre").type(vaultPassword)
      cy.contains("button", "Desbloquear").click()

      cy.contains("Cofre desbloqueado apenas nesta sessão", { timeout: 15000 }).should("be.visible")
      cy.contains("Criar Secret").click()

      inputByLabel("Chave").type("database_url")
      inputByLabel("Valor").type("postgres://example")
      cy.contains("button", "Salvar").click()

      cy.contains("DATABASE_URL", { timeout: 15000 }).should("be.visible")
      cy.contains("postgres://example").should("not.exist")
      cy.get('[aria-label="Revelar secret"]').click()
      cy.contains("postgres://example").should("be.visible")

      cy.get('[aria-label="Copiar valor"]').click()
      cy.contains("copiado").should("be.visible")

      cy.get('[aria-label="Ocultar secret"]').click()
      cy.get('[aria-label="Editar secret"]').click()
      inputByLabel("Valor").clear().type("postgres://updated")
      cy.contains("button", "Salvar").click()
      cy.contains("postgres://updated", { timeout: 15000 }).should("not.exist")
      cy.get('[aria-label="Revelar secret"]').click()
      cy.contains("postgres://updated").should("be.visible")

      cy.get('[aria-label="Remover secret"]').click()
      cy.contains("button", "Remover").click()
      cy.contains("DATABASE_URL").should("not.exist")
      cy.contains("Nenhum secret neste ambiente", { timeout: 15000 }).should("be.visible")
    })
  })

  it("opens in development and asks for a confirmation to write to production", () => {
    cy.createProject("defaults-e2e", vaultPassword).then((projectId) => {
      cy.visit(`/projects/${projectId}/secrets`)
      cy.contains('[role="tab"]', "Desenvolvimento", { timeout: 15000 }).should("have.attr", "aria-selected", "true")
      inputByLabel("Senha do cofre").type(vaultPassword)
      cy.contains("button", "Desbloquear").click()
      cy.contains("Cofre desbloqueado apenas nesta sessão", { timeout: 15000 }).should("be.visible")

      cy.contains('[role="tab"]', "Produção").click()
      cy.contains("O que mudar aqui vale para o ambiente no ar.").should("be.visible")
      cy.contains("Criar Secret", { timeout: 15000 }).click()
      inputByLabel("Chave").type("live_key")
      inputByLabel("Valor").type("fake-live-value")
      cy.contains("button", "Salvar").click()
      cy.contains("Marque a confirmação para gravar neste ambiente.").should("be.visible")
      cy.contains("label", "Confirmo que quero gravar em").click()
      cy.contains("button", "Salvar").click()
      cy.contains("LIVE_KEY", { timeout: 15000 }).should("be.visible")
    })
  })

  it("an account with 2FA only removes a secret with a valid code", () => {
    cy.createProject("twofa-e2e", vaultPassword).then((projectId) => {
      cy.enableTwoFactor()
      cy.visitHydrated(`/projects/${projectId}/secrets`)
      cy.contains("Desbloquear cofre", { timeout: 15000 }).should("be.visible")
      inputByLabel("Senha do cofre").type(vaultPassword)
      cy.contains("button", "Desbloquear").click()
      cy.contains("Cofre desbloqueado apenas nesta sessão", { timeout: 15000 }).should("be.visible")
      cy.contains("Criar Secret").click()
      inputByLabel("Chave").type("database_url")
      inputByLabel("Valor").type("postgres://example")
      cy.contains("button", "Salvar").click()
      cy.contains("DATABASE_URL", { timeout: 15000 }).should("be.visible")

      cy.get('[aria-label="Remover secret"]').click()
      cy.get('[role="dialog"]').within(() => {
        cy.contains("button", "Remover").should("be.disabled")
        inputByLabel("Código de verificação").type("000000")
        cy.contains("button", "Remover").click()
        cy.contains("Código inválido", { timeout: 15000 }).should("be.visible")
        cy.typeTwoFactorCode()
        cy.contains("button", "Remover").click()
      })
      cy.contains("Nenhum secret neste ambiente", { timeout: 15000 }).should("be.visible")
    })
  })

  it("sets an expiration from the secret detail panel without unlocking the vault", () => {
    cy.createProject("detail-e2e", vaultPassword).then((projectId) => {
      cy.visit(`/projects/${projectId}/secrets`)
      cy.contains("Desbloquear cofre", { timeout: 15000 }).should("be.visible")
      inputByLabel("Senha do cofre").type(vaultPassword)
      cy.contains("button", "Desbloquear").click()
      cy.contains("Criar Secret", { timeout: 15000 }).click()
      inputByLabel("Chave").type("API_KEY")
      inputByLabel("Valor").type("fake-value")
      cy.contains("button", "Salvar").click()
      cy.get('[aria-label="Ver detalhes de API_KEY"]', { timeout: 15000 }).should("be.visible")

      // Loading the page again locks the vault.
      // An old link: it still opens the secret, and the name leaves the part of the address the server gets.
      cy.visit(`/projects/${projectId}/secrets?key=API_KEY`)
      cy.location("search", { timeout: 15000 }).should("eq", "")
      cy.location("hash").should("eq", "#key=API_KEY")
      cy.get('[role="dialog"]', { timeout: 15000 }).within(() => {
        cy.contains("h2", "API_KEY").should("be.visible")
        cy.contains("Destrave o cofre").should("be.visible")
        cy.contains("Nenhuma rotação registrada.").should("be.visible")
        cy.contains("button", "Configurar expiração").click()
      })
      cy.contains('[role="dialog"]', "Expiração de Secret").within(() => {
        cy.contains("button", "Salvar").click()
      })
      cy.contains('[role="dialog"]', "API_KEY").contains("dias", { timeout: 15000 }).should("be.visible")
    })
  })
})
