import mimetypes

from django.core.exceptions import SuspiciousFileOperation
from django.http import FileResponse, Http404
from django.templatetags.static import static
from django.shortcuts import render
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET
from django.views.decorators.vary import vary_on_headers

from .models import (
    CategoriaGaleria,
    CategoriaUniverso,
    Capitulo,
    Documento,
    ImagemGaleria,
    RegistroUniverso,
)
from .publication import exclude_withheld_chapters


def _pode_ver_restritos(user):
    return user.is_authenticated and (
        user.is_staff or user.groups.filter(name='assinantes').exists()
    )


def _documento_restrito(documento):
    return (
        documento.nivel_acesso == Documento.NivelAcesso.RESTRITO
        or documento.classificacao == Documento.Classificacao.RESTRITA
    )


def _pode_ver_documento(documento, pode_ver_restritos):
    return documento.publicado and (
        not _documento_restrito(documento) or pode_ver_restritos
    )

@never_cache
@vary_on_headers('Cookie')
@ensure_csrf_cookie
def home(request):
    pode_ver_restritos = _pode_ver_restritos(request.user)
    favoritos_ids = set()
    if request.user.is_authenticated:
        from contas.models import Favorito

        favoritos_ids = set(
            Favorito.objects.filter(usuario=request.user)
            .values_list('capitulo_id', flat=True)
        )

    capitulos_query = exclude_withheld_chapters(
        Capitulo.objects.filter(publicado=True),
        request.user,
    )
    capitulos = list(
        capitulos_query.prefetch_related('blocos').order_by(
            'formato', 'ordem', 'numero'
        )
    )
    capitulos_json = [
        {
            'id': capitulo.pk,
            'numero': capitulo.numero,
            'formato': capitulo.formato,
            'titulo': capitulo.titulo,
            'resumo': capitulo.resumo,
            'favoritado': capitulo.pk in favoritos_ids,
            'blocos': [
                {
                    'id': bloco.pk,
                    'tipo': bloco.tipo,
                    'texto': bloco.texto,
                    'trecho_italico': bloco.trecho_italico,
                }
                for bloco in capitulo.blocos.all()
            ] if (
                capitulo.nivel_acesso == Capitulo.NivelAcesso.DISPONIVEL
                or (
                    pode_ver_restritos
                    and not (
                        capitulo.formato == Capitulo.Formato.LITERATURA
                        and capitulo.numero == 9
                    )
                )
            ) else [],
            'restrito': capitulo.nivel_acesso == Capitulo.NivelAcesso.RESTRITO,
        }
        for capitulo in capitulos
    ]

    documentos = [
        documento
        for documento in Documento.objects.filter(publicado=True).order_by(
            'categoria', 'ordem', 'titulo'
        )
        if _pode_ver_documento(documento, pode_ver_restritos)
    ]
    documentos_json = [
        {
            'id': documento.pk,
            'categoria': documento.categoria,
            'tipo': documento.tipo,
            'titulo': documento.titulo,
            'identificacao': documento.identificacao,
            'classificacao': documento.get_classificacao_display().upper(),
            'descricao': documento.descricao_leitura,
            'descricao_assinantes': (
                documento.descricao_assinantes if pode_ver_restritos else ''
            ),
            'restrito': documento.nivel_acesso == Documento.NivelAcesso.RESTRITO,
        }
        for documento in documentos
    ]

    documentos_por_categoria = [
        {
            'slug': valor,
            'titulo': rotulo,
            'documentos': [
                documento for documento in documentos if documento.categoria == valor
            ],
        }
        for valor, rotulo in Documento.Categoria.choices
    ]

    categorias_galeria = list(CategoriaGaleria.objects.all())
    galeria_json = []
    galeria_categorias_contexto = []
    for categoria in categorias_galeria:
        imagens = []
        imagens_contexto = []
        for imagem in categoria.imagens.filter(publicado=True).order_by('ordem', 'identificacao'):
            if imagem.nivel_acesso == ImagemGaleria.NivelAcesso.RESTRITO and not pode_ver_restritos:
                continue
            if (
                imagem.nivel_acesso == ImagemGaleria.NivelAcesso.RESTRITO
                and not imagem.imagem
                and imagem.imagem_estatica
            ):
                continue
            url = reverse('imagem_galeria', kwargs={'pk': imagem.pk}) if imagem.imagem else (
                static(imagem.imagem_estatica)
                if (
                    imagem.imagem_estatica
                    and imagem.nivel_acesso == ImagemGaleria.NivelAcesso.DISPONIVEL
                )
                else ''
            )
            imagens.append({
                'url': url,
                'alt': imagem.texto_alternativo,
                'registro': imagem.identificacao,
                'titulo': imagem.titulo,
                'descricao': imagem.descricao,
            })
            imagens_contexto.append({
                'imagem': imagem,
                'url': url,
            })
        galeria_json.append({
            'slug': categoria.slug,
            'titulo': categoria.titulo,
            'mensagem_vazia_titulo': categoria.mensagem_vazia_titulo,
            'mensagem_vazia': categoria.mensagem_vazia,
            'imagens': imagens,
        })
        galeria_categorias_contexto.append({
            'categoria': categoria,
            'imagens': imagens_contexto,
        })

    categorias_universo = list(CategoriaUniverso.objects.all())
    catalogos_universo = []
    for categoria in categorias_universo:
        registros = []
        arquivos_nao_identificados = []
        tem_conteudo_exclusivo = False
        registros_publicados = (
            categoria.registros.filter(publicado=True)
            .prefetch_related(
                'documentos',
                'informacoes_cadastrais',
                'informacoes_entidade',
            )
            .order_by('ordem', 'nome')
        )
        for registro in registros_publicados:
            restrito = registro.nivel_acesso == RegistroUniverso.NivelAcesso.RESTRITO
            if restrito and not pode_ver_restritos:
                tem_conteudo_exclusivo = True
                continue

            if categoria.slug == 'personagens' and not registro.ficha_disponivel:
                arquivos_nao_identificados.append({'ficha_disponivel': False})
                continue
            if categoria.slug == 'entidades' and not registro.ficha_disponivel:
                arquivos_nao_identificados.append({'ficha_disponivel': False})
                continue

            registro_json = {
                'id': registro.pk,
                'nome': registro.nome,
                'status': (
                    'ACESSO RESTRITO' if restrito
                    else registro.get_status_investigativo_display().upper()
                ),
                'tipo': 'restrito' if restrito else 'disponivel',
                'descricao': (
                    registro.descricao if not restrito or pode_ver_restritos else ''
                ),
            }
            if categoria.slug == 'localidades':
                documentos_relacionados = [
                    documento for documento in registro.documentos.all()
                    if _pode_ver_documento(documento, pode_ver_restritos)
                ]
                registro_json.update({
                    'imagem_url': (
                        reverse('imagem_localidade', kwargs={'pk': registro.pk})
                        if registro.imagem else ''
                    ),
                    'imagem_alt': registro.texto_alternativo,
                    'documentos': [
                        {
                            'id': documento.pk,
                            'titulo': documento.titulo,
                            'tipo': documento.tipo,
                            'identificacao': documento.identificacao,
                            'classificacao': documento.get_classificacao_display().upper(),
                        }
                        for documento in documentos_relacionados
                    ],
                })
            elif categoria.slug == 'personagens':
                registro_json.update({
                    'ficha_disponivel': True,
                    'imagem_url': (
                        reverse('imagem_personagem', kwargs={'pk': registro.pk})
                        if registro.imagem else ''
                    ),
                    'imagem_alt': registro.texto_alternativo,
                    'informacoes_cadastrais': [
                        {'campo': atributo.campo, 'valor': atributo.valor}
                        for atributo in registro.informacoes_cadastrais.all()
                    ],
                })
            elif categoria.slug == 'entidades':
                documentos_relacionados = [
                    documento for documento in registro.documentos.all()
                    if _pode_ver_documento(documento, pode_ver_restritos)
                ]
                registro_json.update({
                    'ficha_disponivel': True,
                    'codigo_catalogacao': registro.codigo_catalogacao,
                    'imagem_url': (
                        reverse('imagem_entidade', kwargs={'pk': registro.pk})
                        if registro.imagem else ''
                    ),
                    'imagem_alt': registro.texto_alternativo,
                    'informacoes_tecnicas': [
                        {'campo': atributo.campo, 'valor': atributo.valor}
                        for atributo in registro.informacoes_entidade.all()
                    ],
                    'documentos': [
                        {
                            'id': documento.pk,
                            'titulo': documento.titulo,
                            'tipo': documento.tipo,
                            'identificacao': documento.identificacao,
                            'classificacao': documento.get_classificacao_display().upper(),
                        }
                        for documento in documentos_relacionados
                    ],
                })
            registros.append(registro_json)

        if categoria.slug in ('personagens', 'entidades'):
            registros.extend(arquivos_nao_identificados)

        catalogo_json = {
            'slug': categoria.slug,
            'titulo': categoria.titulo.upper(),
            'descricao': categoria.descricao,
            'registros': registros,
        }
        if categoria.slug in ('localidades', 'personagens', 'entidades'):
            catalogo_json['tem_conteudo_exclusivo'] = (
                tem_conteudo_exclusivo and not pode_ver_restritos
            )
        catalogos_universo.append(catalogo_json)

    return render(request, 'inicio/home.html', {
        'capitulos_literatura': [
            capitulo for capitulo in capitulos
            if capitulo.formato == Capitulo.Formato.LITERATURA
        ],
        'capitulos_quadrinhos': [
            capitulo for capitulo in capitulos
            if capitulo.formato == Capitulo.Formato.QUADRINHOS
        ],
        'capitulos_json': capitulos_json,
        'documentos_categorias': documentos_por_categoria,
        'documentos_json': documentos_json,
        'galeria_categorias': galeria_categorias_contexto,
        'galeria_json': galeria_json,
        'categorias_universo': categorias_universo,
        'catalogos_universo_json': catalogos_universo,
    })


@require_GET
def imagem_localidade(request, pk):
    registros = RegistroUniverso.objects.filter(
        categoria__slug='localidades',
        publicado=True,
    )
    pode_ver_restritos = _pode_ver_restritos(request.user)
    if not pode_ver_restritos:
        registros = registros.filter(
            nivel_acesso=RegistroUniverso.NivelAcesso.DISPONIVEL,
        )
    registro = get_object_or_404(registros, pk=pk)
    if not registro.imagem:
        raise Http404

    try:
        imagem = registro.imagem.open('rb')
    except (FileNotFoundError, SuspiciousFileOperation):
        raise Http404

    content_type = mimetypes.guess_type(registro.imagem.name)[0] or 'application/octet-stream'
    resposta = FileResponse(imagem, content_type=content_type)
    resposta['X-Content-Type-Options'] = 'nosniff'
    if registro.nivel_acesso == RegistroUniverso.NivelAcesso.RESTRITO:
        resposta['Cache-Control'] = 'private, no-store'
        resposta['Vary'] = 'Cookie'
    return resposta


@require_GET
def imagem_personagem(request, pk):
    registros = RegistroUniverso.objects.filter(
        categoria__slug='personagens',
        publicado=True,
        ficha_disponivel=True,
    )
    pode_ver_restritos = _pode_ver_restritos(request.user)
    if not pode_ver_restritos:
        registros = registros.filter(
            nivel_acesso=RegistroUniverso.NivelAcesso.DISPONIVEL,
        )
    registro = get_object_or_404(registros, pk=pk)
    if not registro.imagem:
        raise Http404

    try:
        imagem = registro.imagem.open('rb')
    except (FileNotFoundError, SuspiciousFileOperation):
        raise Http404

    content_type = mimetypes.guess_type(registro.imagem.name)[0] or 'application/octet-stream'
    resposta = FileResponse(imagem, content_type=content_type)
    resposta['X-Content-Type-Options'] = 'nosniff'
    if registro.nivel_acesso == RegistroUniverso.NivelAcesso.RESTRITO:
        resposta['Cache-Control'] = 'private, no-store'
        resposta['Vary'] = 'Cookie'
    return resposta


@require_GET
def imagem_entidade(request, pk):
    registros = RegistroUniverso.objects.filter(
        categoria__slug='entidades',
        publicado=True,
        ficha_disponivel=True,
    )
    pode_ver_restritos = _pode_ver_restritos(request.user)
    if not pode_ver_restritos:
        registros = registros.filter(
            nivel_acesso=RegistroUniverso.NivelAcesso.DISPONIVEL,
        )
    registro = get_object_or_404(registros, pk=pk)
    if not registro.imagem:
        raise Http404

    try:
        imagem = registro.imagem.open('rb')
    except (FileNotFoundError, SuspiciousFileOperation):
        raise Http404

    content_type = mimetypes.guess_type(registro.imagem.name)[0] or 'application/octet-stream'
    resposta = FileResponse(imagem, content_type=content_type)
    resposta['X-Content-Type-Options'] = 'nosniff'
    if registro.nivel_acesso == RegistroUniverso.NivelAcesso.RESTRITO:
        resposta['Cache-Control'] = 'private, no-store'
        resposta['Vary'] = 'Cookie'
    return resposta


@require_GET
def imagem_galeria(request, pk):
    imagem_registro = get_object_or_404(
        ImagemGaleria.objects.select_related('categoria').filter(publicado=True),
        pk=pk,
    )
    pode_ver_restritos = _pode_ver_restritos(request.user)
    if (
        imagem_registro.nivel_acesso == ImagemGaleria.NivelAcesso.RESTRITO
        and not pode_ver_restritos
    ):
        raise Http404
    if not imagem_registro.imagem:
        raise Http404

    try:
        arquivo = imagem_registro.imagem.open('rb')
    except (FileNotFoundError, SuspiciousFileOperation):
        raise Http404

    content_type = mimetypes.guess_type(imagem_registro.imagem.name)[0] or 'application/octet-stream'
    resposta = FileResponse(arquivo, content_type=content_type)
    resposta['X-Content-Type-Options'] = 'nosniff'
    resposta['Cache-Control'] = 'private, no-store'
    resposta['Vary'] = 'Cookie'
    return resposta


@require_GET
def arquivo_privado_admin(request, name):
    if not request.user.is_authenticated or not request.user.is_staff:
        raise Http404

    from .storage import PrivateUniverseImageStorage

    storage = PrivateUniverseImageStorage()
    try:
        arquivo = storage.open(name, 'rb')
    except (FileNotFoundError, SuspiciousFileOperation):
        raise Http404

    content_type = mimetypes.guess_type(name)[0] or 'application/octet-stream'
    resposta = FileResponse(arquivo, content_type=content_type)
    resposta['X-Content-Type-Options'] = 'nosniff'
    resposta['Cache-Control'] = 'private, no-store'
    resposta['Vary'] = 'Cookie'
    return resposta


def apoie(request):
    return render(request, 'inicio/apoie.html')
