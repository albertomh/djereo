from django.contrib.auth.forms import UserChangeForm, UserCreationForm

from users.models import AuthUser


class AuthUserCreationForm(UserCreationForm):
    class Meta:  # ty: ignore[incompatible-attribute-override]
        model = AuthUser
        fields = ("email",)


class AuthUserChangeForm(UserChangeForm):
    class Meta:  # ty: ignore[incompatible-attribute-override]
        model = AuthUser
        fields = ("email",)
