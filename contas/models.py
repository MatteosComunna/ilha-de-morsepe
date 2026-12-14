from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

from inicio.models import Capitulo


def _instante_com_fuso(instante=None):
    instante = timezone.now() if instante is None else instante
    if timezone.is_naive(instante):
        raise ValueError('O instante deve conter informação de fuso horário.')
    return instante


class PeriodoBeneficioQuerySet(models.QuerySet):
    def ativos_em(self, instante=None):
        instante = _instante_com_fuso(instante)
        return self.filter(inicio_em__lte=instante, fim_em__gt=instante)


class PerfilMembro(models.Model):
    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='perfil_membro',
    )
    nome_publico = models.CharField(max_length=100, blank=True)
    is_criador = models.BooleanField(
        default=False,
        verbose_name='identidade de criador',
    )
    biografia = models.TextField(blank=True)
    foto_perfil = models.ImageField(
        upload_to='comunidade/perfis/fotos/',
        blank=True,
        verbose_name='foto de perfil',
    )
    imagem_capa = models.ImageField(
        upload_to='comunidade/perfis/capas/',
        blank=True,
        verbose_name='imagem de capa',
    )
    personagem_favorito = models.ForeignKey(
        'inicio.RegistroUniverso',
        on_delete=models.SET_NULL,
        related_name='perfis_com_personagem_favorito',
        limit_choices_to={
            'categoria__slug': 'personagens',
            'publicado': True,
            'ficha_disponivel': True,
            'nivel_acesso': 'disponivel',
        },
        null=True,
        blank=True,
        verbose_name='personagem favorito',
    )
    localidade_favorita = models.ForeignKey(
        'inicio.RegistroUniverso',
        on_delete=models.SET_NULL,
        related_name='perfis_com_localidade_favorita',
        limit_choices_to={
            'categoria__slug': 'localidades',
            'publicado': True,
            'nivel_acesso': 'disponivel',
        },
        null=True,
        blank=True,
        verbose_name='localidade favorita',
    )
    entidade_favorita = models.ForeignKey(
        'inicio.RegistroUniverso',
        on_delete=models.SET_NULL,
        related_name='perfis_com_entidade_favorita',
        limit_choices_to={
            'categoria__slug': 'entidades',
            'publicado': True,
            'ficha_disponivel': True,
            'nivel_acesso': 'disponivel',
        },
        null=True,
        blank=True,
        verbose_name='entidade favorita',
    )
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


class PeriodoBeneficio(models.Model):
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='periodos_beneficio',
    )
    inicio_em = models.DateTimeField()
    fim_em = models.DateTimeField()
    criado_em = models.DateTimeField(auto_now_add=True)
    chave_idempotencia = models.UUIDField(
        blank=True,
        null=True,
        unique=True,
    )

    objects = PeriodoBeneficioQuerySet.as_manager()

    class Meta:
        ordering = ('-inicio_em', '-pk')
        constraints = [
            models.CheckConstraint(
                condition=Q(fim_em__gt=F('inicio_em')),
                name='contas_beneficio_fim_depois_inicio',
            ),
        ]
        verbose_name = 'período de benefício'
        verbose_name_plural = 'períodos de benefício'

    def clean(self):
        super().clean()
        if self.usuario_id is None or self.inicio_em is None or self.fim_em is None:
            return
        if timezone.is_naive(self.inicio_em) or timezone.is_naive(self.fim_em):
            raise ValidationError('As datas do período devem conter fuso horário.')
        if self.fim_em <= self.inicio_em:
            raise ValidationError({'fim_em': 'O término deve ser posterior ao início.'})

        periodos_sobrepostos = type(self).objects.filter(
            usuario_id=self.usuario_id,
            inicio_em__lt=self.fim_em,
            fim_em__gt=self.inicio_em,
        )
        if self.pk is not None:
            periodos_sobrepostos = periodos_sobrepostos.exclude(pk=self.pk)
        if periodos_sobrepostos.exists():
            raise ValidationError({
                'inicio_em': 'Este período se sobrepõe a outro período do usuário.',
            })

    def esta_ativo(self, instante=None):
        instante = _instante_com_fuso(instante)
        return self.inicio_em <= instante < self.fim_em

    def __str__(self):
        return f'{self.usuario} - {self.inicio_em} a {self.fim_em}'


class Contribuicao(models.Model):
    class MetodoPagamento(models.TextChoices):
        PIX = 'pix', 'Pix'

    class Status(models.TextChoices):
        PENDENTE = 'pendente', 'Pendente'
        CONFIRMADA = 'confirmada', 'Confirmada'
        EXPIRADA = 'expirada', 'Expirada'
        CANCELADA = 'cancelada', 'Cancelada'
        REEMBOLSADA = 'reembolsada', 'Reembolsada'

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='contribuicoes',
    )
    valor = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=(MinValueValidator(Decimal('10.00')),),
    )
    metodo_pagamento = models.CharField(
        max_length=10,
        choices=MetodoPagamento.choices,
        default=MetodoPagamento.PIX,
    )
    status = models.CharField(
        max_length=12,
        choices=Status.choices,
        default=Status.PENDENTE,
    )
    identificador_transacao = models.CharField(
        max_length=255,
        blank=True,
        null=True,
        unique=True,
    )
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)
    confirmada_em = models.DateTimeField(blank=True, null=True)
    periodo_beneficio = models.OneToOneField(
        PeriodoBeneficio,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='contribuicao',
    )

    class Meta:
        ordering = ('-criado_em', '-pk')
        constraints = [
            models.CheckConstraint(
                condition=Q(valor__gte=Decimal('10.00')),
                name='contas_contrib_valor_min',
            ),
            models.CheckConstraint(
                condition=Q(
                    status__in=(
                        'pendente',
                        'confirmada',
                        'expirada',
                        'cancelada',
                        'reembolsada',
                    ),
                ),
                name='contas_contrib_status_ck',
            ),
            models.CheckConstraint(
                condition=Q(metodo_pagamento='pix'),
                name='contas_contrib_pix_ck',
            ),
            models.CheckConstraint(
                condition=(
                    Q(status='confirmada', confirmada_em__isnull=False)
                    | (
                        ~Q(status='confirmada')
                        & Q(confirmada_em__isnull=True)
                    )
                ),
                name='contas_contrib_conf_ck',
            ),
        ]
        verbose_name = 'contribuição'
        verbose_name_plural = 'contribuições'

    def clean(self):
        super().clean()
        if self.status == self.Status.CONFIRMADA:
            if self.confirmada_em is None:
                raise ValidationError({
                    'confirmada_em': 'Informe quando a contribuição foi confirmada.',
                })
            if timezone.is_naive(self.confirmada_em):
                raise ValidationError({
                    'confirmada_em': 'A confirmação deve conter informação de fuso horário.',
                })
        elif self.confirmada_em is not None:
            raise ValidationError({
                'confirmada_em': 'Somente contribuições confirmadas podem ter esta data.',
            })

        if self.periodo_beneficio_id is not None:
            if self.status != self.Status.CONFIRMADA:
                raise ValidationError({
                    'periodo_beneficio': 'Somente contribuições confirmadas podem ter um período associado.',
                })
            if (
                self.usuario_id is not None
                and self.periodo_beneficio.usuario_id != self.usuario_id
            ):
                raise ValidationError({
                    'periodo_beneficio': 'O período deve pertencer ao mesmo usuário.',
                })

    def __str__(self):
        return f'{self.usuario} - R$ {self.valor} ({self.get_status_display()})'
