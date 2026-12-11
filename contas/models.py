from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q

from inicio.models import Capitulo


class PerfilMembro(models.Model):
    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='perfil_membro',
    )
    nome_publico = models.CharField(max_length=100, blank=True)
    biografia = models.TextField(blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ('usuario__username',)
        verbose_name = 'perfil de membro'
        verbose_name_plural = 'perfis de membros'

    def __str__(self):
        return self.nome_publico or self.usuario.get_username()


class HistoricoLeitura(models.Model):
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='historico_leitura',
    )
    capitulo = models.ForeignKey(
        Capitulo,
        on_delete=models.PROTECT,
        related_name='historicos_leitura',
    )
    consultado_em = models.DateTimeField(auto_now_add=True)
    posicao_final = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        ordering = ('-consultado_em',)
        indexes = [
            models.Index(fields=('usuario', '-consultado_em'), name='contas_hist_user_date_idx'),
        ]
        verbose_name = 'registro de leitura'
        verbose_name_plural = 'histórico de leitura'

    def __str__(self):
        return f'{self.usuario} - {self.capitulo}'


class ProgressoLeitura(models.Model):
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='progressos_leitura',
    )
    capitulo = models.ForeignKey(
        Capitulo,
        on_delete=models.PROTECT,
        related_name='progressos_leitura',
    )
    ultima_posicao = models.PositiveIntegerField(default=0)
    percentual = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=0,
        validators=(MinValueValidator(0), MaxValueValidator(100)),
    )
    concluido = models.BooleanField(default=False)
    ultima_leitura_em = models.DateTimeField(null=True, blank=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ('-atualizado_em',)
        constraints = [
            models.UniqueConstraint(
                fields=('usuario', 'capitulo'),
                name='contas_progress_user_chapter_uniq',
            ),
            models.CheckConstraint(
                condition=Q(percentual__gte=0) & Q(percentual__lte=100),
                name='contas_progress_percent_range',
            ),
        ]
        verbose_name = 'progresso de leitura'
        verbose_name_plural = 'progressos de leitura'

    def __str__(self):
        return f'{self.usuario} - {self.capitulo} ({self.percentual}%)'


class Favorito(models.Model):
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='favoritos_capitulos',
    )
    capitulo = models.ForeignKey(
        Capitulo,
        on_delete=models.CASCADE,
        related_name='favoritos_membros',
    )
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('-criado_em', '-pk')
        constraints = [
            models.UniqueConstraint(
                fields=('usuario', 'capitulo'),
                name='contas_favorito_user_chapter_uniq',
            ),
        ]
        verbose_name = 'capítulo favorito'
        verbose_name_plural = 'capítulos favoritos'

    def __str__(self):
        return f'{self.usuario} - {self.capitulo}'
