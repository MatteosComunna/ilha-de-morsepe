from django.contrib import admin

from .models import HistoricoLeitura, PerfilMembro, ProgressoLeitura


@admin.register(PerfilMembro)
class PerfilMembroAdmin(admin.ModelAdmin):
    list_display = ('usuario', 'nome_publico', 'criado_em', 'atualizado_em')
    search_fields = ('usuario__username', 'usuario__email', 'nome_publico')
    list_select_related = ('usuario',)
    readonly_fields = ('criado_em', 'atualizado_em')
    fields = ('usuario', 'nome_publico', 'biografia', 'criado_em', 'atualizado_em')


class LeituraSomenteAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(HistoricoLeitura)
class HistoricoLeituraAdmin(LeituraSomenteAdmin):
    list_display = ('usuario', 'capitulo', 'consultado_em', 'posicao_final')
    list_filter = ('capitulo__formato', 'consultado_em')
    search_fields = ('usuario__username', 'capitulo__titulo')
    list_select_related = ('usuario', 'capitulo')
    ordering = ('-consultado_em',)


@admin.register(ProgressoLeitura)
class ProgressoLeituraAdmin(LeituraSomenteAdmin):
    list_display = (
        'usuario', 'capitulo', 'percentual', 'concluido',
        'ultima_leitura_em', 'atualizado_em',
    )
    list_filter = ('concluido', 'capitulo__formato', 'ultima_leitura_em')
    search_fields = ('usuario__username', 'capitulo__titulo')
    list_select_related = ('usuario', 'capitulo')
    ordering = ('-atualizado_em',)
