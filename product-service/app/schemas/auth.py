from uuid import UUID

from pydantic import (
    BaseModel,
    Field,
    field_validator,
)


class AuthenticatedUser(BaseModel):

    userId: UUID

    username: str = Field(min_length=1, strict=True)

    email: str = Field(min_length=1, strict=True)

    # Missing roles is an invalid upstream response; [] is a valid user with
    # no permissions and must produce 403 at the RBAC dependency.
    roles: list[str]

    @field_validator("roles")
    @classmethod
    def normalize_roles(
        cls,
        values: list[str],
    ) -> list[str]:

        return sorted(
            {
                role
                .strip()
                .upper()
                for role in values
                if role.strip()
            }
        )
