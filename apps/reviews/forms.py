"""Rating and review form."""

from django import forms

from .models import MAX_RATING, MIN_RATING
from .services import MAX_COMMENT_LENGTH

RATING_CHOICES = [(value, f"{value} star{'s' if value > 1 else ''}")
                  for value in range(MAX_RATING, MIN_RATING - 1, -1)]  # 5 .. 1


class ReviewForm(forms.Form):
    rating = forms.TypedChoiceField(
        choices=RATING_CHOICES,
        coerce=int,
        widget=forms.RadioSelect,
        error_messages={"required": "Please choose a star rating."},
    )
    comment = forms.CharField(
        required=False,
        max_length=MAX_COMMENT_LENGTH,
        label="Your review (optional)",
        widget=forms.Textarea(attrs={"rows": 3, "placeholder": "What did you think of this recipe?"}),
    )
