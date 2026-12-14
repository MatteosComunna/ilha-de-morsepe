import hashlib

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q


class Publicacao(models.Model):
    autor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='publicacoes_comunidade',
    )
    conteudo = models.TextField(max_length=5000)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('-criado_em', '-pk')
        verbose_name = 'publicação'
        verbose_name_plural = 'publicações'

    def __str__(self):
        return f'{self.autor} — {self.criado_em:%Y-%m-%d %H:%M}'


class Seguimento(models.Model):
    seguidor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='seguindo_comunidade',
    )
    seguido = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='seguidores_comunidade',
    )
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('-criado_em', '-pk')
        constraints = [
            models.UniqueConstraint(
                fields=('seguidor', 'seguido'),
                name='comunidade_seguimento_unico',
            ),
            models.CheckConstraint(
                condition=~Q(seguidor=models.F('seguido')),
                name='comunidade_seguimento_sem_autoseguir',
            ),
        ]
        verbose_name = 'seguimento'
        verbose_name_plural = 'seguimentos'


class Curtida(models.Model):
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='curtidas_comunidade',
    )
    publicacao = models.ForeignKey(
        Publicacao,
        on_delete=models.CASCADE,
        related_name='curtidas',
    )
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('-criado_em', '-pk')
        constraints = [
            models.UniqueConstraint(
                fields=('usuario', 'publicacao'),
                name='comunidade_curtida_unica',
            ),
        ]
        verbose_name = 'curtida'
        verbose_name_plural = 'curtidas'


class Comentario(models.Model):
    autor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='comentarios_comunidade',
    )
    publicacao = models.ForeignKey(
        Publicacao,
        on_delete=models.CASCADE,
        related_name='comentarios',
    )
    resposta_a = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        related_name='respostas',
        null=True,
        blank=True,
    )
    conteudo = models.TextField(max_length=2000)
    chave_duplicidade = models.CharField(max_length=64, editable=False)
    chave_envio = models.UUIDField(
        blank=True,
        null=True,
    )
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('criado_em', 'pk')
        constraints = [
            models.UniqueConstraint(
                fields=('autor', 'publicacao', 'chave_envio'),
                name='comunidade_comentario_chave_unica',
            ),
        ]
        verbose_name = 'comentário'
        verbose_name_plural = 'comentários'

    def clean(self):
        super().clean()
        if self.resposta_a_id and self.publicacao_id and not Comentario.objects.filter(
            pk=self.resposta_a_id,
            publicacao_id=self.publicacao_id,
        ).exists():
            raise ValidationError({
                'resposta_a': 'A resposta deve pertencer à mesma publicação.',
            })

    @staticmethod
    def calcular_chave_duplicidade(conteudo):
        return hashlib.sha256(conteudo.strip().encode('utf-8')).hexdigest()

    def save(self, *args, **kwargs):
        self.chave_duplicidade = self.calcular_chave_duplicidade(self.conteudo)
        if kwargs.get('update_fields') is not None:
            kwargs['update_fields'] = set(kwargs['update_fields']) | {
                'chave_duplicidade',
            }
        self.clean()
        return super().save(*args, **kwargs)
