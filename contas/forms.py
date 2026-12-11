from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm

from .models import PerfilMembro

User = get_user_model()


class CadastroForm(UserCreationForm):
    email = forms.EmailField(label='E-mail', required=True)

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ('username', 'email')

    def clean_email(self):
        email = self.cleaned_data['email'].strip()
        if User._default_manager.filter(email__iexact=email).exists():
            raise forms.ValidationError('Este e-mail j\u00e1 est\u00e1 cadastrado.')
        return email


class PerfilMembroForm(forms.ModelForm):
    biografia = forms.CharField(
        label='Sobre voc\u00ea',
        required=False,
        max_length=1000,
        widget=forms.Textarea(attrs={'rows': 5, 'maxlength': 1000}),
    )

    class Meta:
        model = PerfilMembro
        fields = ('nome_publico', 'biografia')
        labels = {
            'nome_publico': 'Nome p\u00fablico',
        }
        widgets = {
            'nome_publico': forms.TextInput(attrs={'autocomplete': 'nickname'}),
        }
