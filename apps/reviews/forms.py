"""Rating and review form."""

from django import forms
from django.utils.translation import gettext_lazy as _

from .services import MAX_COMMENT_LENGTH

RATING_CHOICES = [  # 5 .. 1
    (5, _("5 stars")),
    (4, _("4 stars")),
    (3, _("3 stars")),
    (2, _("2 stars")),
    (1, _("1 star")),
]


class ReviewForm(forms.Form):
    rating = forms.TypedChoiceField(
        choices=RATING_CHOICES,
        coerce=int,
        widget=forms.RadioSelect,
        error_messages={"required": _("Please choose a star rating.")},
    )
    comment = forms.CharField(
        required=False,
        max_length=MAX_COMMENT_LENGTH,
        label=_("Your review (optional)"),
        widget=forms.Textarea(attrs={"rows": 3, "placeholder": _("What did you think of this recipe?")}),
    )
