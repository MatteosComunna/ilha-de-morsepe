from django import forms

from contas.forms import PerfilMembroForm
from inicio.models import RegistroUniverso

from .models import Comentario, Publicacao


class PublicacaoForm(forms.ModelForm):
    conteudo = forms.CharField(
        label='Sua publicação',
        max_length=5000,
        error_messages={'required': 'Escreva algo antes de publicar.'},
        widget=forms.Textarea(attrs={
            'rows': 5,
            'maxlength': 5000,
            'placeholder': 'Escreva sua publicação...',
        }),
    )

    class Meta:
        model = Publicacao
        fields = ('conteudo',)


class ComentarioForm(forms.ModelForm):
    chave_envio = forms.UUIDField(
        required=False,
        widget=forms.HiddenInput(),
    )

    class Meta:
        model = Comentario
        fields = ('conteudo', 'resposta_a', 'chave_envio')
        labels = {'conteudo': 'Seu comentário'}
        widgets = {
            'conteudo': forms.Textarea(attrs={
                'rows': 3,
                'maxlength': 2000,
                'placeholder': 'Escreva um comentário...',
            }),
            'resposta_a': forms.HiddenInput(),
        }

    def __init__(self, *args, publicacao=None, autor=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.publicacao = publicacao
        self.autor = autor
        self.fields['resposta_a'].queryset = (
            Comentario.objects.filter(publicacao=publicacao)
            if publicacao is not None
            else Comentario.objects.none()
        )

class PerfilComunidadeForm(PerfilMembroForm):
    class Meta(PerfilMembroForm.Meta):
        fields = PerfilMembroForm.Meta.fields + (
            'foto_perfil',
            'imagem_capa',
            'personagem_favorito',
            'localidade_favorita',
            'entidade_favorita',
        )
        labels = {
            **PerfilMembroForm.Meta.labels,
            'foto_perfil': 'Foto de perfil',
            'imagem_capa': 'Imagem de capa',
            'personagem_favorito': 'Personagem favorito',
            'localidade_favorita': 'Localidade favorita',
            'entidade_favorita': 'Entidade favorita',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        registros_publicos = RegistroUniverso.objects.filter(
            publicado=True,
            nivel_acesso=RegistroUniverso.NivelAcesso.DISPONIVEL,
        )
        self.fields['personagem_favorito'].queryset = registros_publicos.filter(
            categoria__slug='personagens',
            ficha_disponivel=True,
        )
        self.fields['localidade_favorita'].queryset = registros_publicos.filter(
            categoria__slug='localidades',
        )
        self.fields['entidade_favorita'].queryset = registros_publicos.filter(
            categoria__slug='entidades',
            ficha_disponivel=True,
        )
        self.fields['foto_perfil'].help_text = 'Imagem de até 5 MB.'
        self.fields['imagem_capa'].help_text = 'Imagem de até 5 MB.'

    def clean_foto_perfil(self):
        return self._validate_image('foto_perfil')

    def clean_imagem_capa(self):
        return self._validate_image('imagem_capa')

    def _validate_image(self, field_name):
        image = self.cleaned_data.get(field_name)
        uploaded = self.files.get(field_name)
        if uploaded and uploaded.size > 5 * 1024 * 1024:
            raise forms.ValidationError('A imagem deve ter no máximo 5 MB.')
        if uploaded:
            dimensions = getattr(getattr(image, 'image', None), 'size', None)
            if dimensions is None:
                raise forms.ValidationError('Não foi possível validar as dimensões da imagem.')
            width, height = dimensions
            if (
                width > 8192
                or height > 4096
                or width * height > 16_777_216
            ):
                raise forms.ValidationError(
                    'A imagem deve ter no máximo 8192 × 4096 pixels e 16 megapixels.',
                )
        return image
