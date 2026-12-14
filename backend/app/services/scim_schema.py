"""The SCIM User this platform serves, and the server's declared capabilities.

The platform declares only the attributes it keeps: user name, name, display name, emails and
whether the account is active (plus the directory's externalId, common to every resource). A
directory may send more (title, phone numbers, the enterprise extension with department or
manager): those are accepted and dropped rather than stored, so the platform holds no personal
data it does not use.
"""

from typing import Annotated

from scim2_models import (
    URN,
    AuthenticationScheme,
    Bulk,
    ChangePassword,
    Email,
    ETag,
    Filter,
    Name,
    Patch,
    Required,
    Resource,
    ResourceType,
    ScimPolicy,
    ScimProvider,
    ServiceProviderConfig,
    Sort,
    Uniqueness,
)

MAX_RESULTS = 200


class User(Resource):
    """SCIM User as the platform keeps it (RFC 7643 §4.1, reduced to the attributes used).

    Attributes:
        user_name (str | None): Unique sign-in name from the directory; required.
        name (Name | None): The person's name parts.
        display_name (str | None): Name to show.
        active (bool | None): Whether the account may sign in; a new account without it is
            active.
        emails (list[Email] | None): Email addresses; required, the primary one is the account
            email.
    """

    __schema__ = URN("urn:ietf:params:scim:schemas:core:2.0:User")

    user_name: Annotated[str | None, Uniqueness.server, Required.true] = None
    name: Name | None = None
    display_name: str | None = None
    active: bool | None = None
    # [Sign-in] The account email is the one the person signs in with through single sign-on
    emails: Annotated[list[Email] | None, Required.true] = None


# [Interoperability] Directories send attributes the platform does not declare; refusing them
# (the strict reading of the RFC) would break provisioning from Entra ID and Okta
POLICY = ScimPolicy(unknown=ScimPolicy.Unknown.ignore)

PROVIDER = ScimProvider(
    models=[User],
    resource_types=[ResourceType.from_resource(User)],
    policy=POLICY,
    config=ServiceProviderConfig(
        patch=Patch(supported=True),
        bulk=Bulk(supported=False, max_operations=0, max_payload_size=0),
        filter=Filter(supported=True, max_results=MAX_RESULTS),
        change_password=ChangePassword(supported=False),
        sort=Sort(supported=False),
        etag=ETag(supported=False),
        authentication_schemes=[
            AuthenticationScheme(
                type=AuthenticationScheme.Type.oauthbearertoken,
                name="Bearer token",
                description="Token created in Settings > Instance > Directory provisioning.",
                primary=True,
            )
        ],
    ),
)
