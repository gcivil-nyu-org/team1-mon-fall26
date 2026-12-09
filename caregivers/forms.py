from django import forms

from accounts.forms import MAX_PHOTO_MB

from .geocoding import GeocodingUnavailable, geocode
from .models import (
    EXPERIENCE_CHOICES,
    PET_CARE_SKILLS,
    CaregiverProfile,
    CaregiverService,
    ServiceType,
    experience_range,
    CaregiverAvailability,
)


def split_name(caregiver):
    """The profile's name as (first, last). Splitting at the first space
    turned "[QA] Cara" + "Giver" into "[QA]" + "Cara Giver" on every edit
    (C-04). The account keeps both parts since #321, so use them; only a
    profile without them is split at the first space."""
    user = caregiver.user
    if user is not None and user.first_name:
        parts = (user.first_name.strip(), user.last_name.strip())
        if " ".join(p for p in parts if p) == caregiver.name:
            return parts
    first, _, last = caregiver.name.partition(" ")
    return first, last


class CaregiverProfileForm(forms.ModelForm):
    # Saved together as the profile's `name`.
    first_name = forms.CharField(max_length=50, label="First name")
    last_name = forms.CharField(max_length=50, label="Last name")
    # Required, as in the Figma (red *): owners can only request these.
    selected_services = forms.ModelMultipleChoiceField(
        queryset=ServiceType.objects.all(),
        widget=forms.CheckboxSelectMultiple,
        error_messages={"required": "Pick at least one service."},
    )
    # Shown as a dropdown of ranges; any whole number is accepted and saved as
    # the start of its range (e.g. 4 is saved as 3, "3–5 years").
    years_of_experience = forms.IntegerField(
        min_value=0,
        initial=0,
        label="Years caring for pets",
        widget=forms.Select(choices=EXPERIENCE_CHOICES),
    )
    pet_care_skills = forms.MultipleChoiceField(
        choices=PET_CARE_SKILLS,
        widget=forms.CheckboxSelectMultiple,
        required=False,
    )
    # C-15: Django's own "Clear" box was hidden, so a photo couldn't be removed.
    remove_photo = forms.BooleanField(required=False, label="Remove current photo")

    class Meta:
        model = CaregiverProfile
        # `name` comes from first and last name, and `service_area` from the
        # neighborhood NYC GeoSearch finds for the address.
        fields = [
            "bio",
            "years_of_experience",
            "address",
            "service_radius_miles",
            "profile_photo",
            "special_skills",
            "supported_pet_types",
            "pet_care_skills",
            "accepting_new_bookings",
        ]
        widgets = {
            "supported_pet_types": forms.CheckboxSelectMultiple(
                attrs={"class": "pet-checkbox"}
            ),
            "bio": forms.Textarea(attrs={"rows": 3}),
            "special_skills": forms.Textarea(attrs={"rows": 3}),
            "address": forms.TextInput(
                attrs={"placeholder": "e.g. 70 Washington Square South"}
            ),
            "profile_photo": forms.FileInput(attrs={"accept": "image/*"}),
        }
        labels = {
            "address": "Address",
            "service_radius_miles": "Max travel distance (miles)",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Checked in the browser by photo_limit.js (O-05), as the page says.
        self.fields["profile_photo"].widget.attrs["data-max-mb"] = 5
        # Required for new entries; the model allows blank so older profiles
        # without an address still load.
        self.fields["address"].required = True
        # Required too (red * in the Figma), so requests can be matched.
        self.fields["supported_pet_types"].required = True
        self.fields["supported_pet_types"].error_messages[
            "required"
        ] = "Pick at least one pet type."
        if self.instance.pk and self.instance.name:
            first, last = split_name(self.instance)
            self.initial.setdefault("first_name", first)
            self.initial.setdefault("last_name", last)
        # Older profiles saved an exact number of years; show the range it falls in.
        if self.instance.pk:
            self.initial["years_of_experience"] = experience_range(
                self.instance.years_of_experience
            )
        # Set when the address lookup service is down: the profile still saves,
        # without map coordinates, and the view tells the caregiver.
        self.geocoding_unavailable = False
        self._location = None
        # The saved photo, deleted once it's replaced or removed (C-15).
        self._old_photo = self.instance.profile_photo.name or ""

    def clean_profile_photo(self):
        photo = self.cleaned_data.get("profile_photo")
        # C-03: the page says up to 5 MB, as for account and pet photos.
        if photo and photo.size > MAX_PHOTO_MB * 1024 * 1024:
            raise forms.ValidationError(
                f"Photo must be smaller than {MAX_PHOTO_MB} MB."
            )
        return photo

    def clean_years_of_experience(self):
        return experience_range(self.cleaned_data["years_of_experience"])

    @property
    def matched_location(self):
        """The Location found for a new or changed address, if any."""
        return self._location

    def clean_address(self):
        address = self.cleaned_data["address"].strip()
        instance = self.instance
        unchanged = (
            instance.pk
            and address == instance.address
            and instance.latitude is not None
        )
        if unchanged:
            return address
        try:
            self._location = geocode(address)
        except GeocodingUnavailable:
            self.geocoding_unavailable = True
            return address
        if self._location is None:
            raise forms.ValidationError(
                "We couldn't find this address in New York City. "
                "Check the house number and street name."
            )
        return address

    def save(self, commit=True):
        caregiver = super().save(commit=False)
        caregiver.name = " ".join(
            part
            for part in (
                self.cleaned_data["first_name"].strip(),
                self.cleaned_data["last_name"].strip(),
            )
            if part
        )
        if self._location is not None:
            caregiver.latitude = self._location.latitude
            caregiver.longitude = self._location.longitude
            caregiver.neighborhood = self._location.neighborhood
            # Shown to owners, e.g. "Park Slope, Brooklyn".
            caregiver.service_area = ", ".join(
                part
                for part in (self._location.neighborhood, self._location.borough)
                if part
            )
        elif self.geocoding_unavailable:
            # Don't keep coordinates that belong to an old address.
            caregiver.latitude = caregiver.longitude = None
            caregiver.neighborhood = ""
        new_photo = self.add_prefix("profile_photo") in self.files
        if self.cleaned_data.get("remove_photo") and not new_photo:
            caregiver.profile_photo = None
        if commit:
            caregiver.save()
            self.save_m2m()
            self.delete_old_photo()
        return caregiver

    def delete_old_photo(self):
        """Delete the previous photo file once it's been replaced or removed,
        so its URL stops working (C-15)."""
        current = self.instance.profile_photo.name or ""
        if self._old_photo and self._old_photo != current:
            self.instance.profile_photo.storage.delete(self._old_photo)


class CaregiverServicesForm(forms.ModelForm):
    class Meta:
        model = CaregiverService
        fields = ["service_type", "price_unit", "price", "description", "is_active"]
        widgets = {
            "description": forms.Textarea(
                attrs={
                    "rows": 3,
                    "placeholder": "Tell pet owners what's included in this service...",
                }
            ),
            "price": forms.NumberInput(
                attrs={"step": "0.01", "min": "0", "placeholder": "e.g. 25.00"}
            ),
        }

    def clean_price(self):
        price = self.cleaned_data.get("price")
        if price is not None and price < 0:
            raise forms.ValidationError("Price can't be negative.")
        return price


class CaregiverAvailabilityForm(forms.ModelForm):
    class Meta:
        model = CaregiverAvailability
        fields = ["date", "start_time", "end_time"]
        widgets = {
            "date": forms.DateInput(
                attrs={"type": "date"},
                format="%Y-%m-%d",
            ),
            "start_time": forms.TimeInput(
                attrs={"type": "time"},
                format="%H:%M",
            ),
            "end_time": forms.TimeInput(
                attrs={"type": "time"},
                format="%H:%M",
            ),
        }


def half_hour_choices():
    """Every half hour of the day, for the From and To dropdowns."""
    choices = [("", "Select")]
    for hour in range(24):
        for minute in (0, 30):
            label = f"{hour % 12 or 12}:{minute:02d} {'PM' if hour >= 12 else 'AM'}"
            choices.append((f"{hour:02d}:{minute:02d}", label))
    return choices


class CalendarAvailabilityForm(CaregiverAvailabilityForm):
    """The calendar sidebar's form, which picks times from dropdowns."""

    class Meta(CaregiverAvailabilityForm.Meta):
        widgets = {
            **CaregiverAvailabilityForm.Meta.widgets,
            "start_time": forms.Select(choices=half_hour_choices()),
            "end_time": forms.Select(choices=half_hour_choices()),
        }
