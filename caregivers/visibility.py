"""Caregivers whose account was deleted (#48) or restricted (#92) are hidden
from everyone else: they can't be requested or messaged, and their profile
page is gone. Admins can still open the profile."""

from accounts.restriction import is_restricted


def hidden(caregiver):
    """Whether this caregiver's account was deleted or restricted."""
    user = caregiver.user
    return user is not None and (not user.is_active or is_restricted(user))


def without_hidden(caregivers):
    """These caregivers, leaving out deleted and restricted accounts."""
    return caregivers.exclude(user__is_active=False).exclude(
        user__account_profile__restricted_at__isnull=False
    )
