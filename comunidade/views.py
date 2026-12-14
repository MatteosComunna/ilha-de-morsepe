import mimetypes
import uuid

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied, SuspiciousFileOperation
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from contas.models import PerfilMembro
from inicio.models import RegistroUniverso

from .forms import ComentarioForm, PerfilComunidadeForm, PublicacaoForm
from .models import Comentario, Curtida, Publicacao, Seguimento


User = get_user_model()
ABAS_TIMELINE = {'para-voce', 'seguindo', 'recentes'}
PUBLICACOES_POR_PAGINA = 15
COMENTARIOS_POR_PAGINA = 10
ATIVIDADES_POR_PAGINA = 25
ATIVIDADES_POR_TIPO = 100


def _url_retorno(request):
    destino = request.POST.get('next', '')
    if destino and url_has_allowed_host_and_scheme(
        destino,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return destino
    return reverse('comunidade:feed')


def _exigir_login_para_acao(request):
    if request.user.is_authenticated:
        return None
    return redirect_to_login(
        _url_retorno(request),
        login_url=reverse('contas:login'),
    )


def _url_pagina(request, parametro, numero, ancora):
    query = request.GET.copy()
    query[parametro] = numero
    return f'{request.path}?{query.urlencode()}#{ancora}'


def _anotar_links_paginacao(request, page, parametro, ancora):
    page.url_anterior = (
        _url_pagina(request, parametro, page.previous_page_number(), ancora)
        if page.has_previous()
        else None
    )
    page.url_proxima = (
        _url_pagina(request, parametro, page.next_page_number(), ancora)
        if page.has_next()
        else None
    )
    return page


def _anotar_interacoes(publicacoes, usuario, request):
    publicacoes = list(publicacoes)
    if not publicacoes:
        return publicacoes

    ids_publicacoes = [publicacao.pk for publicacao in publicacoes]
    curtidas_usuario = set()
    if usuario.is_authenticated:
        curtidas_usuario = set(
            Curtida.objects.filter(
                usuario=usuario,
                publicacao_id__in=ids_publicacoes,
            ).values_list('publicacao_id', flat=True)
        )

    for publicacao in publicacoes:
        page_key = f'comentarios_{publicacao.pk}'
        comentarios_page = Paginator(
            Comentario.objects.filter(publicacao=publicacao)
            .select_related(
                'autor',
                'autor__perfil_membro',
                'resposta_a',
                'resposta_a__autor',
                'resposta_a__autor__perfil_membro',
            )
            .order_by('criado_em', 'pk'),
            COMENTARIOS_POR_PAGINA,
        ).get_page(request.GET.get(page_key))

        comentarios = list(comentarios_page.object_list)
        comentarios_por_id = {
            comentario.pk: comentario
            for comentario in comentarios
        }
        comentarios_raiz = []
        for comentario in comentarios:
            comentario.respostas_visiveis = []
            comentario.chave_resposta = uuid.uuid4()
        for comentario in comentarios:
            pai = comentarios_por_id.get(comentario.resposta_a_id)
            if pai is not None:
                pai.respostas_visiveis.append(comentario)
            else:
                comentarios_raiz.append(comentario)
                comentario.resposta_externa = comentario.resposta_a_id is not None

        publicacao.usuario_curtiu = publicacao.pk in curtidas_usuario
        publicacao.comentarios_visiveis = comentarios_raiz
        publicacao.comentarios_page = comentarios_page
        publicacao.chave_novo_comentario = uuid.uuid4()
        publicacao.comentarios_anterior_url = (
            _url_pagina(
                request,
                page_key,
                comentarios_page.previous_page_number(),
                f'comentarios-{publicacao.pk}',
            )
            if comentarios_page.has_previous()
            else None
        )
        publicacao.comentarios_proxima_url = (
            _url_pagina(
                request,
                page_key,
                comentarios_page.next_page_number(),
                f'comentarios-{publicacao.pk}',
            )
            if comentarios_page.has_next()
            else None
        )
    return publicacoes


def _queryset_publicacoes():
    return Publicacao.objects.select_related(
        'autor',
        'autor__perfil_membro',
    ).annotate(
        quantidade_curtidas=Count('curtidas', distinct=True),
        quantidade_comentarios=Count('comentarios', distinct=True),
    )


@require_http_methods(['GET', 'POST'])
def feed(request):
    if request.method == 'POST':
        if not request.user.is_authenticated:
            return redirect_to_login(
                reverse('comunidade:feed'),
                login_url=reverse('contas:login'),
            )

        form = PublicacaoForm(request.POST)
        if form.is_valid():
            publicacao = form.save(commit=False)
            publicacao.autor = request.user
            publicacao.save()
            messages.success(request, 'Publicação criada.')
            return redirect('comunidade:feed')
    else:
        form = PublicacaoForm()

    aba = request.GET.get('aba', 'para-voce')
    if aba not in ABAS_TIMELINE:
        aba = 'para-voce'

    publicacoes = _queryset_publicacoes()
    precisa_entrar = aba == 'seguindo' and not request.user.is_authenticated
    if aba == 'seguindo':
        if request.user.is_authenticated:
            publicacoes = publicacoes.filter(
                autor_id__in=Seguimento.objects.filter(
                    seguidor=request.user,
                ).values('seguido_id')
            )
        else:
            publicacoes = publicacoes.none()
        publicacoes = publicacoes.order_by('-criado_em', '-pk')
    elif aba == 'para-voce':
        publicacoes = publicacoes.annotate(
            relevancia=Count('curtidas', distinct=True)
            + Count('comentarios', distinct=True),
        ).order_by('-relevancia', '-criado_em', '-pk')
    else:
        publicacoes = publicacoes.order_by('-criado_em', '-pk')

    publicacoes_page = Paginator(
        publicacoes,
        PUBLICACOES_POR_PAGINA,
    ).get_page(request.GET.get('page'))
    publicacoes_page = _anotar_links_paginacao(
        request,
        publicacoes_page,
        'page',
        'timeline',
    )
    publicacoes = _anotar_interacoes(
        publicacoes_page.object_list,
        request.user,
        request,
    )
    return render(request, 'comunidade/feed.html', {
        'form': form,
        'publicacoes': publicacoes,
        'publicacoes_page': publicacoes_page,
        'aba_atual': aba,
        'precisa_entrar': precisa_entrar,
        'active_page': 'feed',
    })


@login_required
@require_GET
def atividades(request):
    curtidas = list(
        Curtida.objects.filter(publicacao__autor=request.user)
        .exclude(usuario=request.user)
        .select_related(
            'usuario',
            'usuario__perfil_membro',
            'publicacao',
        )[:ATIVIDADES_POR_TIPO]
    )
    comentarios = list(
        Comentario.objects.filter(
            Q(publicacao__autor=request.user) | Q(resposta_a__autor=request.user),
        )
        .exclude(autor=request.user)
        .select_related(
            'autor',
            'autor__perfil_membro',
            'publicacao',
            'resposta_a',
            'resposta_a__autor',
        )
        .distinct()
        .order_by('-criado_em', '-pk')[:ATIVIDADES_POR_TIPO]
    )
    seguimentos = list(
        Seguimento.objects.filter(seguido=request.user)
        .exclude(seguidor=request.user)
        .select_related('seguidor', 'seguidor__perfil_membro')[:ATIVIDADES_POR_TIPO]
    )

    itens = [
        {
            'tipo': 'curtida',
            'autor': curtida.usuario,
            'publicacao': curtida.publicacao,
            'criado_em': curtida.criado_em,
        }
        for curtida in curtidas
    ]
    itens.extend(
        {
            'tipo': 'seguimento',
            'autor': seguimento.seguidor,
            'criado_em': seguimento.criado_em,
        }
        for seguimento in seguimentos
    )
    itens.extend(
        {
            'tipo': 'comentario',
            'autor': comentario.autor,
            'publicacao': comentario.publicacao,
            'comentario': comentario,
            'respondeu_a_voce': (
                comentario.resposta_a_id is not None
                and comentario.resposta_a.autor_id == request.user.pk
            ),
            'criado_em': comentario.criado_em,
        }
        for comentario in comentarios
    )
    itens.sort(
        key=lambda item: (
            item['criado_em'],
            item.get('publicacao').pk if item.get('publicacao') else item['autor'].pk,
        ),
        reverse=True,
    )

    atividades_page = Paginator(
        itens,
        ATIVIDADES_POR_PAGINA,
    ).get_page(request.GET.get('page'))
    atividades_page = _anotar_links_paginacao(
        request,
        atividades_page,
        'page',
        'atividades',
    )
    return render(request, 'comunidade/atividades.html', {
        'atividades_page': atividades_page,
        'itens': atividades_page.object_list,
        'active_page': 'activities',
    })


def _favoritos_publicos(perfil):
    favoritos = []
    for rotulo, campo, categoria, exige_ficha in (
        ('Personagem favorito', 'personagem_favorito', 'personagens', True),
        ('Localidade favorita', 'localidade_favorita', 'localidades', False),
        ('Entidade favorita', 'entidade_favorita', 'entidades', True),
    ):
        registro = getattr(perfil, campo)
        if (
            registro
            and registro.publicado
            and registro.nivel_acesso == RegistroUniverso.NivelAcesso.DISPONIVEL
            and registro.categoria.slug == categoria
            and (not exige_ficha or registro.ficha_disponivel)
        ):
            favoritos.append({'rotulo': rotulo, 'registro': registro})
    return favoritos


@require_GET
def perfil_publico(request, username):
    membro = get_object_or_404(User, username=username, is_active=True)
    perfil, _ = PerfilMembro.objects.select_related(
        'personagem_favorito__categoria',
        'localidade_favorita__categoria',
        'entidade_favorita__categoria',
    ).get_or_create(usuario=membro)

    publicacoes_page = Paginator(
        _queryset_publicacoes().filter(autor=membro).order_by(
            '-criado_em',
            '-pk',
        ),
        PUBLICACOES_POR_PAGINA,
    ).get_page(request.GET.get('page'))
    publicacoes_page = _anotar_links_paginacao(
        request,
        publicacoes_page,
        'page',
        'publicacoes-perfil',
    )
    publicacoes = _anotar_interacoes(
        publicacoes_page.object_list,
        request.user,
        request,
    )
    seguidores = Seguimento.objects.filter(seguido=membro).count()
    seguindo = Seguimento.objects.filter(seguidor=membro).count()
    is_seguindo = (
        request.user.is_authenticated
        and request.user.pk != membro.pk
        and Seguimento.objects.filter(seguidor=request.user, seguido=membro).exists()
    )

    return render(request, 'comunidade/perfil_publico.html', {
        'membro': membro,
        'perfil': perfil,
        'publicacoes': publicacoes,
        'publicacoes_page': publicacoes_page,
        'seguidores': seguidores,
        'seguindo': seguindo,
        'is_seguindo': is_seguindo,
        'favoritos': _favoritos_publicos(perfil),
        'active_page': 'profile',
    })


@login_required
@require_http_methods(['GET', 'POST'])
def editar_perfil(request, username):
    membro = get_object_or_404(User, username=username, is_active=True)
    if membro.pk != request.user.pk:
        raise PermissionDenied

    perfil, _ = PerfilMembro.objects.get_or_create(usuario=membro)
    if request.method == 'POST':
        form = PerfilComunidadeForm(
            request.POST,
            request.FILES,
            instance=perfil,
        )
        if form.is_valid():
            form.save()
            messages.success(request, 'Seu perfil da comunidade foi atualizado.')
            return redirect('comunidade:perfil_publico', username=membro.username)
    else:
        form = PerfilComunidadeForm(instance=perfil)

    return render(request, 'comunidade/editar_perfil.html', {
        'form': form,
        'membro': membro,
        'active_page': 'profile',
    })


@require_GET
def imagem_perfil(request, username, tipo):
    membro = get_object_or_404(User, username=username, is_active=True)
    try:
        perfil = membro.perfil_membro
    except PerfilMembro.DoesNotExist:
        raise Http404

    campos = {
        'foto': perfil.foto_perfil,
        'capa': perfil.imagem_capa,
    }
    imagem = campos.get(tipo)
    if imagem is None or not imagem:
        raise Http404

    try:
        arquivo = imagem.open('rb')
    except (FileNotFoundError, SuspiciousFileOperation):
        raise Http404

    content_type = mimetypes.guess_type(imagem.name)[0] or 'application/octet-stream'
    resposta = FileResponse(arquivo, content_type=content_type)
    resposta['X-Content-Type-Options'] = 'nosniff'
    resposta['Cache-Control'] = 'public, max-age=300'
    return resposta


@require_POST
def alternar_curtida(request, publicacao_id):
    resposta_login = _exigir_login_para_acao(request)
    if resposta_login is not None:
        return resposta_login

    publicacao = get_object_or_404(Publicacao, pk=publicacao_id)
    curtida = Curtida.objects.filter(
        usuario=request.user,
        publicacao=publicacao,
    ).first()
    if curtida:
        curtida.delete()
    else:
        Curtida.objects.get_or_create(usuario=request.user, publicacao=publicacao)
    return redirect(_url_retorno(request))


@require_POST
def alternar_seguimento(request, username):
    resposta_login = _exigir_login_para_acao(request)
    if resposta_login is not None:
        return resposta_login

    seguido = get_object_or_404(User, username=username, is_active=True)
    if seguido.pk == request.user.pk:
        messages.error(request, 'Você não pode seguir a própria conta.')
        return redirect(_url_retorno(request))

    seguimento = Seguimento.objects.filter(
        seguidor=request.user,
        seguido=seguido,
    ).first()
    if seguimento:
        seguimento.delete()
    else:
        Seguimento.objects.get_or_create(seguidor=request.user, seguido=seguido)
    return redirect(_url_retorno(request))


@require_POST
def adicionar_comentario(request, publicacao_id):
    resposta_login = _exigir_login_para_acao(request)
    if resposta_login is not None:
        return resposta_login

    publicacao = get_object_or_404(Publicacao, pk=publicacao_id)
    form = ComentarioForm(
        request.POST,
        publicacao=publicacao,
        autor=request.user,
    )
    if form.is_valid():
        comentario = form.save(commit=False)
        comentario.autor = request.user
        comentario.publicacao = publicacao
        chave_envio = comentario.chave_envio
        if chave_envio and Comentario.objects.filter(
            autor=request.user,
            publicacao=publicacao,
            chave_envio=chave_envio,
        ).exists():
            return redirect(_url_retorno(request))
        try:
            with transaction.atomic():
                comentario.save()
        except IntegrityError:
            reenvio = chave_envio and Comentario.objects.filter(
                autor=request.user,
                publicacao=publicacao,
                chave_envio=chave_envio,
            ).exists()
            if not reenvio:
                raise
    else:
        messages.error(request, 'Revise o comentário antes de enviar.')
    return redirect(_url_retorno(request))


@require_POST
def excluir_publicacao(request, publicacao_id):
    resposta_login = _exigir_login_para_acao(request)
    if resposta_login is not None:
        return resposta_login

    publicacao = get_object_or_404(Publicacao, pk=publicacao_id)
    if publicacao.autor_id != request.user.pk:
        raise PermissionDenied
    publicacao.delete()
    messages.success(request, 'Publicação excluída.')
    return redirect(_url_retorno(request))


@require_POST
def excluir_comentario(request, comentario_id):
    resposta_login = _exigir_login_para_acao(request)
    if resposta_login is not None:
        return resposta_login

    comentario = get_object_or_404(Comentario, pk=comentario_id)
    if comentario.autor_id != request.user.pk:
        raise PermissionDenied
    comentario.delete()
    messages.success(request, 'Comentário excluído.')
    return redirect(_url_retorno(request))
