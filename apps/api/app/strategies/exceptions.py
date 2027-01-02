class DomainError(Exception):
    def __init__(self, detail: str, status_code: int = 400):
        self.detail = detail
        self.status_code = status_code
        super().__init__(detail)


class PermissionDenied(DomainError):
    def __init__(self, detail: str = "Insufficient permissions"):
        super().__init__(detail, status_code=403)


class InvalidInviteTransition(DomainError):
    pass


class InviteConflict(DomainError):
    def __init__(self, detail: str):
        super().__init__(detail, status_code=409)


class VaultConflict(DomainError):
    def __init__(self, current_version: int, expected_version: int):
        self.current_version = current_version
        self.expected_version = expected_version
        super().__init__(
            f"Version conflict: expected {expected_version}, got {current_version}",
            status_code=409,
        )



class RotationNotDue(DomainError):
    """409: a CI session only replaces a secret whose auto-rotation is due, whatever it listed a moment ago."""

    def __init__(self):
        super().__init__("This secret is not due for auto-rotation", 409)


class PlanLimitReached(DomainError):
    """402: a create would pass a limit of the plan (app/plans.py). main.py turns it into the response."""

    def __init__(self, key: str, limit: int):
        self.key = key
        self.limit = limit
        super().__init__(f"Plan limit reached: {key} ({limit})", status_code=402)


class PlanFeatureRequired(DomainError):
    """402: the plan of the project's owner lacks a feature (app/plans.py). Same handler as PlanLimitReached."""

    def __init__(self, feature: str):
        self.feature = feature
        super().__init__(f"Plan feature required: {feature}", status_code=402)


class BillingConflict(DomainError):
    """409: the subscription is not in a state that allows the action."""

    def __init__(self, detail: str):
        super().__init__(detail, status_code=409)


class MemberNotAccepted(DomainError):
    """409: the person was added to the project directly and never accepted an invite."""

    def __init__(self):
        super().__init__("This person never accepted an invite to the project, so it cannot be handed to them", 409)


class AccountOwnsSharedProjects(DomainError):
    """409: deleting the account would delete projects that other people use. `projects` is [{id, name}]."""

    def __init__(self, projects: list[dict]):
        self.projects = projects
        super().__init__(
            f"You own projects with other members: {', '.join(project['name'] for project in projects)}. "
            "Transfer the projects, remove the members or delete the projects first.",
            status_code=409,
        )


class BillingProviderError(DomainError):
    """502: Mercado Pago did not do what billing needed; nothing was changed on our side."""

    def __init__(self, detail: str = "The payment provider is unavailable. Try again in a few minutes."):
        super().__init__(detail, status_code=502)
