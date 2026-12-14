from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, LogoutView
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.utils import timezone
from django.views.decorators.http import require_POST

from inicio.models import BlocoCapitulo, Capitulo
from inicio.publication import (
    exclude_withheld_chapters,
    is_temporarily_withheld_chapter,
)

from .forms import CadastroForm, PerfilMembroForm
from .models import (
    Favorito,
    HistoricoLeitura,
    PerfilMembro,
    PeriodoBeneficio,
    ProgressoLeitura,
)


class MembroLoginView(LoginView):
    template_name = 'contas/login.html'
    redirect_authenticated_user = True
    next_page = reverse_lazy('contas:perfil')


class MembroLogoutView(LogoutView):
    next_page = reverse_lazy('contas:login')


def area_membro(request):
    if request.user.is_authenticated:
        return redirect('contas:perfil')
    return redirect('contas:login')


def cadastro(request):
    if request.user.is_authenticated:
        return redirect('contas:perfil')

    form = CadastroForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Cadastro conclu\u00eddo. Entre para acessar seu perfil.')
        return redirect('contas:login')

    return render(request, 'contas/cadastro.html', {'form': form})


@login_required
def perfil(request):
    perfil_membro, _ = PerfilMembro.objects.get_or_create(usuario=request.user)

    if request.method == 'POST':
        form = PerfilMembroForm(request.POST, instance=perfil_membro)
        if form.is_valid():
            form.save()
            messages.success(request, 'Seu perfil foi atualizado.')
            return redirect('contas:perfil')
    else:
        form = PerfilMembroForm(instance=perfil_membro)

    apoiador_ativo = PeriodoBeneficio.objects.ativos_em().filter(
        usuario=request.user,
    ).exists()
    historico = (
        exclude_withheld_chapters(
            HistoricoLeitura.objects.filter(usuario=request.user),
            request.user,
            relation_prefix='capitulo__',
        )
        .select_related('capitulo')
        .order_by('-consultado_em', '-pk')[:5]
    )
    progressos = (
        exclude_withheld_chapters(
            ProgressoLeitura.objects.filter(usuario=request.user),
            request.user,
            relation_prefix='capitulo__',
        )
        .select_related('capitulo')
    )
    percentual_por_capitulo = {
        progresso.capitulo_id: progresso.percentual
        for progresso in progressos
    }
    for registro in historico:
        registro.percentual_leitura = percentual_por_capitulo.get(registro.capitulo_id)
    favoritos = list(
        exclude_withheld_chapters(
            Favorito.objects.filter(usuario=request.user),
            request.user,
            relation_prefix='capitulo__',
        ).select_related('capitulo')
    )
    for favorito in favoritos:
        favorito.pode_abrir = _pode_acessar_capitulo(request.user, favorito.capitulo)
    return render(request, 'contas/perfil.html', {
        'form': form,
        'membro': request.user,
        'apoiador_ativo': apoiador_ativo,
        'historico': historico,
        'progressos': progressos,
        'favoritos': favoritos,
    })


def _pode_acessar_capitulo(user, capitulo):
    if not capitulo.publicado:
        return False
    if is_temporarily_withheld_chapter(capitulo) and not user.is_staff:
        return False
    if capitulo.nivel_acesso == Capitulo.NivelAcesso.DISPONIVEL:
        return True
    return user.is_staff or user.groups.filter(name='assinantes').exists()


@login_required
@require_POST
def alternar_favorito(request, capitulo_id):
    capitulo = get_object_or_404(Capitulo, pk=capitulo_id)
    if not _pode_acessar_capitulo(request.user, capitulo):
        return JsonResponse({'erro': 'Este capítulo não está disponível para sua conta.'}, status=403)

    favorito, criado = Favorito.objects.get_or_create(
        usuario=request.user,
        capitulo=capitulo,
    )
    if not criado:
        favorito.delete()
    return JsonResponse({'favoritado': criado})


@login_required
@require_POST
def remover_favorito(request, capitulo_id):
    Favorito.objects.filter(
        usuario=request.user,
        capitulo_id=capitulo_id,
    ).delete()
    messages.success(request, 'O capítulo foi removido dos seus favoritos.')
    return redirect('contas:perfil')


@login_required
@require_POST
def iniciar_leitura(request, capitulo_id):
    capitulo = get_object_or_404(Capitulo, pk=capitulo_id)
    if not _pode_acessar_capitulo(request.user, capitulo):
        return JsonResponse({'erro': 'Este capítulo não está disponível para sua conta.'}, status=403)

    HistoricoLeitura.objects.create(usuario=request.user, capitulo=capitulo)
    progresso = ProgressoLeitura.objects.filter(
        usuario=request.user,
        capitulo=capitulo,
    ).first()
    return JsonResponse({
        'progresso_salvo': progresso is not None,
        'posicao': progresso.ultima_posicao if progresso else None,
        'percentual': float(progresso.percentual) if progresso else 0,
    })


@login_required
@require_POST
def salvar_progresso(request, capitulo_id):
    capitulo = get_object_or_404(Capitulo, pk=capitulo_id)
    if not _pode_acessar_capitulo(request.user, capitulo):
        return JsonResponse({'erro': 'Este capítulo não está disponível para sua conta.'}, status=403)

    try:
        posicao = int(request.POST.get('posicao', '0'))
    except (TypeError, ValueError):
        return JsonResponse({'erro': 'Posição de leitura inválida.'}, status=400)

    blocos = list(capitulo.blocos.all())
    fim_alcancado = request.POST.get('concluido') == '1'
    if blocos:
        indices = {bloco.pk: indice for indice, bloco in enumerate(blocos)}
        if posicao not in indices:
            return JsonResponse({'erro': 'A posição não pertence a este capítulo.'}, status=400)
        percentual = min(round((indices[posicao] + 1) * 100 / len(blocos), 2), 99)
        if fim_alcancado:
            if posicao != blocos[-1].pk:
                return JsonResponse({'erro': 'A conclusão deve apontar para o último bloco.'}, status=400)
            percentual = 100
    else:
        if posicao != 0:
            return JsonResponse({'erro': 'Este capítulo não possui essa posição.'}, status=400)
        percentual = 100 if fim_alcancado else 0

    agora = timezone.now()
    ProgressoLeitura.objects.update_or_create(
        usuario=request.user,
        capitulo=capitulo,
        defaults={
            'ultima_posicao': posicao,
            'percentual': Decimal(str(percentual)),
            'concluido': percentual >= 100,
            'ultima_leitura_em': agora,
        },
    )
    historico_recente = HistoricoLeitura.objects.filter(
        usuario=request.user,
        capitulo=capitulo,
    ).order_by('-consultado_em').first()
    if historico_recente:
        historico_recente.posicao_final = posicao
        historico_recente.save(update_fields=('posicao_final',))

    return JsonResponse({'salvo': True, 'percentual': percentual})
