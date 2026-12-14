from django.contrib import admin

from .models import (
    HistoricoLeitura,
    Contribuicao,
    PerfilMembro,
    PeriodoBeneficio,
    ProgressoLeitura,
)


@admin.register(PerfilMembro)
class PerfilMembroAdmin(admin.ModelAdmin):
    list_display = (
        'usuario',
        'nome_publico',
        'is_criador',
        'criado_em',
        'atualizado_em',
    )
    search_fields = ('usuario__username', 'usuario__email', 'nome_publico')
    list_select_related = ('usuario',)
    readonly_fields = ('criado_em', 'atualizado_em')
    fields = (
        'usuario',
        'nome_publico',
        'is_criador',
        'biografia',
        'criado_em',
        'atualizado_em',
    )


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


@admin.register(PeriodoBeneficio)
class PeriodoBeneficioAdmin(LeituraSomenteAdmin):
    list_display = ('usuario', 'inicio_em', 'fim_em', 'criado_em')
    list_filter = ('inicio_em', 'fim_em', 'criado_em')
    search_fields = ('usuario__username', 'usuario__email')
    list_select_related = ('usuario',)
    ordering = ('-inicio_em', '-pk')


@admin.register(Contribuicao)
class ContribuicaoAdmin(LeituraSomenteAdmin):
    list_display = (
        'usuario',
        'valor',
        'metodo_pagamento',
        'status',
        'identificador_transacao',
        'confirmada_em',
        'criado_em',
    )
    list_filter = ('metodo_pagamento', 'status', 'criado_em', 'confirmada_em')
    search_fields = (
        'usuario__username',
        'usuario__email',
        'identificador_transacao',
    )
    list_select_related = ('usuario', 'periodo_beneficio')
    ordering = ('-criado_em', '-pk')
    readonly_fields = (
        'usuario',
        'valor',
        'metodo_pagamento',
        'status',
        'identificador_transacao',
        'criado_em',
        'atualizado_em',
        'confirmada_em',
        'periodo_beneficio',
    )
