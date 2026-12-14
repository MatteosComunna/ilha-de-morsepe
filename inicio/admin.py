from django import forms
from django.contrib import admin

from .models import (
    CategoriaGaleria,
    CategoriaUniverso,
    AtributoEntidade,
    AtributoPersonagem,
    BlocoCapitulo,
    Capitulo,
    Documento,
    ImagemGaleria,
    RegistroUniverso,
)


class ImagemGaleriaAdminForm(forms.ModelForm):
    class Meta:
        model = ImagemGaleria
        fields = '__all__'

    def clean(self):
        cleaned_data = super().clean()
        if (
            cleaned_data.get('nivel_acesso') == ImagemGaleria.NivelAcesso.RESTRITO
            and cleaned_data.get('imagem_estatica')
        ):
            self.add_error(
                'imagem_estatica',
                'Imagens restritas devem usar o campo Imagem, servido com autorização.',
            )
        return cleaned_data


@admin.register(CategoriaUniverso)
class CategoriaUniversoAdmin(admin.ModelAdmin):
    list_display = ('titulo', 'slug', 'ordem')
    list_editable = ('ordem',)
    ordering = ('ordem', 'titulo')
    prepopulated_fields = {'slug': ('titulo',)}
    search_fields = ('titulo', 'slug', 'descricao')
    fields = (
        'titulo', 'slug', 'subtitulo_indice', 'texto_apresentacao',
        'descricao', 'ordem',
    )


class AtributoPersonagemInline(admin.TabularInline):
    model = AtributoPersonagem
    fields = ('ordem', 'campo', 'valor')
    extra = 1
    ordering = ('ordem', 'pk')


class AtributoEntidadeInline(admin.TabularInline):
    model = AtributoEntidade
    fields = ('ordem', 'campo', 'valor')
    extra = 1
    ordering = ('ordem', 'pk')


@admin.register(RegistroUniverso)
class RegistroUniversoAdmin(admin.ModelAdmin):
    list_display = (
        'nome', 'categoria', 'status_investigativo', 'nivel_acesso',
        'publicado', 'ordem',
    )
    list_editable = ('publicado', 'ordem')
    list_filter = ('categoria', 'status_investigativo', 'nivel_acesso', 'publicado')
    list_select_related = ('categoria',)
    ordering = ('categoria__ordem', 'ordem', 'nome')
    autocomplete_fields = ('categoria', 'documentos')
    inlines = (AtributoPersonagemInline, AtributoEntidadeInline)
    search_fields = ('nome', 'descricao', 'categoria__titulo')
    fieldsets = (
        ('Registro', {'fields': ('categoria', 'nome', 'descricao', 'status_investigativo')}),
        ('Imagem principal', {'fields': ('imagem', 'texto_alternativo')}),
        ('Documentos relacionados', {'fields': ('documentos',)}),
        ('Publicação e acesso', {'fields': ('nivel_acesso', 'publicado', 'ordem')}),
    )

    def get_fieldsets(self, request, obj=None):
        fieldsets = list(super().get_fieldsets(request, obj))
        if obj and obj.categoria.slug == 'personagens':
            fieldsets.insert(
                1,
                ('Ficha de personagem', {'fields': ('ficha_disponivel',)}),
            )
        elif obj and obj.categoria.slug == 'entidades':
            fieldsets.insert(
                1,
                ('Catalogação da entidade', {
                    'fields': ('codigo_catalogacao', 'ficha_disponivel'),
                }),
            )
        return fieldsets

    def get_inline_instances(self, request, obj=None):
        if not obj:
            return []
        if obj.categoria.slug == 'personagens':
            return [AtributoPersonagemInline(self.model, self.admin_site)]
        if obj.categoria.slug == 'entidades':
            return [AtributoEntidadeInline(self.model, self.admin_site)]
        return []


class BlocoCapituloInline(admin.TabularInline):
    model = BlocoCapitulo
    fields = ('ordem', 'tipo', 'texto', 'trecho_italico')
    extra = 0
    ordering = ('ordem',)


@admin.register(Capitulo)
class CapituloAdmin(admin.ModelAdmin):
    list_display = ('numero', 'titulo', 'formato', 'nivel_acesso', 'publicado', 'ordem')
    list_display_links = ('titulo',)
    list_editable = ('publicado', 'ordem')
    list_filter = ('formato', 'nivel_acesso', 'publicado')
    ordering = ('formato', 'ordem', 'numero')
    search_fields = ('titulo', 'resumo', 'blocos__texto')
    inlines = (BlocoCapituloInline,)
    exclude = ('conteudo_html',)
    fieldsets = (
        ('Publicacao', {'fields': ('formato', 'numero', 'titulo', 'resumo')}),
        ('Publicacao e acesso', {'fields': ('nivel_acesso', 'publicado', 'ordem')}),
    )


@admin.register(Documento)
class DocumentoAdmin(admin.ModelAdmin):
    list_display = (
        'titulo', 'categoria', 'identificacao', 'classificacao',
        'nivel_acesso', 'publicado', 'ordem',
    )
    list_display_links = ('titulo',)
    list_editable = ('publicado', 'ordem')
    list_filter = ('categoria', 'classificacao', 'nivel_acesso', 'publicado')
    ordering = ('categoria', 'ordem', 'titulo')
    prepopulated_fields = {'slug': ('titulo',)}
    search_fields = ('titulo', 'identificacao', 'resumo', 'descricao_leitura')
    fieldsets = (
        ('Identificacao', {'fields': ('slug', 'categoria', 'tipo', 'titulo', 'identificacao')}),
        ('Apresentacao', {'fields': ('resumo', 'data_referencia', 'classificacao')}),
        ('Leitura', {'fields': ('descricao_leitura', 'descricao_assinantes')}),
        ('Publicacao e acesso', {'fields': ('nivel_acesso', 'publicado', 'ordem')}),
    )


@admin.register(CategoriaGaleria)
class CategoriaGaleriaAdmin(admin.ModelAdmin):
    list_display = ('titulo', 'slug', 'ordem')
    list_editable = ('ordem',)
    ordering = ('ordem', 'titulo')
    prepopulated_fields = {'slug': ('titulo',)}
    search_fields = ('titulo', 'slug', 'mensagem_vazia')
    fields = ('titulo', 'slug', 'ordem', 'mensagem_vazia_titulo', 'mensagem_vazia')


@admin.register(ImagemGaleria)
class ImagemGaleriaAdmin(admin.ModelAdmin):
    form = ImagemGaleriaAdminForm
    list_display = ('titulo', 'categoria', 'identificacao', 'nivel_acesso', 'publicado', 'ordem')
    list_display_links = ('titulo',)
    list_editable = ('publicado', 'ordem')
    list_filter = ('categoria', 'nivel_acesso', 'publicado')
    list_select_related = ('categoria',)
    ordering = ('categoria__ordem', 'ordem', 'identificacao')
    autocomplete_fields = ('categoria',)
    search_fields = ('titulo', 'identificacao', 'descricao', 'texto_alternativo')
    fields = (
        'categoria', 'imagem', 'imagem_estatica', 'texto_alternativo',
        'identificacao', 'titulo', 'descricao', 'nivel_acesso', 'publicado', 'ordem',
    )
