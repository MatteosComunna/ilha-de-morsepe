from datetime import timedelta
from uuid import UUID

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Max
from django.utils import timezone

from .models import Contribuicao, PeriodoBeneficio


DIAS_POR_APOIO = 30


def _periodo_idempotente(chave_idempotencia, usuario_id):
    periodo = PeriodoBeneficio.objects.filter(
        chave_idempotencia=chave_idempotencia,
    ).first()
    if periodo is not None and periodo.usuario_id != usuario_id:
        raise ValidationError({
            'chave_idempotencia': 'A chave já foi utilizada por outro usuário.',
        })
    return periodo


def conceder_periodo_beneficio(usuario, chave_idempotencia):
    """Concede 30 dias após confirmação confiável de um apoio.

    A futura integração deve passar uma UUID estável por apoio confirmado e
    reutilizar a mesma chave em cada tentativa de processamento desse apoio.
    Um novo apoio confirmado deve receber uma nova chave.
    """
    if not isinstance(chave_idempotencia, UUID):
        raise ValidationError({
            'chave_idempotencia': 'Informe uma chave de idempotência UUID válida.',
        })
    if usuario.pk is None:
        raise ValidationError('O usuário precisa estar salvo antes da concessão.')

    try:
        with transaction.atomic():
            usuario_bloqueado = (
                get_user_model()._default_manager
                .select_for_update()
                .get(pk=usuario.pk)
            )
            periodo_existente = _periodo_idempotente(
                chave_idempotencia,
                usuario_bloqueado.pk,
            )
            if periodo_existente is not None:
                return periodo_existente

            agora = timezone.now()
            ultimo_fim = PeriodoBeneficio.objects.filter(
                usuario_id=usuario_bloqueado.pk,
            ).aggregate(ultimo_fim=Max('fim_em'))['ultimo_fim']
            inicio = max(agora, ultimo_fim) if ultimo_fim is not None else agora
            periodo = PeriodoBeneficio(
                usuario=usuario_bloqueado,
                inicio_em=inicio,
                fim_em=inicio + timedelta(days=DIAS_POR_APOIO),
                chave_idempotencia=chave_idempotencia,
            )
            periodo.full_clean()
            periodo.save(force_insert=True)
            return periodo
    except IntegrityError:
        periodo_existente = _periodo_idempotente(
            chave_idempotencia,
            usuario.pk,
        )
        if periodo_existente is None:
            raise
        return periodo_existente


def confirmar_contribuicao_e_conceder_beneficio(
    contribuicao,
    chave_confirmacao,
):
    """Confirma e concede benefício após validação confiável do pagamento.

    Esta função é exclusiva para chamadas internas do servidor, após uma
    confirmação confiável. Não a exponha a formulários ou requisições públicas.
    A chave UUID também identifica o período concedido para reprocessamentos.
    """
    if not isinstance(chave_confirmacao, UUID):
        raise ValidationError({
            'chave_confirmacao': 'Informe uma chave de confirmação UUID válida.',
        })
    if contribuicao.pk is None:
        raise ValidationError(
            'A contribuição precisa estar salva antes da confirmação.'
        )

    with transaction.atomic():
        contribuicao_bloqueada = (
            Contribuicao.objects.select_for_update()
            .get(pk=contribuicao.pk)
        )

        if contribuicao_bloqueada.status == Contribuicao.Status.CONFIRMADA:
            if contribuicao_bloqueada.periodo_beneficio_id is None:
                raise ValidationError(
                    'A contribuição já confirmada não possui período associado.'
                )
            periodo_existente = contribuicao_bloqueada.periodo_beneficio
            if periodo_existente.chave_idempotencia != chave_confirmacao:
                raise ValidationError({
                    'chave_confirmacao': (
                        'A contribuição já foi processada com outra chave.'
                    ),
                })
            return contribuicao_bloqueada

        if contribuicao_bloqueada.status != Contribuicao.Status.PENDENTE:
            raise ValidationError({
                'status': 'Somente contribuições pendentes podem ser confirmadas.',
            })
        if contribuicao_bloqueada.periodo_beneficio_id is not None:
            raise ValidationError({
                'periodo_beneficio': (
                    'Uma contribuição pendente não pode ter período associado.'
                ),
            })

        contribuicao_bloqueada.status = Contribuicao.Status.CONFIRMADA
        contribuicao_bloqueada.confirmada_em = timezone.now()
        contribuicao_bloqueada.full_clean()
        contribuicao_bloqueada.save(
            update_fields=('status', 'confirmada_em', 'atualizado_em'),
        )

        periodo = conceder_periodo_beneficio(
            contribuicao_bloqueada.usuario,
            chave_confirmacao,
        )
        contribuicao_bloqueada.periodo_beneficio = periodo
        contribuicao_bloqueada.full_clean()
        contribuicao_bloqueada.save(
            update_fields=('periodo_beneficio', 'atualizado_em'),
        )
        return contribuicao_bloqueada
