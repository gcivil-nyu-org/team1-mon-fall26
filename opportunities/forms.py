import re
from datetime import timedelta

from django import forms
from django.core.exceptions import ValidationError
from django.utils import timezone

from caregivers.geocoding import HOUSE_NUMBER, GeocodingUnavailable, geocode
from caregivers.models import ServiceType
from caregivers.search import find_neighborhood, find_zip_code, nearest_neighborhood
from pets.models import Pet

from .models import CareOpportunity

# How far ahead a post can start and how long it can run (#331, #332), so a
# typo can't post care for the year 2140 or 9999.
MAX_DAYS_AHEAD = 365
MAX_LENGTH = timedelta(days=30)

NOT_FOUND = (
    "We couldn't find this place in New York City. "
    "Try a neighborhood, ZIP code or street address."
)
BOROUGHS = {
    "manhattan": "Manhattan",
    "brooklyn": "Brooklyn",
    "queens": "Queens",
    "bronx": "Bronx",
    "the bronx": "Bronx",
    "staten island": "Staten Island",
}
# "Brooklyn, NY" or "Park Slope, Brooklyn, New York": the state adds nothing.
STATE = re.compile(r",?\s*(?:ny|new york)\s*$", re.IGNORECASE)
# Saved by migration 0003 for an old post whose owner had no neighborhood.
WHOLE_CITY = "New York City"


class CareOpportunityForm(forms.ModelForm):
    start_date = forms.DateField(
        widget=forms.DateInput(attrs={"type": "date"}),
        error_messages={"required": "Choose a start date."},
    )
    start_clock = forms.TimeField(
        widget=forms.TimeInput(attrs={"type": "time"}),
        error_messages={"required": "Choose a start time."},
    )
    end_date = forms.DateField(
        widget=forms.DateInput(attrs={"type": "date"}),
        error_messages={"required": "Choose an end date."},
    )
    end_clock = forms.TimeField(
        widget=forms.TimeInput(attrs={"type": "time"}),
        error_messages={"required": "Choose an end time."},
    )

    class Meta:
        model = CareOpportunity
        fields = ["pet", "service_type", "location", "notes"]
        widgets = {
            "notes": forms.Textarea(
                attrs={
                    "rows": 4,
                    "placeholder": "Anything caregivers should know about your pet",
                }
            ),
            "location": forms.TextInput(
                attrs={
                    "placeholder": "Neighborhood, ZIP code or address",
                }
            ),
        }

    def __init__(self, *args, owner=None, lock_pet=False, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["pet"].queryset = (
            Pet.objects.active().filter(owner=owner)
            if owner is not None
            else Pet.objects.none()
        )
        if lock_pet and self.instance.pk:
            # Preserve the original pet even if it is no longer active.
            self.fields["pet"].queryset = Pet.objects.filter(
                pk=self.instance.pet_id, owner=owner
            )
            self.fields["pet"].disabled = True

        self.fields["service_type"].queryset = ServiceType.objects.all().order_by(
            "name"
        )
        # Short, specific messages as in the Figma error state.
        self.fields["pet"].error_messages["required"] = "Pick a pet."
        self.fields["service_type"].error_messages["required"] = "Pick a service."
        self.fields["location"].error_messages["required"] = "Add a location."

        if self.instance.pk:
            for prefix, value in (
                ("start", self.instance.start_time),
                ("end", self.instance.end_time),
            ):
                if value:
                    local_value = timezone.localtime(value)
                    self.initial[f"{prefix}_date"] = local_value.date()
                    self.initial[f"{prefix}_clock"] = local_value.time().replace(
                        tzinfo=None
                    )
        for field_name in (
            "location",
            "notes",
            "start_date",
            "start_clock",
            "end_date",
            "end_clock",
        ):
            self.fields[field_name].widget.attrs["class"] = "post-form-input"

    def clean_location(self):
        """Every caregiver can read a care post, so only its neighborhood or
        ZIP code is kept, never a street address (C-08), and it has to be a
        real place in New York City (O-08)."""
        text = self.cleaned_data["location"].strip()
        if text == WHOLE_CITY and self.instance.location == WHOLE_CITY:
            # An old post can be edited without picking a new location.
            return text
        if find_zip_code(text):
            return text
        text = STATE.sub("", text).strip() or text
        if text.lower() in BOROUGHS:
            return BOROUGHS[text.lower()]
        place = find_neighborhood(text)
        if place is None and not HOUSE_NUMBER.match(text):
            # GeoSearch guesses a place for any words ("New location").
            raise ValidationError(NOT_FOUND)
        if place is None:
            try:
                location = geocode(text)
            except GeocodingUnavailable:
                raise ValidationError(
                    "Address search is unavailable right now. "
                    "Enter a neighborhood or ZIP code instead."
                )
            if location is None:
                raise ValidationError(NOT_FOUND)
            place = nearest_neighborhood(
                float(location.latitude), float(location.longitude)
            )
        return f"{place['name']}, {place['borough']}"

    def clean(self):
        cleaned = super().clean()

        start_date = cleaned.get("start_date")
        start_clock = cleaned.get("start_clock")
        end_date = cleaned.get("end_date")
        end_clock = cleaned.get("end_clock")

        if not all((start_date, start_clock, end_date, end_clock)):
            return cleaned

        start = timezone.make_aware(
            timezone.datetime.combine(start_date, start_clock),
            timezone.get_current_timezone(),
        )
        end = timezone.make_aware(
            timezone.datetime.combine(end_date, end_clock),
            timezone.get_current_timezone(),
        )

        if end <= start:
            raise ValidationError("End date and time must be after the start.")

        if start <= timezone.now():
            raise ValidationError("The start date and time must be in the future.")

        if start > timezone.now() + timedelta(days=MAX_DAYS_AHEAD):
            raise ValidationError("Choose a start date within the next year.")

        if end - start > MAX_LENGTH:
            raise ValidationError("One care post can cover up to 30 days of care.")

        cleaned["start_time"] = start
        cleaned["end_time"] = end

        return cleaned

    def save(self, commit=True):
        opportunity = super().save(commit=False)
        opportunity.start_time = self.cleaned_data["start_time"]
        opportunity.end_time = self.cleaned_data["end_time"]

        if commit:
            opportunity.save()

        return opportunity
